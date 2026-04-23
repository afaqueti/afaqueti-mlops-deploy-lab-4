# Documentação de Execução de Cenários (MLOps Deploy Lab)

Este documento descreve os scripts automatizados criados para facilitar a execução e análise dos cenários práticos de deployment do laboratório.

## 🚀 Visão Geral

Para simplificar a rotina do Engenheiro de Dados e padronizar as análises, foram gerados scripts em Bash (`.sh`) que automatizam o pipeline de ponta a ponta. Em vez de abrir múltiplos terminais e disparar comandos individualmente, você pode usar os scripts para rodar todo o ecossistema com um único comando.

Cada script executa automaticamente as seguintes tarefas:
1. Ativa o ambiente virtual Python (`.venv`).
2. Sobe as APIs em background:
   - `app_v1` na porta 8001 (Versão Estável).
   - `app_v2` na porta 8002 (Versão Candidata com uma falha específica simulada).
   - `router` na porta 8000 (O gerenciador de tráfego).
3. Aguarda os serviços iniciarem.
4. Reseta os logs antigos para não misturar os resultados.
5. Configura o roteador de tráfego para a estratégia desejada (Canary, Blue-Green, Shadow, etc) via chamada de API.
6. Aciona o `traffic_generator.py` simulando centenas de requisições reais.
7. Executa o `analyze_results.py` imprimindo um resumo gerencial com as métricas extraídas.
8. Mata (encerra) todas as APIs graciosamente para liberar as portas (8000, 8001 e 8002).

---

## 🛠️ Como Executar os Scripts

Todos os scripts estão na raiz do projeto. Para rodar um teste, abra o seu terminal na pasta raiz do projeto e execute:

```bash
bash <nome-do-script.sh>
```
*Exemplo:*
```bash
bash run_scenario_1_canary.sh
```

---

## 📋 Catálogo de Cenários


### `run_scenario_1_canary.sh`
- **Estratégia do Roteador:** Canary
- **Variável ISSUE_MODE:** `latency_spike`
- **O que testar:** Analise no log gerado como o tempo de latência médio piora, mesmo roteando apenas 10% do tráfego. O objetivo é decidir se essa latência é tolerável ou exige rollback.

### `run_scenario_2_blue_green.sh`
- **Estratégia do Roteador:** Blue-Green
- **Variável ISSUE_MODE:** `schema_break`
- **O que testar:** Todo o tráfego vira para a nova versão de uma só vez. A v2 começa a retornar um JSON malformado. Isso causará um pico de erros (HTTP 599). O objetivo é demonstrar a necessidade de um Rollback Imediato (retorno imediato para a cor anterior).

### `run_scenario_3_shadow.sh`
- **Estratégia do Roteador:** Shadow
- **Variável ISSUE_MODE:** `segment_bias`
- **O que testar:** O cliente só recebe os dados da v1 (confiável). Porém, o roteador envia silenciosamente cópias das requisições para a v2 e compara as respostas. A anomalia injetada faz a v2 errar nas previsões de clientes do "Nordeste na Loja". Analise o bloco de "Mudanças de decisão" nas métricas finais.

### `run_scenario_4_champion.sh`
- **Estratégia do Roteador:** Champion/Challenger
- **Variável ISSUE_MODE:** `better_but_costly`
- **O que testar:** Uma competição analítica direta. A v2 acerta muito mais o resultado real (Acurácia), mas cobra um preço computacional alto (latência). A decisão envolve balancear Custo vs Performance.

### `run_scenario_5_rollback_funcional.sh`
- **Estratégia do Roteador:** Canary (50% do tráfego)
- **Variável ISSUE_MODE:** `business_drift`
- **O que testar:** Não há erros técnicos de rede (HTTP 200). Mas a v2 foi mal treinada e aprova clientes altamente arriscados. Demonstra um cenário de *Rollback Funcional*, onde a observabilidade de negócio é essencial, pois os monitoramentos clássicos de T.I (latência e uptime) estarão verdes.

---

## 🔍 Entendendo os Logs Gerados

Ao final da execução de qualquer script, o sistema irá apresentar:

1. **Resumo do Router:** Quantas chamadas foram para `primary` (v1) e `secondary` (v2), e qual a latência média do roteamento.
2. **Resumo de Comparação:** Fundamental no modo Champion/Shadow, indicando quantas vezes as duas versões discordaram.
3. **Resumo de Tráfego:** Volume de Códigos HTTP (ex: 200 = Sucesso, 599 = Falha/Timeout).
