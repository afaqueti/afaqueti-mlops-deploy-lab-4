# Cenário 3 — Shadow para observar desvio em segmento específico

## Situação
A nova versão do modelo (v2) parece promissora, mas ainda não há confiança para deixá-la responder diretamente ao usuário. Existe a suspeita de que ela se comporte pior em um segmento específico de entrada.

## Comportamento a simular
Suba a v2 com:

```bash
ISSUE_MODE=segment_bias uvicorn app_v2:app --port 8002 --reload
```

## Missão do grupo
1. Manter a v1 como resposta oficial ao usuário.
2. Enviar o mesmo tráfego também para a v2.
3. Comparar diferenças de score e decisão entre as duas versões.
4. Decidir se a v2 está pronta para ser promovida.

## Sugestão inicial
Esse cenário foi pensado para **shadow deployment**.

## Passo a passo recomendado
Reinicie a stack com a v2 no modo de viés por segmento:

```bash
./scripts/stop_project.sh
ISSUE_MODE=segment_bias ./scripts/start_project.sh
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

Ative shadow deployment:

```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"shadow","canary_percent":0.10,"active_env":"blue"}'
```

Gere tráfego:

```bash
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 5
python analyze_results.py
```

Se o grupo quiser reforçar ainda mais o sinal do segmento afetado, aumente para `200` ou `250` requests.

## Evidências mínimas para considerar o teste válido
- O cliente deve observar apenas respostas da `v1`.
- O arquivo `logs/comparison_events.csv` deve ter uma comparação para cada requisição enviada.
- Deve haver mudanças de score e algumas mudanças de decisão ao comparar `primary` e `secondary`.
- O efeito mais forte deve aparecer no segmento `north_store`, que representa `BR-NE` com canal `store`.

## Como ler o resultado
- `logs/traffic_results.csv` mostra o que o cliente recebeu. Nesse cenário deve seguir em `v1`.
- `logs/comparison_events.csv` mostra a comparação entre champion e shadow.
- Se as maiores divergências estiverem concentradas em `north_store`, o teste reproduziu corretamente o problema.

## Armadilhas comuns
- Esperar que o usuário final veja `v2` em shadow. Não deve ver.
- Tentar decidir promoção olhando só para latência. Aqui o foco é desvio por segmento.
- Rodar muito pouco tráfego e concluir cedo. Com amostra pequena o viés pode parecer aleatório.

## Perguntas para responder
- Houve divergência relevante entre as versões?
- Essas divergências parecem aleatórias ou concentradas em um tipo de cliente?
- O grupo recomendaria liberar a v2 para tráfego real neste momento?
