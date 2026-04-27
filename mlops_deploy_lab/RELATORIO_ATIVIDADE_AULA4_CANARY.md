# Relatório de Atividade Prática — Aula 4
**Disciplina:** MLOps - Estratégias de deploy e release  
**Professor:** Faber Xavier  

Este documento contém o preenchimento da atividade prática proposta no arquivo `AtividadeAula4.pdf`, baseando-se na execução do **Cenário 1 (Canary Deployment com Latência Alta)**.

---

## Seção 1 — Identificação do grupo e compreensão do cenário

**1. Informe o nome dos integrantes do grupo e o cenário do laboratório que foi executado.**
* **Equipe:** Alessandro Faqueti, Jéssica Silva Costa, Leonardo Souza Santos, Barbara Barreto de Barros, Alisson Rodrigues de Lima
* **Cenário executado:** Cenário 1 - Canary Deployment (`run_scenario_1_canary.sh`).

**2. Descreva, em suas próprias palavras, qual era o problema central do cenário e qual era o principal risco associado à mudança.**
* O problema central era promover uma nova versão (`v2`) de uma API de inferência garantindo que qualquer anomalia técnica não impactasse todos os clientes. O principal risco associado a esta nova versão era o comportamento anômalo de latência (`latency_spike`).

**3. Explique a diferença entre deploy, release e rollout. Em seguida, indique como esses três conceitos aparecem no cenário vivenciado pelo grupo.**
* **Deploy:** É a instalação da nova versão na infraestrutura. No laboratório, foi o ato de subir a `app_v2.py` na porta 8002 em background.
* **Release:** É a disponibilização lógica dessa versão para uso do negócio. Ocorreu quando a v2 foi habilitada como rota válida no `router.py`.
* **Rollout:** É a estratégia de exposição gradual. No lab, representou a configuração da variável `canary_percent: 0.10` na API do roteador, ativando o fluxo de forma controlada.

**4. Qual estratégia foi utilizada pelo grupo (canary, blue-green, shadow, champion/challenger ou outra)? Explique como essa estratégia funciona no contexto do lab.**
* A estratégia adotada foi a **Canary**. Ela consiste em rotear apenas uma pequena parcela percentual (10%) do tráfego de clientes reais para a nova versão candidata (`v2`), enquanto a imensa maioria do tráfego (90%) continua sendo atendida de forma segura pela versão estável atual (`v1`). 

**5. Justifique por que essa estratégia foi a mais adequada para o cenário do grupo. Na resposta, compare sua escolha com pelo menos uma estratégia alternativa que poderia ter sido usada, mas que foi considerada menos apropriada.**
* O Canary foi mais adequado pois permite mitigar danos operacionais de problemas sistêmicos graduais, como degradação de performance e lentidão. Se tivéssemos escolhido o **Blue-Green**, todo o tráfego seria migrado instantaneamente e 100% dos usuários sofreriam com o pico de latência absurdo provocado pela `v2`, degradando criticamente a experiência do cliente final antes do rollback ocorrer.

---

## Seção 2 — Critérios de decisão e evidências da execução

**6. Quais critérios ou sinais o grupo definiu para decidir se a nova versão deveria continuar em produção, ser pausada ou revertida? Cite pelo menos três critérios e explique por que eles eram relevantes.**
* **1. Ocorrência de Erros HTTP (500 ou 599):** Relevante para atestar que o modelo não está sofrendo de timeouts ou crashes durante a inferência.
* **2. Eventos com Schema Inválido:** Relevante para assegurar a integridade do contrato da API (formato do JSON esperado).
* **3. Latência Média Observada:** Vital para garantir que o tempo de processamento esteja dentro do SLA de atendimento de uma API de predição.

**7. Insira um print da tela inicial de execução do cenário, do terminal ou da configuração da estratégia escolhida. Explique o que essa evidência demonstra sobre a preparação do rollout.**
```text
🚀 Iniciando os serviços para cenário CANARY...
⚙️  Roteador: CANARY (10% na versão nova)...
```
* **Explicação:** Esta saída de terminal comprova que o ambiente foi instrumentado corretamente enviando um POST (`{"mode":"canary","canary_percent":0.10}`) para a administração do Router antes da injeção de tráfego, definindo as proteções iniciais do experimento.

**8. Insira um print intermediário ou um trecho de log que mostre a estratégia em operação. Explique o que pode ser observado nessa evidência e por que ela é importante para a análise da mudança.**
```text
=== Resumo do Router ===
Rotas observadas: {'primary': 135, 'secondary': 15}
```
* **Explicação:** Este trecho do log agrega os eventos do roteador e prova matematicamente que a estratégia funcionou. Em 150 requisições, a versão "secondary" (v2/Canary) recebeu exatos 10% do tráfego (15 requisições), limitando a exposição a possíveis erros.

