#!/bin/bash

# Cenário 4: Champion/Challenger
# Objetivo: Rodar as duas versões (Champion=v1, Challenger=v2) e avaliar resultados para quem se sai melhor em métricas de negócio antes de promover.
# Anomalia simulada: better_but_costly (a nova versão acerta mais, porém consome mais infra/latência).

source .venv/bin/activate

echo "🚀 Iniciando os serviços para cenário CHAMPION/CHALLENGER..."
uvicorn app_v1:app --port 8001 > logs/app_v1.log 2>&1 &
PID_V1=$!

ISSUE_MODE=better_but_costly uvicorn app_v2:app --port 8002 > logs/app_v2.log 2>&1 &
PID_V2=$!

uvicorn router:app --port 8000 > logs/router.log 2>&1 &
PID_ROUTER=$!

sleep 3

curl -s -X POST http://127.0.0.1:8000/admin/reset -H "Content-Type: application/json" -d '{"delete_existing_files": true}' > /dev/null

echo "⚙️  Roteador: CHAMPION/CHALLENGER..."
curl -s -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"champion"}' > /dev/null

echo "🚦 Gerando tráfego..."
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10 > /dev/null

echo -e "\n📊 Resultados (Champion vs Challenger - V2 é melhor mas lenta):"
python analyze_results.py

kill $PID_V1 $PID_V2 $PID_ROUTER
echo "✅ Cenário finalizado."
