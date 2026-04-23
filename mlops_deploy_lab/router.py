import csv
import os
import random
import threading
import time
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Deploy Strategy Router", version="1.0")
BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
ROUTER_LOG = LOG_DIR / "router_events.csv"
COMPARE_LOG = LOG_DIR / "comparison_events.csv"

state = {
    "mode": os.getenv("ROUTER_MODE", "direct"),
    "primary_url": os.getenv("PRIMARY_URL", "http://127.0.0.1:8001/predict"),
    "secondary_url": os.getenv("SECONDARY_URL", "http://127.0.0.1:8002/predict"),
    "canary_percent": float(os.getenv("CANARY_PERCENT", "0.1")),
    "blue_url": os.getenv("BLUE_URL", "http://127.0.0.1:8001/predict"),
    "green_url": os.getenv("GREEN_URL", "http://127.0.0.1:8002/predict"),
    "active_env": os.getenv("ACTIVE_ENV", "blue"),
}

metrics = {
    "total_requests": 0,
    "errors": 0,
    "schema_errors": 0,
    "routed_to_primary": 0,
    "routed_to_secondary": 0,
    "shadow_compares": 0,
    "divergences": 0,
}


class RouterConfig(BaseModel):
    mode: str = Field(pattern="^(direct|canary|shadow|blue_green|champion)$")
    canary_percent: float = Field(default=0.1, ge=0, le=1)
    active_env: str = Field(default="blue", pattern="^(blue|green)$")


class CreditRequest(BaseModel):
    request_id: str
    age: int
    income: float
    debt_ratio: float
    credit_score: int
    months_employed: int
    region: str = "BR-SE"
    channel: str = "app"
    ground_truth_default: int | None = None


class ResetLogsRequest(BaseModel):
    delete_existing_files: bool = True


def ensure_csv_headers() -> None:
    if not ROUTER_LOG.exists():
        with ROUTER_LOG.open("w", newline="", encoding="utf-8") as fp:
            writer = csv.writer(fp)
            writer.writerow(
                [
                    "timestamp",
                    "request_id",
                    "mode",
                    "target",
                    "status_code",
                    "response_ms",
                    "schema_valid",
                    "model_version",
                    "decision",
                    "risk_score",
                    "error",
                ]
            )
    if not COMPARE_LOG.exists():
        with COMPARE_LOG.open("w", newline="", encoding="utf-8") as fp:
            writer = csv.writer(fp)
            writer.writerow(
                [
                    "timestamp",
                    "request_id",
                    "mode",
                    "primary_model",
                    "secondary_model",
                    "primary_score",
                    "secondary_score",
                    "score_delta",
                    "decision_changed",
                    "ground_truth_default",
                    "primary_binary_hit",
                    "secondary_binary_hit",
                ]
            )


ensure_csv_headers()


def parse_response(response_json: dict[str, Any]) -> tuple[bool, str | None, str | None, float | None]:
    schema_valid = "risk_score" in response_json and "decision" in response_json and "model_version" in response_json
    return (
        schema_valid,
        response_json.get("model_version"),
        response_json.get("decision"),
        response_json.get("risk_score"),
    )


