import math
import os
import random
import time
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Inference API v2", version="2.0")
SEED = int(os.getenv("MODEL_SEED", "84"))
ISSUE_MODE = os.getenv("ISSUE_MODE", "none").strip().lower()
random.seed(SEED)


class CreditRequest(BaseModel):
    request_id: str
    age: int = Field(ge=18, le=90)
    income: float = Field(gt=0)
    debt_ratio: float = Field(ge=0, le=1)
    credit_score: int = Field(ge=300, le=900)
    months_employed: int = Field(ge=0)
    region: str = Field(default="BR-SE")
    channel: str = Field(default="app")
    ground_truth_default: int | None = Field(default=None, ge=0, le=1)


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def score_request(payload: CreditRequest) -> float:
    z = 0.0
    z += (payload.debt_ratio - 0.42) * 4.0
    z += (660 - payload.credit_score) / 122
    z += -min(payload.income / 19000, 1.9)
    z += -min(payload.months_employed / 84, 1.3)
    z += 0.15 if payload.channel == "store" else 0.0
    z += 0.08 if payload.region in {"BR-NE", "BR-N"} else 0.0
    z += 0.18 if payload.age < 23 else 0.0

    if ISSUE_MODE == "segment_bias":
        if payload.region == "BR-NE" and payload.channel == "store":
            z += 0.55
    elif ISSUE_MODE == "business_drift":
        if payload.income < 2800 and payload.debt_ratio > 0.48:
            z -= 0.55  # approves more risky users than it should
    elif ISSUE_MODE == "better_but_costly":
        if payload.ground_truth_default is not None:
            z += 0.25 if payload.ground_truth_default == 1 else -0.18

    z += random.uniform(-0.01, 0.01)
    return round(sigmoid(z), 4)


def decision_from_score(score: float) -> str:
    if score >= 0.63:
        return "reject"
    if score >= 0.37:
        return "review"
    return "approve"


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "model_version": "v2",
        "issue_mode": ISSUE_MODE,
    }


@app.post("/predict")
def predict(payload: CreditRequest):
    started = time.perf_counter()

    if ISSUE_MODE == "latency_spike":
        if random.random() < 0.12:
            time.sleep(0.45)
        else:
            time.sleep(0.03)
    elif ISSUE_MODE == "better_but_costly":
        time.sleep(0.12)
    else:
        time.sleep(0.02)

    score = score_request(payload)
    decision = decision_from_score(score)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)

    if ISSUE_MODE == "schema_break":
        return {
            "request_id": payload.request_id,
            "model_version": "v2",
            "score": score,
            "decision": decision,
            "latency_ms": elapsed_ms,
        }

    return {
        "request_id": payload.request_id,
        "model_version": "v2",
        "risk_score": score,
        "decision": decision,
        "latency_ms": elapsed_ms,
    }
