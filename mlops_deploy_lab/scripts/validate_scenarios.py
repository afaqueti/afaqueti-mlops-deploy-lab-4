#!/usr/bin/env python3

from __future__ import annotations

import argparse
import csv
import json
import os
import signal
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
PYTHON_BIN = ROOT_DIR / ".venv" / "bin" / "python"
LOG_DIR = ROOT_DIR / "logs"
ROUTER_FILE = LOG_DIR / "router_events.csv"
COMPARE_FILE = LOG_DIR / "comparison_events.csv"
TRAFFIC_FILE = LOG_DIR / "traffic_results.csv"
HOST = "127.0.0.1"


@dataclass(frozen=True)
class Scenario:
    name: str
    issue_mode: str
    router_mode: str
    canary_percent: float
    active_env: str
    requests: int


SCENARIOS = [
    Scenario(
        name="scenario_1_canary",
        issue_mode="latency_spike",
        router_mode="canary",
        canary_percent=0.10,
        active_env="blue",
        requests=300,
    ),
    Scenario(
        name="scenario_2_blue_green",
        issue_mode="schema_break",
        router_mode="blue_green",
        canary_percent=0.10,
        active_env="green",
        requests=120,
    ),
    Scenario(
        name="scenario_3_shadow",
        issue_mode="segment_bias",
        router_mode="shadow",
        canary_percent=0.10,
        active_env="blue",
        requests=150,
    ),
    Scenario(
        name="scenario_4_champion_challenger",
        issue_mode="better_but_costly",
        router_mode="champion",
        canary_percent=0.10,
        active_env="blue",
        requests=250,
    ),
    Scenario(
        name="scenario_5_rollback_funcional",
        issue_mode="business_drift",
        router_mode="champion",
        canary_percent=0.10,
        active_env="blue",
        requests=180,
    ),
]


class ValidationError(Exception):
    pass


def load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as fp:
        return list(csv.DictReader(fp))


def url_for(port: int, path: str) -> str:
    return f"http://{HOST}:{port}{path}"


def scenario_ports(scenario: Scenario) -> dict[str, int]:
    scenario_index = next(index for index, item in enumerate(SCENARIOS) if item.name == scenario.name)
    base_port = 18000 + ((os.getpid() % 1000) * 10) + (scenario_index * 3)
    return {
        "app_v1": base_port,
        "app_v2": base_port + 1,
        "router": base_port + 2,
    }


def wait_for_health(port: int, timeout_s: float = 10.0) -> None:
    url = url_for(port, "/health")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            response = requests.get(url, timeout=0.5)
            if response.status_code == 200:
                return
        except requests.RequestException:
            time.sleep(0.1)
            continue
    raise ValidationError(f"health check falhou em {url}")


def stop_processes(processes: list[subprocess.Popen[str]]) -> None:
    for proc in reversed(processes):
        if proc.poll() is not None:
            continue
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            continue
    deadline = time.time() + 5
    for proc in reversed(processes):
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.1)
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                continue


