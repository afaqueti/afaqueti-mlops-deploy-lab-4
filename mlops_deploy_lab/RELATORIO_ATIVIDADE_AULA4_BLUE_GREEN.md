# Relatório de Atividade Prática — Aula 4
**Disciplina:** MLOps - Estratégias de deploy e release  
**Professor:** Faber Xavier  

Este documento contém o preenchimento da atividade prática proposta no arquivo `AtividadeAula4.pdf`, baseando-se na execução do **Cenário 2 (Blue-Green Deployment)**.

---

## Seção 1 — Identificação do grupo e compreensão do cenário

**1. Informe o nome dos integrantes do grupo e o cenário do laboratório que foi executado.**
* **Equipe:** Alessandro Faqueti, Jéssica Silva Costa, Leonardo Souza Santos, Barbara Barreto de Barros, Alisson Rodrigues de Lima
* **Cenário executado:** Cenário 2 - Blue-Green Deployment (`run_scenario_2_blue_green.sh`).

**2. Descreva, em suas próprias palavras, qual era o problema central do cenário e qual era o principal risco associado à mudança.**
* O problema central era realizar a transição completa de tráfego de um ambiente de produção atual (Blue) para um novo ambiente candidato (Green) contendo a nova versão (`v2`) da API de inferência. O principal risco associado a esta nova versão era uma quebra no contrato de dados da API (`schema_break`), onde a resposta JSON retornava em um formato diferente do esperado pelo cliente.

**3. Explique a diferença entre deploy, release e rollout. Em seguida, indique como esses três conceitos aparecem no cenário vivenciado pelo grupo.**
* **Deploy:** É a instalação técnica da nova versão na infraestrutura sem necessariamente receber tráfego de usuários. No laboratório, foi quando a `app_v2.py` foi iniciada na porta 8002 no background.
* **Release:** É a disponibilização lógica da versão para o negócio. Ocorreu quando a v2 foi habilitada como um ambiente válido no `router.py`.
* **Rollout:** É a estratégia de exposição. Neste cenário, o rollout representou a virada imediata de 100% do tráfego do ambiente Blue (v1) para o ambiente Green (v2), configurado através do `active_env: green` no roteador.

**4. Qual estratégia foi utilizada pelo grupo (canary, blue-green, shadow, champion/challenger ou outra)? Explique como essa estratégia funciona no contexto do lab.**
* A estratégia adotada foi a **Blue-Green**. Ela consiste em manter dois ambientes idênticos de produção (Blue para a versão atual estável, Green para a nova versão). No momento do rollout, o roteador redireciona instantaneamente 100% do tráfego do ambiente Blue para o ambiente Green. 

**5. Justifique por que essa estratégia foi a mais adequada para o cenário do grupo. Na resposta, compare sua escolha com pelo menos uma estratégia alternativa que poderia ter sido usada, mas que foi considerada menos apropriada.**
* O Blue-Green é adequado quando há necessidade de uma virada rápida de ambiente e quando se deseja evitar complexidade de compatibilidade concorrente (como ter duas versões de banco de dados rodando simultaneamente). Diferente do **Canary**, onde o tráfego é roteado gradativamente, no Blue-Green a chave vira de uma vez. A principal vantagem é que, em caso de falhas severas (como a quebra de contrato observada), o Rollback é quase instantâneo e idêntico a "desvirar a chave", voltando todo o tráfego para o ambiente Blue íntegro que continua online.

---

## Seção 2 — Critérios de decisão e evidências da execução

**6. Quais critérios ou sinais o grupo definiu para decidir se a nova versão deveria continuar em produção, ser pausada ou revertida? Cite pelo menos três critérios e explique por que eles eram relevantes.**
* **1. Eventos com Schema Inválido:** Fundamental para garantir que a API está mantendo a integridade do contrato JSON esperado pelos consumidores, prevenindo quebras em aplicações clientes.
* **2. Ocorrência de Erros HTTP:** Necessário para identificar timeouts, indisponibilidade ou *crashes* durante a inferência.
* **3. Latência Média:** Para observar se o novo modelo atende aos tempos de resposta definidos em SLA.

**7. Insira um print da tela inicial de execução do cenário, do terminal ou da configuração da estratégia escolhida. Explique o que essa evidência demonstra sobre a preparação do rollout.**
```text
🚀 Iniciando os serviços para cenário BLUE-GREEN...
⚙️  Roteador: BLUE-GREEN (100% tráfego no ambiente Green - v2)...
```
* **Explicação:** Esta evidência de terminal demonstra que o router foi configurado para a estratégia `blue_green` apontando o `active_env` para o ambiente `green` (que roda a `v2`). Todo tráfego a partir daqui será processado pela nova infraestrutura.

**8. Insira um print intermediário ou um trecho de log que mostre a estratégia em operação. Explique o que pode ser observado nessa evidência e por que ela é importante para a análise da mudança.**
```text
=== Resumo do Router ===
Rotas observadas: {'green': 150}
Eventos com schema inválido: 150
Latência média observada pelo router: 68.59 ms
```
* **Explicação:** O resumo comprova que o roteamento Blue-Green funcionou exatamente conforme planejado, já que 100% do tráfego (150 requisições) foi roteado exclusivamente para a rota `green`. A evidência também se torna fundamental para análise, pois revela que **todas** as requisições geraram erro de `schema_break`.

