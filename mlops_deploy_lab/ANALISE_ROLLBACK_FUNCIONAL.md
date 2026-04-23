# Estudo de Caso: Rollback Funcional (Business Drift)

Este documento detalha o comportamento do sistema durante a execução do **Cenário 5 (`run_scenario_5_rollback_funcional.sh`)** e explica o porquê da tomada de decisão em um caso de desvio de regras de negócio.

## 📊 O Cenário
A estratégia adotada foi o **Canary Deployment (50%)**, onde metade do tráfego foi direcionado para a versão estável (`v1`) e a outra metade para a versão candidata (`v2`). A anomalia injetada foi o `business_drift`.

### 1. A Visão Técnica (Monitoramento de TI)
Após a geração do tráfego e análise dos logs pelo roteador, as métricas de infraestrutura se apresentaram da seguinte forma:

- **Erros de Schema (JSON):** 0
- **Latência Média:** 18.99 ms (Rápido e estável)
- **Erros HTTP (500/599):** 0%
- **Sucesso HTTP (200 OK):** 100%

> [!NOTE]
> **Conclusão Técnica:** Sob a ótica estrita de DevOps e Infraestrutura, a API `v2` é um sucesso absoluto. O sistema não tombou, respondeu rápido e respeitou o contrato de dados.

### 2. A Visão Analítica (Monitoramento de Dados)
Apesar do painel técnico estar verde, um analista extraiu a Acurácia Geral de cada versão baseando-se no arquivo final `logs/traffic_results.csv`:

- **Acurácia da v1:** ~89.39%
- **Acurácia da v2:** ~94.05%

> [!CAUTION]
> **A Armadilha do Desbalanceamento:** Se um analista avaliar superficialmente, pode concluir que o modelo novo é melhor (94%). Contudo, esta alta "acurácia" esconde um problema crítico de negócio.

### 3. A Visão de Negócio (Impacto Financeiro)
A anomalia `business_drift` na verdade altera o comportamento do modelo de *Machine Learning*. No código do sistema, essa falha faz com que o modelo **reduza artificialmente a percepção de risco em 40%** para todo e qualquer cliente.

Isso significa que a `v2` se tornou permissiva demais: ela aprova basicamente todos os pedidos de crédito. Como a maioria absoluta dos clientes na vida real (e no nosso tráfego sintético) é de bons pagadores, um modelo que aprova todos terá matematicamente muitos "acertos". Mas os erros que ele comete são fatais: a aprovação em massa de clientes de altíssimo risco.

> [!WARNING]
> A médio prazo, a carteira da empresa sofrerá um forte impacto com o aumento vertiginoso da inadimplência.

---

## 🛑 Decisão Final
**Veredito:** `NO-GO`
**Ação Exigida:** `Rollback Funcional Imediato`

### Por que Funcional?
Porque o sistema técnico (engenharia de software) não apresentou falhas, mas a função de negócio (o cerne da Inteligência Artificial) degringolou. 

**Como executar o Rollback:**
O time deve instruir o roteador a parar o modo Canary imediatamente, fechando a torneira para a `v2` e retornando 100% da carga para a `v1` (estável):
```bash
curl -X POST http://127.0.0.1:8000/admin/config -H "Content-Type: application/json" -d '{"mode":"direct","active_env":"blue"}'
```

---
**Conclusão do Laboratório:** 
O pipeline moderno de MLOps exige monitoramento além da camada de software. Métricas de Drift (Desvio de Dados e de Conceito) precisam estar no mesmo dashboard que as métricas de latência e uptime.
