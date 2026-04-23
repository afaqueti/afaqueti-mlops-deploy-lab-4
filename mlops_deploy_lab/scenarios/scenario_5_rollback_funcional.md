# Cenário 5 — Rollback funcional quando o sistema parece saudável, mas a decisão piora

## Situação
A equipe técnica observa que a nova versão da API não gera erros, responde rápido e aparenta estar estável. No entanto, o time de risco suspeita que a lógica da nova versão está aprovando clientes que deveriam ser tratados com mais cautela.

## Comportamento a simular
Suba a v2 com:

```bash
ISSUE_MODE=business_drift uvicorn app_v2:app --port 8002 --reload
```

## Missão do grupo
1. Colocar a nova versão em operação de forma controlada.
2. Observar se os sinais técnicos continuam saudáveis.
3. Analisar se o comportamento funcional da decisão continua aceitável.
4. Decidir se a recomendação deve ser manter, pausar ou voltar.

## Sugestão inicial
Esse cenário foi desenhado para discutir **rollback funcional**. A tecnologia pode parecer estável enquanto a regra de negócio piora.

## Abordagem recomendada para garantir o teste
Para esse cenário, usar apenas tráfego aleatório pode esconder o problema. O jeito mais seguro de demonstrar o drift é comparar `v1` e `v2` com o mesmo conjunto de entradas em **champion/challenger**, mantendo a `v1` como resposta oficial.

## Passo a passo recomendado
Reinicie a stack com a v2 em `business_drift`:

```bash
./scripts/stop_project.sh
ISSUE_MODE=business_drift ./scripts/start_project.sh
```

Valide o health:

```bash
curl -s http://127.0.0.1:8002/health
curl -s http://127.0.0.1:8000/health
```

Limpe logs e métricas:

```bash
curl -X POST http://127.0.0.1:8000/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"delete_existing_files": true}'
```

Ative champion/challenger:

```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"champion","canary_percent":0.10,"active_env":"blue"}'
```

Agora envie um conjunto focado de casos que ativam o drift de negócio:

```bash
python - <<'PY'
import requests

url = "http://127.0.0.1:8000/predict"

for i in range(180):
    payload = {
        "request_id": f"probe-drift-{i:03d}",
        "age": 30 + (i % 5),
        "income": 1800 + ((i % 5) * 180),
        "debt_ratio": round(0.50 + ((i % 4) * 0.03), 2),
        "credit_score": 670 + ((i % 6) * 5),
        "months_employed": 6 + ((i % 4) * 3),
        "region": "BR-SE",
        "channel": "app",
        "ground_truth_default": 1,
    }
    response = requests.post(url, json=payload, timeout=3)
    response.raise_for_status()

print("Probes enviados com sucesso.")
PY
```

Depois analise os resultados:

```bash
python analyze_results.py
```

Para resumir apenas os probes de drift:

```bash
python - <<'PY'
import csv
from statistics import mean

with open("logs/comparison_events.csv", encoding="utf-8") as fp:
    rows = [row for row in csv.DictReader(fp) if row["request_id"].startswith("probe-drift-")]

deltas = [float(row["score_delta"]) for row in rows if row["score_delta"] not in {"", "None"}]
changes = sum(row["decision_changed"].lower() == "true" for row in rows)

print("probes:", len(rows))
print("avg_score_delta:", round(mean(deltas), 4))
print("decision_changes:", changes)
PY
```

## Evidências mínimas para considerar o teste válido
- O sistema deve parecer tecnicamente saudável: sem erro 500 e sem schema inválido.
- O cliente deve continuar vendo apenas `v1`.
- A comparação deve mostrar que a `v2` reduz o score médio nesses probes.
- Deve haver várias mudanças de decisão entre `v1` e `v2` para os mesmos inputs.

## Interpretação esperada
- Mesmo sem indisponibilidade, existe motivo para interromper a promoção.
- Esse é o caso clássico de rollback funcional: a plataforma está no ar, mas a decisão de negócio piorou.

## Armadilhas comuns
- Testar só com tráfego aleatório e concluir que está tudo bem.
- Usar `canary` e perder a possibilidade de comparar as duas versões sobre o mesmo input.
- Olhar apenas para `errors` e `schema_errors` e ignorar a mudança de comportamento da decisão.

## Perguntas para responder
- Existe motivo para voltar mesmo sem erro 500 ou indisponibilidade?
- O rollback aqui é técnico, funcional ou os dois?
- Que evidências o grupo apresentaria para convencer o negócio a interromper a promoção?
