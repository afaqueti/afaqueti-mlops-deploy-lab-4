# Cenário 4 — Champion / Challenger com troca entre qualidade e custo

## Situação
A v1 é o champion atual. A v2 foi treinada com uma abordagem que promete melhorar a aderência ao comportamento real dos clientes, mas ela também consome mais tempo de inferência.

## Comportamento a simular
Suba a v2 com:

```bash
ISSUE_MODE=better_but_costly uvicorn app_v2:app --port 8002 --reload
```

## Missão do grupo
1. Usar a v1 como resposta oficial.
2. Comparar a v2 em paralelo como challenger.
3. Analisar se a melhoria de qualidade compensa o custo adicional.
4. Definir recomendação final de promoção.

## Sugestão inicial
Esse cenário foi pensado para **champion/challenger**.

## Passo a passo recomendado
Reinicie a stack com a v2 no modo `better_but_costly`:

```bash
./scripts/stop_project.sh
ISSUE_MODE=better_but_costly ./scripts/start_project.sh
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

Use uma amostra maior para reduzir ruído na comparação de qualidade:

```bash
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 250 --sleep-ms 5
python analyze_results.py
```

Se o ganho de qualidade estiver muito instável, suba para `400` requests antes de concluir.

## Evidências mínimas para considerar o teste válido
- O cliente deve continuar recebendo apenas `v1`.
- Deve existir uma comparação challenger para cada requisição.
- A acurácia binária da `v2` deve ficar igual ou levemente melhor que a da `v1`.
- A latência da `v2` deve ficar claramente pior do que a da `v1`.

## Interpretação esperada
- Esse cenário foi desenhado para mostrar uma troca real de engenharia: pequena melhora de qualidade com custo operacional maior.
- A conclusão correta não é automaticamente promover. O grupo deve pesar ganho de qualidade contra custo e SLO.

## Armadilhas comuns
- Declarar vitória da v2 com amostra pequena demais.
- Esquecer que o cliente continua vendo apenas o champion.
- Discutir apenas acurácia e ignorar a diferença grande de latência.

## Perguntas para responder
- O challenger foi melhor que o champion em aderência ao ground truth?
- O custo de latência observado é aceitável?
- A recomendação do grupo é substituir o champion agora, depois ou não substituir?
