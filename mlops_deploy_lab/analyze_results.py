import csv
from pathlib import Path
from statistics import mean

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
ROUTER_FILE = LOG_DIR / "router_events.csv"
COMPARE_FILE = LOG_DIR / "comparison_events.csv"
TRAFFIC_FILE = LOG_DIR / "traffic_results.csv"


def load_csv(path: Path):
    if not path.exists():
        print(f"Arquivo não encontrado: {path}")
        return []
    with path.open("r", encoding="utf-8") as fp:
        return list(csv.DictReader(fp))


def summarize_router(rows):
    if not rows:
        return
    print("\n=== Resumo do Router ===")
    by_target = {}
    schema_invalid = 0
    latencies = []
    for row in rows:
        by_target[row["target"]] = by_target.get(row["target"], 0) + 1
        if row["schema_valid"].lower() != "true":
            schema_invalid += 1
        try:
            latencies.append(float(row["response_ms"]))
        except ValueError:
            pass
    print(f"Rotas observadas: {by_target}")
    print(f"Eventos com schema inválido: {schema_invalid}")
    if latencies:
        print(f"Latência média observada pelo router: {round(mean(latencies), 2)} ms")


def summarize_compare(rows):
    if not rows:
        return
    print("\n=== Resumo de Comparação ===")
    decision_changes = sum(1 for row in rows if row["decision_changed"].lower() == "true")
    usable = [row for row in rows if row["primary_binary_hit"] and row["secondary_binary_hit"]]
    primary_hits = [int(row["primary_binary_hit"]) for row in usable]
    secondary_hits = [int(row["secondary_binary_hit"]) for row in usable]
    print(f"Comparações registradas: {len(rows)}")
    print(f"Mudanças de decisão entre versões: {decision_changes}")
    if usable:
        print(f"Acurácia binária champion/primary: {round(mean(primary_hits), 4)}")
        print(f"Acurácia binária challenger/secondary: {round(mean(secondary_hits), 4)}")


def summarize_traffic(rows):
    if not rows:
        return
    print("\n=== Resumo de Tráfego ===")
    statuses = {}
    versions = {}
    for row in rows:
        statuses[row["http_status"]] = statuses.get(row["http_status"], 0) + 1
        versions[row["model_version"]] = versions.get(row["model_version"], 0) + 1
    print(f"HTTP status: {statuses}")
    print(f"Versões recebidas pelo cliente: {versions}")


if __name__ == "__main__":
    summarize_router(load_csv(ROUTER_FILE))
    summarize_compare(load_csv(COMPARE_FILE))
    summarize_traffic(load_csv(TRAFFIC_FILE))