def start_stack(issue_mode: str, ports: dict[str, int]) -> list[subprocess.Popen[str]]:
    log_files = {
        "app_v1": (LOG_DIR / "app_v1.log").open("w", encoding="utf-8"),
        "app_v2": (LOG_DIR / "app_v2.log").open("w", encoding="utf-8"),
        "router": (LOG_DIR / "router.log").open("w", encoding="utf-8"),
    }
    processes: list[subprocess.Popen[str]] = []
    try:
        processes.append(
            subprocess.Popen(
                [str(PYTHON_BIN), "-m", "uvicorn", "app_v1:app", "--host", HOST, "--port", str(ports["app_v1"])],
                cwd=ROOT_DIR,
                stdout=log_files["app_v1"],
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        )
        env_v2 = os.environ.copy()
        env_v2["ISSUE_MODE"] = issue_mode
        processes.append(
            subprocess.Popen(
                [str(PYTHON_BIN), "-m", "uvicorn", "app_v2:app", "--host", HOST, "--port", str(ports["app_v2"])],
                cwd=ROOT_DIR,
                env=env_v2,
                stdout=log_files["app_v2"],
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        )
        env_router = os.environ.copy()
        env_router["PRIMARY_URL"] = url_for(ports["app_v1"], "/predict")
        env_router["SECONDARY_URL"] = url_for(ports["app_v2"], "/predict")
        env_router["BLUE_URL"] = url_for(ports["app_v1"], "/predict")
        env_router["GREEN_URL"] = url_for(ports["app_v2"], "/predict")
        processes.append(
            subprocess.Popen(
                [str(PYTHON_BIN), "-m", "uvicorn", "router:app", "--host", HOST, "--port", str(ports["router"])],
                cwd=ROOT_DIR,
                env=env_router,
                stdout=log_files["router"],
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
        )
        wait_for_health(ports["app_v1"])
        wait_for_health(ports["app_v2"])
        wait_for_health(ports["router"])
        return processes
    except Exception:
        stop_processes(processes)
        raise
    finally:
        for handle in log_files.values():
            handle.close()


def reset_router(router_port: int) -> None:
    response = requests.post(
        url_for(router_port, "/admin/reset"),
        json={"delete_existing_files": True},
        timeout=3,
    )
    response.raise_for_status()


def configure_router(scenario: Scenario, router_port: int) -> None:
    response = requests.post(
        url_for(router_port, "/admin/config"),
        json={
            "mode": scenario.router_mode,
            "canary_percent": scenario.canary_percent,
            "active_env": scenario.active_env,
        },
        timeout=3,
    )
    response.raise_for_status()


def ensure_traffic_file() -> None:
    if TRAFFIC_FILE.exists():
        return
    with TRAFFIC_FILE.open("w", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        writer.writerow(
            [
                "request_id",
                "segment",
                "http_status",
                "elapsed_ms",
                "model_version",
                "decision",
                "risk_score",
                "schema_valid",
                "router_error",
                "ground_truth_default",
            ]
        )


def run_default_traffic(total_requests: int, router_port: int) -> None:
    response = subprocess.run(
        [
            str(PYTHON_BIN),
            "traffic_generator.py",
            "--endpoint",
            url_for(router_port, "/predict"),
            "--requests",
            str(total_requests),
            "--sleep-ms",
            "5",
        ],
        cwd=ROOT_DIR,
        text=True,
        capture_output=True,
        check=False,
    )
    if response.returncode != 0:
        raise ValidationError(f"traffic_generator falhou:\n{response.stdout}\n{response.stderr}")


def generate_business_drift_payload(index: int) -> dict[str, Any]:
    debt_ratio = round(0.50 + ((index % 4) * 0.03), 2)
    credit_score = 670 + ((index % 6) * 5)
    income = 1800 + ((index % 5) * 180)
    months_employed = 6 + ((index % 4) * 3)
    ground_truth_default = 1
    return {
        "request_id": f"probe-drift-{index:03d}",
        "age": 30 + (index % 5),
        "income": income,
        "debt_ratio": debt_ratio,
        "credit_score": credit_score,
        "months_employed": months_employed,
        "region": "BR-SE",
        "channel": "app",
        "ground_truth_default": ground_truth_default,
        "segment": "drift_probe",
    }


def run_business_drift_probe(total_requests: int, router_port: int) -> None:
    ensure_traffic_file()
    with TRAFFIC_FILE.open("a", newline="", encoding="utf-8") as fp:
        writer = csv.writer(fp)
        for index in range(total_requests):
            payload = generate_business_drift_payload(index)
            started = time.perf_counter()
            response = requests.post(url_for(router_port, "/predict"), json=payload, timeout=3)
            elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
            body = response.json()
            writer.writerow(
                [
                    payload["request_id"],
                    payload["segment"],
                    response.status_code,
                    elapsed_ms,
                    body.get("model_version"),
                    body.get("decision"),
                    body.get("risk_score"),
                    body.get("schema_valid"),
                    body.get("router_error"),
                    payload["ground_truth_default"],
                ]
            )


def run_traffic(scenario: Scenario, router_port: int) -> None:
    if scenario.name == "scenario_5_rollback_funcional":
        run_business_drift_probe(scenario.requests, router_port)
        return
    run_default_traffic(scenario.requests, router_port)


def router_metrics(router_port: int) -> dict[str, Any]:
    response = requests.get(url_for(router_port, "/admin/metrics"), timeout=3)
    response.raise_for_status()
    return response.json()


def service_health(port: int) -> dict[str, Any]:
    response = requests.get(url_for(port, "/health"), timeout=3)
    response.raise_for_status()
    return response.json()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValidationError(message)


def to_float(value: str | None) -> float | None:
    if value in {None, "", "None"}:
        return None
    return float(value)


def scenario_canary(router_rows: list[dict[str, str]], traffic_rows: list[dict[str, str]], metrics: dict[str, Any]) -> dict[str, Any]:
    target_counts = Counter(row["target"] for row in router_rows)
    primary_latencies = [float(row["response_ms"]) for row in router_rows if row["target"] == "primary"]
    secondary_latencies = [float(row["response_ms"]) for row in router_rows if row["target"] == "secondary"]
    versions = Counter(row["model_version"] for row in traffic_rows)
    require(metrics["schema_errors"] == 0, "canary: schema_errors deveria ser zero")
    require(target_counts["primary"] > 0 and target_counts["secondary"] > 0, "canary: tráfego não foi dividido entre primary e secondary")
    require(0.03 <= target_counts["secondary"] / len(router_rows) <= 0.20, "canary: percentual roteado para secondary saiu da faixa esperada")
    require(max(secondary_latencies) >= 300, "canary: não houve pico de latência perceptível na v2")
    require(mean(secondary_latencies) > mean(primary_latencies), "canary: v2 não ficou mais lenta que v1")
    require(versions["v1"] > 0 and versions["v2"] > 0, "canary: cliente não observou respostas das duas versões")
    return {
        "target_counts": dict(target_counts),
        "versions": dict(versions),
        "primary_avg_ms": round(mean(primary_latencies), 2),
        "secondary_avg_ms": round(mean(secondary_latencies), 2),
        "secondary_max_ms": round(max(secondary_latencies), 2),
    }


def scenario_blue_green(router_rows: list[dict[str, str]], traffic_rows: list[dict[str, str]], metrics: dict[str, Any]) -> dict[str, Any]:
    targets = Counter(row["target"] for row in router_rows)
    versions = Counter(row["model_version"] for row in traffic_rows)
    require(targets == {"green": len(router_rows)}, "blue_green: router não direcionou 100% do tráfego para green")
    require(metrics["schema_errors"] == len(router_rows), "blue_green: todas as respostas da v2 deveriam quebrar o schema")
    require(all(row["schema_valid"] == "False" for row in traffic_rows), "blue_green: cliente deveria receber schema inválido em todas as respostas")
    require(versions == {"v2": len(traffic_rows)}, "blue_green: cliente deveria observar apenas v2")
    return {
        "target_counts": dict(targets),
        "versions": dict(versions),
        "schema_errors": metrics["schema_errors"],
    }


def scenario_shadow(router_rows: list[dict[str, str]], traffic_rows: list[dict[str, str]], compare_rows: list[dict[str, str]]) -> dict[str, Any]:
    versions = Counter(row["model_version"] for row in traffic_rows)
    request_to_segment = {row["request_id"]: row["segment"] for row in traffic_rows}
    decision_changes_by_segment: Counter[str] = Counter()
    score_delta_by_segment: dict[str, list[float]] = defaultdict(list)
    for row in compare_rows:
        segment = request_to_segment[row["request_id"]]
        delta = to_float(row["score_delta"])
        if delta is not None:
            score_delta_by_segment[segment].append(delta)
        if row["decision_changed"] == "True":
            decision_changes_by_segment[segment] += 1

    require(versions == {"v1": len(traffic_rows)}, "shadow: cliente deveria continuar vendo apenas a v1")
    require(len(compare_rows) == len(traffic_rows), "shadow: toda requisição deveria gerar comparação secondary")
    require(sum(decision_changes_by_segment.values()) > 0, "shadow: não houve divergências entre primary e secondary")
    north_changes = decision_changes_by_segment["north_store"]
    other_segment_deltas = {
        segment: mean(values)
        for segment, values in score_delta_by_segment.items()
        if segment != "north_store" and values
    }
    north_avg_delta = mean(score_delta_by_segment["north_store"])
    require(north_changes >= 5, "shadow: houve pouca divergência no segmento north_store")
    require(
        north_avg_delta > max(other_segment_deltas.values(), default=0) + 0.05,
        "shadow: o impacto do bias não ficou claramente maior em north_store",
    )
    return {
        "versions": dict(versions),
        "decision_changes_by_segment": dict(decision_changes_by_segment),
        "north_store_avg_delta": round(north_avg_delta, 4),
    }


def scenario_champion(router_rows: list[dict[str, str]], traffic_rows: list[dict[str, str]], compare_rows: list[dict[str, str]]) -> dict[str, Any]:
    versions = Counter(row["model_version"] for row in traffic_rows)
    primary_latencies = [float(row["response_ms"]) for row in router_rows if row["target"] == "primary"]
    secondary_latencies = [float(row["response_ms"]) for row in router_rows if row["target"] == "secondary"]
    usable = [
        row
        for row in compare_rows
        if row["primary_binary_hit"] not in {"", "None"} and row["secondary_binary_hit"] not in {"", "None"}
    ]
    primary_acc = mean(int(row["primary_binary_hit"]) for row in usable)
    secondary_acc = mean(int(row["secondary_binary_hit"]) for row in usable)
    require(versions == {"v1": len(traffic_rows)}, "champion: cliente deveria continuar vendo apenas v1")
    require(len(compare_rows) == len(traffic_rows), "champion: toda requisição deveria gerar comparação challenger")
    require(secondary_acc > primary_acc, "champion: challenger não superou o champion em aderência ao ground truth")
    require(mean(secondary_latencies) > mean(primary_latencies) + 50, "champion: custo extra de latência não apareceu")
    return {
        "versions": dict(versions),
        "primary_accuracy": round(primary_acc, 4),
        "secondary_accuracy": round(secondary_acc, 4),
        "primary_avg_ms": round(mean(primary_latencies), 2),
        "secondary_avg_ms": round(mean(secondary_latencies), 2),
    }


def scenario_rollback(
    router_rows: list[dict[str, str]],
    compare_rows: list[dict[str, str]],
    traffic_rows: list[dict[str, str]],
    metrics: dict[str, Any],
) -> dict[str, Any]:
    versions = Counter(row["model_version"] for row in traffic_rows)
    probe_rows = [row for row in compare_rows if row["request_id"].startswith("probe-drift-")]
    require(metrics["errors"] == 0 and metrics["schema_errors"] == 0, "rollback_funcional: não deveria haver erro técnico ou schema inválido")
    require(versions == {"v1": len(traffic_rows)}, "rollback_funcional: cliente deveria continuar vendo apenas v1")
    require(len(probe_rows) == len(traffic_rows), "rollback_funcional: nem toda requisição do probe foi comparada")
    negative_deltas = [to_float(row["score_delta"]) for row in probe_rows]
    negative_deltas = [delta for delta in negative_deltas if delta is not None]
    decision_changes = sum(1 for row in probe_rows if row["decision_changed"] == "True")
    require(negative_deltas and mean(negative_deltas) < -0.05, "rollback_funcional: a v2 não reduziu score de forma relevante no probe de drift")
    require(decision_changes >= len(probe_rows) * 0.20, "rollback_funcional: o probe não gerou mudanças de decisão suficientes")
    return {
        "versions": dict(versions),
        "probe_avg_score_delta": round(mean(negative_deltas), 4),
        "probe_decision_changes": decision_changes,
        "probe_requests": len(probe_rows),
    }


def build_summary(
    router_rows: list[dict[str, str]],
    compare_rows: list[dict[str, str]],
    traffic_rows: list[dict[str, str]],
    metrics: dict[str, Any],
    health: dict[str, Any],
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "router_targets": dict(Counter(row["target"] for row in router_rows)),
        "traffic_versions": dict(Counter(row["model_version"] for row in traffic_rows)),
        "metrics": metrics,
        "health": health,
        "router_avg_latency_ms": {},
        "router_max_latency_ms": {},
        "compare_rows": len(compare_rows),
    }

    for target in {row["target"] for row in router_rows}:
        target_latencies = [float(row["response_ms"]) for row in router_rows if row["target"] == target]
        if target_latencies:
            summary["router_avg_latency_ms"][target] = round(mean(target_latencies), 2)
            summary["router_max_latency_ms"][target] = round(max(target_latencies), 2)

    if compare_rows:
        request_to_segment = {row["request_id"]: row["segment"] for row in traffic_rows}
        changes = Counter()
        avg_delta: dict[str, list[float]] = defaultdict(list)
        usable = []
        for row in compare_rows:
            segment = request_to_segment.get(row["request_id"], "unknown")
            if row["decision_changed"] == "True":
                changes[segment] += 1
            delta = to_float(row["score_delta"])
            if delta is not None:
                avg_delta[segment].append(delta)
            if row["primary_binary_hit"] not in {"", "None"} and row["secondary_binary_hit"] not in {"", "None"}:
                usable.append(row)
        summary["decision_changes_by_segment"] = dict(changes)
        summary["avg_score_delta_by_segment"] = {
            segment: round(mean(values), 4)
            for segment, values in avg_delta.items()
            if values
        }
        if usable:
            summary["primary_accuracy"] = round(mean(int(row["primary_binary_hit"]) for row in usable), 4)
            summary["secondary_accuracy"] = round(mean(int(row["secondary_binary_hit"]) for row in usable), 4)

    secondary_rows = [row for row in traffic_rows if row["model_version"] == "v2"]
    if secondary_rows:
        approvals = sum(1 for row in secondary_rows if row["decision"] == "approve")
        risky = sum(
            1
            for row in secondary_rows
            if row["decision"] == "approve" and row["ground_truth_default"] == "1"
        )
        summary["v2_approvals"] = approvals
        summary["v2_risky_approvals"] = risky
        summary["v2_risky_approval_rate"] = round(risky / approvals, 4) if approvals else None

    return summary


def execute_scenario(
    scenario: Scenario,
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]], dict[str, Any], dict[str, Any]]:
    ports = scenario_ports(scenario)
    processes = start_stack(scenario.issue_mode, ports)
    try:
        reset_router(ports["router"])
        if TRAFFIC_FILE.exists():
            TRAFFIC_FILE.unlink()
        configure_router(scenario, ports["router"])
        run_traffic(scenario, ports["router"])
        if scenario.router_mode in {"shadow", "champion"}:
            time.sleep(2)
        rows_router = load_csv(ROUTER_FILE)
        rows_compare = load_csv(COMPARE_FILE)
        rows_traffic = load_csv(TRAFFIC_FILE)
        metrics = router_metrics(ports["router"])
        health = {
            "app_v1": service_health(ports["app_v1"]),
            "app_v2": service_health(ports["app_v2"]),
            "router": service_health(ports["router"]),
        }
        require(len(rows_traffic) == scenario.requests, f"{scenario.name}: quantidade de linhas em traffic_results.csv inesperada")
        return rows_router, rows_compare, rows_traffic, metrics, health
    finally:
        stop_processes(processes)


def validate_scenario(scenario: Scenario) -> dict[str, Any]:
    rows_router, rows_compare, rows_traffic, metrics, health = execute_scenario(scenario)
    summary = build_summary(rows_router, rows_compare, rows_traffic, metrics, health)
    try:
        require(
            health["app_v2"].get("issue_mode") == scenario.issue_mode,
            f"{scenario.name}: ISSUE_MODE ativo em app_v2 não corresponde ao esperado",
        )
        require(
            health["router"]["state"]["mode"] == scenario.router_mode,
            f"{scenario.name}: router não ficou no modo esperado",
        )
        if scenario.name == "scenario_1_canary":
            details = scenario_canary(rows_router, rows_traffic, metrics)
        elif scenario.name == "scenario_2_blue_green":
            details = scenario_blue_green(rows_router, rows_traffic, metrics)
        elif scenario.name == "scenario_3_shadow":
            details = scenario_shadow(rows_router, rows_traffic, rows_compare)
        elif scenario.name == "scenario_4_champion_challenger":
            details = scenario_champion(rows_router, rows_traffic, rows_compare)
        else:
            details = scenario_rollback(rows_router, rows_compare, rows_traffic, metrics)
        return {
            "name": scenario.name,
            "status": "passed",
            "metrics": metrics,
            "summary": summary,
            "details": details,
        }
    except Exception as exc:
        raise ValidationError(f"{exc}. summary={json.dumps(summary, ensure_ascii=True)}") from exc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=[scenario.name for scenario in SCENARIOS])
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    if not PYTHON_BIN.exists():
        print(f"Python do ambiente virtual não encontrado em {PYTHON_BIN}", file=sys.stderr)
        return 1

    selected = [scenario for scenario in SCENARIOS if args.scenario in {None, scenario.name}]
    results = []
    exit_code = 0
    for scenario in selected:
        try:
            if args.summary_only:
                rows_router, rows_compare, rows_traffic, metrics, health = execute_scenario(scenario)
                results.append(
                    {
                        "name": scenario.name,
                        "status": "summary",
                        "summary": build_summary(rows_router, rows_compare, rows_traffic, metrics, health),
                    }
                )
            else:
                results.append(validate_scenario(scenario))
        except Exception as exc:  # noqa: BLE001
            exit_code = 1
            results.append(
                {
                    "name": scenario.name,
                    "status": "failed",
                    "error": str(exc),
                }
            )

    print(json.dumps(results, indent=2, ensure_ascii=True))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
