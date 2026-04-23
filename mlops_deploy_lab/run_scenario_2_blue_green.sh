#!/bin/bash

# Cenário 2: Blue-Green Deployment
# Objetivo: Mudar todo o tráfego de vez para o novo ambiente (Green).
# Anomalia simulada: schema_break (a nova versão retorna um formato JSON diferente, quebrando o cliente).

source .venv/bin/activate

echo "🚀 Iniciando os serviços para cenário BLUE-GREEN..."
uvicorn app_v1:app --port 8001 > logs/app_v1.log 2>&1 &
PID_V1=$!

ISSUE_MODE=schema_break uvicorn app_v2:app --port 8002 > logs/app_v2.log 2>&1 &
PID_V2=$!

uvicorn router:app --port 8000 > logs/router.log 2>&1 &
PID_ROUTER=$!

sleep 5

curl -s -X POST http://127.0.0.1:8000/admin/reset -H "Content-Type: application/json" -d '{"delete_existing_files": true}' > /dev/null

echo "⚙️  Roteador: BLUE-GREEN (100% tráfego no ambiente Green - v2)..."
curl -s -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"blue_green","active_env":"green"}' > /dev/null

echo "🚦 Gerando tráfego..."
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10 > /dev/null

echo -e "\n📊 Resultados (Blue-Green com quebra de contrato na v2):"
python analyze_results.py

kill $PID_V1 $PID_V2 $PID_ROUTER
echo "✅ Cenário finalizado."