**9. Insira um print final, saída de análise ou trecho de log que sustente a decisão tomada pelo grupo. Explique por que essa evidência indica que a estratégia foi bem-sucedida, malsucedida ou inconclusiva.**
```text
=== Resumo de Tráfego ===
HTTP status: {'200': 135, '599': 15}
Versões recebidas pelo cliente: {'none': 15, 'v1': 135}
```
* **Explicação:** O log indica de forma clara que as 15 requisições encaminhadas para a `v2` geraram erros técnicos graves de processamento/timeout (HTTP 599). A estratégia falhou no sentido do software, mas teve **sucesso absoluto** do ponto de vista de controle de danos (MLOps).

**10. Caso o grupo tenha identificado erro, degradação, divergência ou comportamento inesperado, apresente uma evidência específica desse problema e descreva como o grupo interpretou esse sinal.**
* **Evidência:** Os códigos HTTP 599 relatados no ponto anterior, acoplados a uma latência degradada.
* **Interpretação:** O grupo constatou que a injeção do anômalo (`ISSUE_MODE=latency_spike`) sobrecarregou a aplicação nova, resultando num esgotamento de processamento ou timeouts de rede severos na resposta da infraestrutura da API.

---

## Seção 3 — Interpretação operacional

**11. A partir da execução do laboratório, explique como a observabilidade ajudou o grupo a tomar decisão. Quais sinais foram mais úteis: logs, comportamento da aplicação, diferenças entre versões, métricas ou outro tipo de evidência?**
* A observabilidade atuou como a única bússola da operação. O sinal mais útil extraído de todo o sistema foi a contagem consolidada de **HTTP Status 599** cruzado por rotas, que demonstrou não apenas a presença do erro sistêmico na rede, mas permitiu isolar completamente a causa-raiz nos containers da versão candidata (`v2`).

**12. A decisão final do grupo foi Go, No-Go ou Rollback? Explique a decisão e indique se, no caso de rollback, ele foi predominantemente técnico ou funcional.**
* A decisão foi de um sonoro **No-Go, acompanhado de Rollback Técnico Imediato**. Retornamos o roteador para "Direct Primary" (0% Canary). O rollback foi de cunho técnico porque o problema identificado impedia a comunicação sistêmica via rede HTTP (timeout/erro de servidor), não chegando a ser um desvio nas análises de predição do modelo (que seria um erro funcional).

---

## Seção 4 — Conexão com a realidade profissional do aluno

**13. Relacione o cenário do laboratório com um sistema, processo, pipeline ou rotina que exista na realidade profissional do grupo.**
* Em nosso cenário profissional de Engenharia de Dados, isso se assemelha fortemente a atualização de um modelo de Credit Scoring real-time, onde o *Front-End* do site/aplicativo solicita a aprovação no exato instante em que o cliente clica no botão "Finalizar Pedido" e fica pendente aguardando resposta.

**14. Explique como a estratégia utilizada no lab poderia ser aplicada nesse contexto real.**
* **(a) Ativo da mudança:** Uma nova Imagem Docker da API de inferência de Score de Crédito.
* **(b) Principal risco:** Alta latência no modelo causando Timeout no App, fazendo com que a tela de finalização de compras dos clientes congele.
* **(c) Monitoramento:** Utilização de logs do API Gateway e métricas de Prometheus para verificar os p95 e p99 da latência transacional de cada versão isoladamente.
* **(d) Decisão:** Se a latência média da v2 no Canary estourasse o SLA de 500ms definido pelo comitê de tecnologia, ocorreria o Rollback automático devolvendo a rota para 100% v1.

**15. Caso o contexto real do grupo envolva principalmente pipelines de dados ou ETLs clássicos, explique como a estratégia vivenciada no laboratório precisaria ser adaptada.**
* Em um pipeline de dados Batch puro (como um processamento no Airflow salvando em Data Warehouse via dbt), o conceito "Canary" é traduzido em um **"Canary de Partição"**. Nele, a lógica nova do ETL é liberada em produção alterando e calculando apenas uma amostragem restrita de partições lógicas (Ex: calcular os dados apenas do Estado do Acre, ou de apenas 5% das franquias) em tabelas temporárias (`staging_v2`). Comparam-se os metadados gerados (volumetria, completude e latência da query de geração) via Data Quality. Apenas após a certificação "verde", aplica-se a rotina à base inteira e altera-se a tabela principal que atende os Dashboards BI. Caso haja lentidão anormal ou anomalia estrutural (schema nulo), bloqueia-se o job e repassa-se a governança integral para o código anterior (Rollback no Git + reprocessamento).