def call_model(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    try:
        response = requests.post(url, json=payload, timeout=2.5)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        response_json = response.json()
        schema_valid, model_version, decision, risk_score = parse_response(response_json)
        if not schema_valid:
            metrics["schema_errors"] += 1
        return {
            "status_code": response.status_code,
            "elapsed_ms": elapsed_ms,
            "json": response_json,
            "schema_valid": schema_valid,
            "model_version": model_version,
            "decision": decision,
            "risk_score": risk_score,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
        metrics["errors"] += 1
        return {
            "status_code": 599,
            "elapsed_ms": elapsed_ms,
            "json": {},
            "schema_valid": False,
            "model_version": None,
            "decision": None,
            "risk_score": None,
            "error": str(exc),
        }


def append_router_log(request_id: str, mode: str, target: str, result: dict[str, Any]) -> None:
    with ROUTER_LOG.open("a", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                round(time.time(), 3),
                request_id,
                mode,
                target,
                result["status_code"],
                result["elapsed_ms"],
                result["schema_valid"],
                result["model_version"],
                result["decision"],
                result["risk_score"],
                result["error"],
            ]
        )


def append_compare_log(payload: dict[str, Any], primary: dict[str, Any], secondary: dict[str, Any], mode: str) -> None:
    metrics["shadow_compares"] += 1
    decision_changed = primary["decision"] != secondary["decision"]
    if decision_changed:
        metrics["divergences"] += 1

    gt = payload.get("ground_truth_default")
    primary_hit = secondary_hit = None
    if gt is not None and primary["risk_score"] is not None and secondary["risk_score"] is not None:
        primary_binary = 1 if primary["risk_score"] >= 0.5 else 0
        secondary_binary = 1 if secondary["risk_score"] >= 0.5 else 0
        primary_hit = int(primary_binary == gt)
        secondary_hit = int(secondary_binary == gt)

    with COMPARE_LOG.open("a", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                round(time.time(), 3),
                payload.get("request_id"),
                mode,
                primary.get("model_version"),
                secondary.get("model_version"),
                primary.get("risk_score"),
                secondary.get("risk_score"),
                None
                if primary.get("risk_score") is None or secondary.get("risk_score") is None
                else round(secondary["risk_score"] - primary["risk_score"], 4),
                decision_changed,
                gt,
                primary_hit,
                secondary_hit,
            ]
        )


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "state": state, "metrics": metrics}


@app.get("/admin/config")
def get_config() -> dict[str, Any]:
    return state


@app.post("/admin/config")
def set_config(config: RouterConfig) -> dict[str, Any]:
    state["mode"] = config.mode
    state["canary_percent"] = config.canary_percent
    state["active_env"] = config.active_env
    return {"message": "config updated", "state": state}


@app.post("/admin/reset")
def reset(reset_req: ResetLogsRequest) -> dict[str, Any]:
    for key in metrics:
        metrics[key] = 0
    if reset_req.delete_existing_files:
        for file_path in [ROUTER_LOG, COMPARE_LOG]:
            if file_path.exists():
                file_path.unlink()
    ensure_csv_headers()
    return {"message": "metrics/logs reset", "metrics": metrics}


@app.get("/admin/metrics")
def get_metrics() -> dict[str, Any]:
    return metrics


@app.post("/predict")
def predict(payload: CreditRequest) -> dict[str, Any]:
    metrics["total_requests"] += 1
    mode = state["mode"]
    payload_dict = payload.model_dump()

    if mode == "direct":
        result = call_model(state["primary_url"], payload_dict)
        metrics["routed_to_primary"] += 1
        append_router_log(payload.request_id, mode, "primary", result)
        return build_return_payload(result)

    if mode == "canary":
        go_secondary = random.random() < state["canary_percent"]
        target = "secondary" if go_secondary else "primary"
        url = state["secondary_url"] if go_secondary else state["primary_url"]
        result = call_model(url, payload_dict)
        metrics[f"routed_to_{target}"] += 1
        append_router_log(payload.request_id, mode, target, result)
        return build_return_payload(result)

    if mode == "blue_green":
        target = state["active_env"]
        url = state[f"{target}_url"]
        result = call_model(url, payload_dict)
        if target == "blue":
            metrics["routed_to_primary"] += 1
        else:
            metrics["routed_to_secondary"] += 1
        append_router_log(payload.request_id, mode, target, result)
        return build_return_payload(result)

    if mode in {"shadow", "champion"}:
        primary = call_model(state["primary_url"], payload_dict)
        metrics["routed_to_primary"] += 1
        append_router_log(payload.request_id, mode, "primary", primary)

        thread = threading.Thread(
            target=compare_secondary,
            args=(payload_dict, primary, mode),
            daemon=True,
        )
        thread.start()
        return build_return_payload(primary)

    raise HTTPException(status_code=400, detail=f"unsupported mode {mode}")


def compare_secondary(payload_dict: dict[str, Any], primary: dict[str, Any], mode: str) -> None:
    secondary = call_model(state["secondary_url"], payload_dict)
    metrics["routed_to_secondary"] += 1
    append_router_log(payload_dict["request_id"], mode, "secondary", secondary)
    append_compare_log(payload_dict, primary, secondary, mode)


def build_return_payload(result: dict[str, Any]) -> dict[str, Any]:
    response = result["json"].copy()
    response["router_observed_latency_ms"] = result["elapsed_ms"]
    response["schema_valid"] = result["schema_valid"]
    if result["error"]:
        response["router_error"] = result["error"]
    return response
