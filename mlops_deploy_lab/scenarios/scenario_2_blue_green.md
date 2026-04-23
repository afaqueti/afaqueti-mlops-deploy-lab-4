# Cenário 2 — Blue-Green para mudança de contrato / schema

## Situação
A equipe acredita que a nova versão da API (v2) melhora o serviço, mas uma revisão superficial sugere que o payload de resposta pode não ser compatível com consumidores existentes.

## Comportamento a simular
Suba a v2 com:

```bash
ISSUE_MODE=schema_break uvicorn app_v2:app --port 8002 --reload
```

## Missão do grupo
1. Evitar uma troca direta e irreversível.
2. Preparar o ambiente "green" com a v2.
3. Trocar o ambiente ativo e observar o que acontece com o schema recebido pelo cliente.
4. Decidir se a mudança deve seguir ou ser revertida.

## Sugestão inicial
Esse cenário foi pensado para discussão de **blue-green**, porque a convivência parcial entre versões pode não resolver o problema de compatibilidade.

## Passo a passo recomendado
Reinicie a stack com a v2 no modo de quebra de contrato:

```bash
./scripts/stop_project.sh
ISSUE_MODE=schema_break ./scripts/start_project.sh
```

Confirme que a v2 está no modo correto:

```bash
curl -s http://127.0.0.1:8002/health
```

Antes de trocar o ambiente ativo, vale inspecionar diretamente o payload da v2:

```bash
curl -s -X POST http://127.0.0.1:8002/predict \
  -H "Content-Type: application/json" \
  -d '{"request_id":"schema-check","age":35,"income":6000,"debt_ratio":0.30,"credit_score":710,"months_employed":24,"region":"BR-SE","channel":"app","ground_truth_default":0}'
```

O resultado esperado aqui é uma resposta com `score`, e não com `risk_score`.

Limpe logs e métricas:

```bash
curl -X POST http://127.0.0.1:8000/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"delete_existing_files": true}'
```

Ative o ambiente green:

```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"blue_green","canary_percent":0.10,"active_env":"green"}'
```

Gere tráfego e analise:

```bash
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 120 --sleep-ms 5
python analyze_results.py
```

## Evidências mínimas para considerar o teste válido
- Todo o tráfego deve ir para `green`.
- O cliente deve observar apenas `v2`.
- Todas as respostas devem ser marcadas como schema inválido pelo router.
- O ambiente deve parecer tecnicamente saudável, mas funcionalmente incompatível com o contrato esperado.

## Interpretação esperada
- A troca para green deve ser considerada insegura porque quebra compatibilidade do payload.
- O rollback deve ser rápido, porque esse tipo de erro afeta todos os consumidores imediatamente.

## Armadilhas comuns
- Testar blue-green sem inspecionar o payload da v2 antes da troca.
- Misturar `canary` com esse cenário. O ponto aqui é justamente validar a troca integral de ambiente.
- Esquecer de voltar `active_env` para `blue` depois da discussão, se quiser reaproveitar a stack.

## Perguntas para responder
- A troca para o ambiente green foi segura?
- O cliente continua recebendo o schema esperado?
- O rollback aqui deve ser rápido? Por quê?