**9. Insira um print final, saída de análise ou trecho de log que sustente a decisão tomada pelo grupo. Explique por que essa evidência indica que a estratégia foi bem-sucedida, malsucedida ou inconclusiva.**
```text
=== Resumo de Tráfego ===
HTTP status: {'200': 150}
Versões recebidas pelo cliente: {'v2': 150}
```
* **Explicação:** O HTTP log mostra que a API continuou operando tecnicamente respondendo HTTP 200 para todas as 150 chamadas da `v2`. No entanto, como observado na evidência anterior, 150 eventos falharam na validação de contrato (schema inválido). Essa evidência indica que o **software em si foi malsucedido** e precisa de reajustes, mas o experimento MLOps nos deu visibilidade instantânea do impacto para um rollback fácil.

**10. Caso o grupo tenha identificado erro, degradação, divergência ou comportamento inesperado, apresente uma evidência específica desse problema e descreva como o grupo interpretou esse sinal.**
* **Evidência:** "Eventos com schema inválido: 150", capturados pelos logs do router.
* **Interpretação:** A API retornava HTTP 200, logo, não havia *crash* interno. Contudo, a nova versão (`v2`) alterou as chaves do dicionário do JSON de resposta (por ex: substituindo `risk_score` por `score`), quebrando a compatibilidade estrutural exigida pelo cliente do modelo.

---

## Seção 3 — Interpretação operacional

**11. A partir da execução do laboratório, explique como a observabilidade ajudou o grupo a tomar decisão. Quais sinais foram mais úteis: logs, comportamento da aplicação, diferenças entre versões, métricas ou outro tipo de evidência?**
* A observabilidade foi imprescindível porque se os monitoramentos estivessem olhando unicamente para logs tradicionais de "Status HTTP 200", a alteração de contrato passaria despercebida já que não houveram exceções fatais e nem lentidão perceptível. A métrica customizada de `schema_valid` implementada pelo router foi o sinal mais útil e assertivo que alertou a necessidade da paralisação.

**12. A decisão final do grupo foi Go, No-Go ou Rollback? Explique a decisão e indique se, no caso de rollback, ele foi predominantemente técnico ou funcional.**
* A decisão foi de **No-Go acompanhado de Rollback Imediato**. Retornamos imediatamente a chave do roteador para `active_env: blue` na configuração. O rollback foi **funcional/contratual** pois, embora a rede e o tempo de resposta do servidor (técnico) estivessem funcionando bem, o formato dos dados retornados para o negócio pelo modelo quebrou o contrato estabelecido.

---

## Seção 4 — Conexão com a realidade profissional do aluno

**13. Relacione o cenário do laboratório com um sistema, processo, pipeline ou rotina que exista na realidade profissional do grupo.**
* Em pipelines de ingestão de dados, este cenário equivale ao lançamento de um novo microserviço *Producer* que joga dados num tópico Kafka. Se a nova versão for colocada em produção alterando o schema de um Payload de JSON em tempo real (removendo ou renomeando colunas esperadas), todos os *Consumers* na ponta final falharão silenciosamente no processamento analítico.

**14. Explique como a estratégia utilizada no lab poderia ser aplicada nesse contexto real.**
* **(a) Ativo da mudança:** Uma nova aplicação Kubernetes de Ingestão de Dados num cluster em nuvem.
* **(b) Principal risco:** A quebra de um contrato (Schema Evolution Break) afetando consumidores dependentes downstream sem causar erros nativos (status 200 na ponta).
* **(c) Monitoramento:** Utilização do Schema Registry e de telemetria no API Gateway avaliando ativamente falhas de deserialização ou métricas de validação de schemas em percentil de tráfego.
* **(d) Decisão:** Se os dashboards de observabilidade acusam picos instantâneos em erros de *data format*, o tráfego de ingestão seria virado do Load Balancer de volta para os pods da versão antiga (`blue`) num rollback de milissegundos.

**15. Caso o contexto real do grupo envolva principalmente pipelines de dados ou ETLs clássicos, explique como a estratégia vivenciada no laboratório precisaria ser adaptada.**
* Para pipelines de ETL Batch clássicos, a analogia Blue-Green seria implementar o Write-Audit-Publish (WAP) Data Pattern ou Blue-Green Data Deployment com Apache Iceberg/Delta Lake. Nesses cenários, os processos rodam os novos cálculos em tabelas "invisíveis" (Green) via clonagem sem *downtime*. Os logs de auditoria validam testes estruturais de Data Quality (Schemas da tabela Green). Se os testes passarem sem corromper colunas ou dados de negócio, os ponteiros do banco trocam a visualização para os usuários para o novo ambiente (Green) de maneira atômica, substituindo as exibições Blue sem impactar dashboards até a constatação de sucesso integral. Em caso de quebra estrutural como evidenciado no cenário laboratorial, a troca não é realizada (Rollback automático para a tabela Blue).
