#!/bin/bash

# Cenário 5: Rollback Funcional
# Objetivo: Simular o caso onde a API responde 200 OK (nenhum erro técnico), mas o modelo começou a aprovar indevidamente clientes ruins, necessitando um rollback por regras de negócio.
# Anomalia simulada: business_drift

source .venv/bin/activate

echo "🚀 Iniciando os serviços para cenário ROLLBACK FUNCIONAL..."
uvicorn app_v1:app --port 8001 > logs/app_v1.log 2>&1 &
PID_V1=$!

ISSUE_MODE=business_drift uvicorn app_v2:app --port 8002 > logs/app_v2.log 2>&1 &
PID_V2=$!

uvicorn router:app --port 8000 > logs/router.log 2>&1 &
PID_ROUTER=$!

sleep 3

curl -s -X POST http://127.0.0.1:8000/admin/reset -H "Content-Type: application/json" -d '{"delete_existing_files": true}' > /dev/null

echo "⚙️  Roteador: 50% tráfego para a versão nova (v2) simulando uma promoção avançada..."
curl -s -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"canary","canary_percent":0.50,"active_env":"blue"}' > /dev/null

echo "🚦 Gerando tráfego..."
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10 > /dev/null

echo -e "\n📊 Resultados (Business Drift: Sem erros técnicos, mas métricas de negócio piores):"
python analyze_results.py

kill $PID_V1 $PID_V2 $PID_ROUTER
echo "✅ Cenário finalizado."
