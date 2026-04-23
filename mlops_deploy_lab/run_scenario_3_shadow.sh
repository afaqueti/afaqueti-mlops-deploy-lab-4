#!/bin/bash

# Cenário 3: Shadow Deployment
# Objetivo: Enviar o tráfego real do cliente apenas para v1, mas replicar a requisição de forma invisível para v2 comparar.
# Anomalia simulada: segment_bias (a nova versão piora o resultado propositalmente apenas para clientes do Nordeste na Loja).

source .venv/bin/activate

echo "🚀 Iniciando os serviços para cenário SHADOW..."
uvicorn app_v1:app --port 8001 > logs/app_v1.log 2>&1 &
PID_V1=$!

ISSUE_MODE=segment_bias uvicorn app_v2:app --port 8002 > logs/app_v2.log 2>&1 &
PID_V2=$!

uvicorn router:app --port 8000 > logs/router.log 2>&1 &
PID_ROUTER=$!

sleep 3

curl -s -X POST http://127.0.0.1:8000/admin/reset -H "Content-Type: application/json" -d '{"delete_existing_files": true}' > /dev/null

echo "⚙️  Roteador: SHADOW (Cliente recebe v1, mas v2 processa invisivelmente)..."
curl -s -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"shadow"}' > /dev/null

echo "🚦 Gerando tráfego..."
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10 > /dev/null

echo -e "\n📊 Resultados (Shadow com viés em segmentação específica):"
python analyze_results.py

kill $PID_V1 $PID_V2 $PID_ROUTER
echo "✅ Cenário finalizado."
