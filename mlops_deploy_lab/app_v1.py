import math
import os
import random
import time
from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Inference API v1", version="1.0")
SEED = int(os.getenv("MODEL_SEED", "42"))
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
    z += (payload.debt_ratio - 0.45) * 4.2
    z += (650 - payload.credit_score) / 115
    z += -min(payload.income / 18000, 1.8)
    z += -min(payload.months_employed / 72, 1.2)
    z += 0.20 if payload.channel == "store" else 0.0
    z += 0.12 if payload.region in {"BR-NE", "BR-N"} else 0.0
    z += 0.25 if payload.age < 23 else 0.0
    z += random.uniform(-0.015, 0.015)
    return round(sigmoid(z), 4)


def decision_from_score(score: float) -> str:
    if score >= 0.66:
        return "reject"
    if score >= 0.40:
        return "review"
    return "approve"


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model_version": "v1"}


@app.post("/predict")
def predict(payload: CreditRequest) -> dict:
    started = time.perf_counter()
    score = score_request(payload)
    decision = decision_from_score(score)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "request_id": payload.request_id,
        "model_version": "v1",
        "risk_score": score,
        "decision": decision,
        "latency_ms": elapsed_ms,
    }
