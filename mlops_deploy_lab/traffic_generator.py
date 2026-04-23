import argparse
import csv
import random
import statistics
import string
import time
from pathlib import Path

import requests

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
OUTPUT_FILE = LOG_DIR / "traffic_results.csv"


def make_request_id(i: int) -> str:
    suffix = ''.join(random.choices(string.ascii_lowercase + string.digits, k=4))
    return f"req-{i:04d}-{suffix}"


def generate_profile(i: int) -> dict:
    segment = random.choices(
        ["standard", "fragile", "premium", "young_store", "north_store"],
        weights=[0.42, 0.22, 0.12, 0.12, 0.12],
        k=1,
    )[0]

    if segment == "standard":
        age = random.randint(25, 55)
        income = random.randint(3500, 12000)
        debt_ratio = round(random.uniform(0.15, 0.52), 2)
        credit_score = random.randint(580, 760)
        months_employed = random.randint(8, 96)
        region = "BR-SE"
        channel = "app"
    elif segment == "fragile":
        age = random.randint(21, 48)
        income = random.randint(1200, 3200)
        debt_ratio = round(random.uniform(0.45, 0.80), 2)
        credit_score = random.randint(420, 640)
        months_employed = random.randint(0, 24)
        region = random.choice(["BR-SE", "BR-CO"])
        channel = random.choice(["app", "store"])
    elif segment == "premium":
        age = random.randint(30, 65)
        income = random.randint(8000, 24000)
        debt_ratio = round(random.uniform(0.08, 0.33), 2)
        credit_score = random.randint(700, 840)
        months_employed = random.randint(18, 180)
        region = "BR-S"
        channel = "app"
    elif segment == "young_store":
        age = random.randint(18, 24)
        income = random.randint(1000, 3500)
        debt_ratio = round(random.uniform(0.35, 0.76), 2)
        credit_score = random.randint(430, 660)
        months_employed = random.randint(0, 18)
        region = "BR-SE"
        channel = "store"
    else:  # north_store
        age = random.randint(20, 50)
        income = random.randint(1300, 5200)
        debt_ratio = round(random.uniform(0.28, 0.74), 2)
        credit_score = random.randint(450, 700)
        months_employed = random.randint(1, 36)
        region = "BR-NE"
        channel = "store"

    risk_index = 0.0
    risk_index += debt_ratio * 0.55
    risk_index += (680 - credit_score) / 1000
    risk_index += 0.18 if income < 2500 else 0.0
    risk_index += 0.10 if months_employed < 6 else 0.0
    risk_index += 0.08 if channel == "store" else 0.0
    risk_index += 0.10 if region == "BR-NE" else 0.0
    ground_truth_default = 1 if risk_index >= 0.44 else 0

    return {
        "request_id": make_request_id(i),
        "age": age,
        "income": income,
        "debt_ratio": debt_ratio,
        "credit_score": credit_score,
        "months_employed": months_employed,
        "region": region,
        "channel": channel,
        "ground_truth_default": ground_truth_default,
        "segment": segment,
    }


def run(endpoint: str, total_requests: int, sleep_ms: int) -> None:
    rows = []
    latencies = []
    errors = 0
    schema_errors = 0
    versions = {}

    with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as fp:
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

        for i in range(total_requests):
            payload = generate_profile(i)
            started = time.perf_counter()
            try:
                response = requests.post(endpoint, json=payload, timeout=3.0)
                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                body = response.json()
                schema_valid = bool(body.get("schema_valid", False))
                if not schema_valid:
                    schema_errors += 1
                model_version = body.get("model_version", "unknown")
                versions[model_version] = versions.get(model_version, 0) + 1
                writer.writerow(
                    [
                        payload["request_id"],
                        payload["segment"],
                        response.status_code,
                        elapsed_ms,
                        model_version,
                        body.get("decision"),
                        body.get("risk_score"),
                        schema_valid,
                        body.get("router_error"),
                        payload["ground_truth_default"],
                    ]
                )
                latencies.append(elapsed_ms)
                rows.append(response.status_code)
            except Exception as exc:  # noqa: BLE001
                elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
                writer.writerow(
                    [
                        payload["request_id"],
                        payload["segment"],
                        599,
                        elapsed_ms,
                        "none",
                        None,
                        None,
                        False,
                        str(exc),
                        payload["ground_truth_default"],
                    ]
                )
                errors += 1

            if sleep_ms > 0:
                time.sleep(sleep_ms / 1000)

    success = len([code for code in rows if code == 200])
    p95 = percentile(latencies, 95)
    avg_latency = round(statistics.mean(latencies), 2) if latencies else None
    print("\n=== Resumo do Tráfego ===")
    print(f"Endpoint: {endpoint}")
    print(f"Requisições enviadas: {total_requests}")
    print(f"Sucessos HTTP 200: {success}")
    print(f"Erros de transporte/timeouts: {errors}")
    print(f"Erros de schema observados: {schema_errors}")
    print(f"Latência média (ms): {avg_latency}")
    print(f"Latência p95 (ms): {p95}")
    print(f"Versões observadas: {versions}")
    print(f"Resultados detalhados em: {OUTPUT_FILE}")


def percentile(values: list[float], p: int):
    if not values:
        return None
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, round((p / 100) * (len(ordered) - 1))))
    return round(ordered[k], 2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gera tráfego para o laboratório de deploy.")
    parser.add_argument("--endpoint", default="http://127.0.0.1:8000/predict")
    parser.add_argument("--requests", type=int, default=120)
    parser.add_argument("--sleep-ms", type=int, default=10)
    args = parser.parse_args()
    run(args.endpoint, args.requests, args.sleep_ms)
