# Cenário 1 — Canary para validar latência antes de ampliar rollout

## Situação
A versão atual da API de inferência (v1) está estável e atende a operação com boa previsibilidade. A equipe de ciência de dados entregou uma nova versão (v2), mas há suspeita de que ela consome mais recursos e possa aumentar a latência em produção.

## Comportamento a simular
Suba a v2 com:

```bash
ISSUE_MODE=latency_spike uvicorn app_v2:app --port 8002 --reload
```

## Missão do grupo
1. Escolher uma estratégia de rollout apropriada.
2. Configurar o router para enviar apenas uma parte do tráfego para a v2.
3. Observar latência, erros e distribuição do tráfego.
4. Decidir se a mudança deve avançar, pausar ou voltar.

## Sugestão inicial
Um caminho natural é começar com **canary** e algo entre 5% e 10% do tráfego.

## Passo a passo recomendado
Para evitar contaminação de um cenário pelo anterior, reinicie sempre a stack antes de começar:

```bash
./scripts/stop_project.sh
ISSUE_MODE=latency_spike ./scripts/start_project.sh
```

Confirme que a v2 subiu com o comportamento correto:

```bash
curl -s http://127.0.0.1:8002/health
curl -s http://127.0.0.1:8000/health
```

Limpe métricas e logs antes do teste:

```bash
curl -X POST http://127.0.0.1:8000/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"delete_existing_files": true}'
```

Configure o router em canary com 10% para a nova versão:

```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"canary","canary_percent":0.10,"active_env":"blue"}'
```

Gere tráfego suficiente para o spike de latência aparecer de forma consistente:

```bash
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 300 --sleep-ms 5
python analyze_results.py
```

## Evidências mínimas para considerar o teste válido
- O cliente deve observar respostas de `v1` e `v2` em `logs/traffic_results.csv`.
- A maior parte do tráfego deve continuar em `primary`, com uma parcela pequena em `secondary`.
- A latência média de `secondary` deve ficar claramente maior do que a de `primary`.
- Deve existir pelo menos um pico alto de latência na v2. Em geral esse pico aparece acima de `300 ms`.
- Não deve haver erro de schema neste cenário.

## Interpretação esperada
- Se a v2 ficou muito mais lenta mesmo com apenas 10% do tráfego, o rollout não deve ser ampliado.
- Nesse caso a ação correta costuma ser pausar o rollout, não necessariamente promover rollback técnico completo.

## Armadilhas comuns
- Não trocar apenas a config do router. A `app_v2` precisa ser reiniciada com `ISSUE_MODE=latency_spike`.
- Usar poucas requisições, como `50` ou `80`, pode esconder o pico de latência.
- Rodar cenários em sequência sem `admin/reset` dificulta a leitura dos logs.

## Perguntas para responder
- A v2 apresenta latência aceitável para aumentar o rollout?
- O problema é suficiente para declarar No-Go?
- Caso o grupo decida voltar, isso seria rollback técnico ou apenas interrupção do rollout?
