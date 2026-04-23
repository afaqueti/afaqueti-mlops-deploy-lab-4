#!/bin/bash

# Cenário 1: Canary Deployment
# Objetivo: Lançar a nova versão para uma pequena parcela de usuários.
# Anomalia simulada: latency_spike (a nova versão sofre lentidão esporádica).

source .venv/bin/activate

echo "🚀 Iniciando os serviços para cenário CANARY..."
uvicorn app_v1:app --port 8001 > logs/app_v1.log 2>&1 &
PID_V1=$!

ISSUE_MODE=latency_spike uvicorn app_v2:app --port 8002 > logs/app_v2.log 2>&1 &
PID_V2=$!

uvicorn router:app --port 8000 > logs/router.log 2>&1 &
PID_ROUTER=$!

sleep 3

curl -s -X POST http://127.0.0.1:8000/admin/reset -H "Content-Type: application/json" -d '{"delete_existing_files": true}' > /dev/null

echo "⚙️  Roteador: CANARY (10% na versão nova)..."
curl -s -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"canary","canary_percent":0.10,"active_env":"blue"}' > /dev/null

echo "🚦 Gerando tráfego..."
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10 > /dev/null

echo -e "\n📊 Resultados (Canary com latência alta na v2):"
python analyze_results.py

kill $PID_V1 $PID_V2 $PID_ROUTER
echo "✅ Cenário finalizado."
