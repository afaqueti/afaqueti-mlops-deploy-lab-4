# Laboratório — Estratégias de deploy e release para dados e modelos

## Objetivo
Este laboratório foi desenhado para a Aula 4 e coloca os alunos em uma situação prática de operação: uma **API de inferência v1** estável já está em produção e uma **v2** precisa ser promovida com segurança.

O foco do exercício **não é apenas subir uma nova versão**, mas decidir:

- qual estratégia de rollout faz mais sentido;
- quais sinais devem ser observados;
- quais critérios definem Go / No-Go;
- quando faz sentido seguir, pausar ou voltar.

---

## O que os alunos praticam neste laboratório
Ao executar o lab, os alunos trabalham diretamente com:

- diferença entre **deploy**, **release** e **rollout**;
- estratégias de **canary**, **blue-green**, **shadow** e **champion/challenger**;
- observabilidade mínima para tomada de decisão;
- critérios de promoção entre ambientes;
- rollback técnico e rollback funcional.

---

## Estrutura do laboratório

```text
mlops_deploy_lab/
├── README.md
├── requirements.txt
├── app_v1.py
├── app_v2.py
├── router.py
├── traffic_generator.py
├── analyze_results.py
├── logs/
└── scenarios/
    ├── scenario_1_canary.md
    ├── scenario_2_blue_green.md
    ├── scenario_3_shadow.md
    ├── scenario_4_champion_challenger.md
    └── scenario_5_rollback_funcional.md
```

### O papel de cada arquivo
- `app_v1.py`: versão estável do serviço de inferência.
- `app_v2.py`: versão candidata. O comportamento dela muda conforme o `ISSUE_MODE`.
- `router.py`: roteador simples que simula as estratégias de deploy.
- `traffic_generator.py`: gera tráfego sintético com perfis variados de clientes.
- `analyze_results.py`: resume os logs gerados durante os testes.
- `scenarios/*.md`: enunciados prontos para dividir a turma em grupos.

---

## Pré-requisitos
- Python 3.10+
- Terminal / Prompt / PowerShell
- Ambiente virtual recomendado

---

## Instalação

### 1. Criar e ativar ambiente virtual

**Linux / macOS**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 2. Instalar dependências
```bash
pip install -r requirements.txt
```

### Automação com scripts
Também é possível automatizar a preparação e a inicialização do laboratório:

```bash
./scripts/install_dependencies.sh
./scripts/start_project.sh
./scripts/stop_project.sh
```

Para subir a `app_v2` com um comportamento específico:

```bash
ISSUE_MODE=latency_spike ./scripts/start_project.sh
```

---

## Como rodar o laboratório
Abra **3 terminais**.

### Terminal 1 — subir a versão estável (v1)
```bash
uvicorn app_v1:app --port 8001 --reload
```

### Terminal 2 — subir a versão candidata (v2)
Você escolhe o comportamento da nova versão com a variável `ISSUE_MODE`.

#### Exemplo Linux / macOS
```bash
ISSUE_MODE=latency_spike uvicorn app_v2:app --port 8002 --reload
```

#### Exemplo Windows (PowerShell)
```powershell
$env:ISSUE_MODE="latency_spike"
uvicorn app_v2:app --port 8002 --reload
```

### Terminal 3 — subir o router
```bash
uvicorn router:app --port 8000 --reload
```

---

## Estratégias simuladas pelo router
O router aceita estes modos:

- `direct`
- `canary`
- `blue_green`
- `shadow`
- `champion`

### Ver configuração atual
```bash
curl http://127.0.0.1:8000/admin/config
```

### Alterar configuração do router
Exemplo de canary com 10% do tráfego para a nova versão:
```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"canary","canary_percent":0.10,"active_env":"blue"}'
```

Exemplo de blue-green ativando o ambiente green:
```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"blue_green","canary_percent":0.10,"active_env":"green"}'
```

Exemplo de shadow:
```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"shadow","canary_percent":0.10,"active_env":"blue"}'
```

Exemplo de champion/challenger:
```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"champion","canary_percent":0.10,"active_env":"blue"}'
```

### Resetar métricas e logs entre cenários
```bash
curl -X POST http://127.0.0.1:8000/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"delete_existing_files": true}'
```

---

## Como gerar tráfego
Depois de subir os serviços e configurar o router, execute:

```bash
python traffic_generator.py --endpoint http://127.0.0.1:8000/predict --requests 150 --sleep-ms 10
```

### O que o gerador faz
Ele envia requisições sintéticas com perfis diferentes de clientes, incluindo:
- perfis estáveis;
- perfis frágeis;
- perfis premium;
- perfis jovens em loja;
- perfis da região Nordeste em loja.

Cada requisição também carrega um campo `ground_truth_default`, usado apenas para análise comparativa em cenários de champion/challenger. O modelo **não deveria usar esse campo diretamente**.

---

## Como analisar resultados
### Resumo rápido no terminal
```bash
python analyze_results.py
```

### Arquivos gerados
- `logs/router_events.csv`: registra para onde cada requisição foi roteada e o que aconteceu.
- `logs/comparison_events.csv`: registra comparações entre primary e secondary em shadow/champion.
- `logs/traffic_results.csv`: registra o que o cliente recebeu.

---

## ISSUE_MODE disponíveis para a v2
A API v2 aceita comportamentos diferentes para simular riscos distintos.

### `none`
Nova versão saudável, sem anomalia proposital.

### `latency_spike`
A nova versão fica muito mais lenta em parte das requisições. Útil para cenários de canary.

### `schema_break`
A resposta muda o schema e deixa de retornar `risk_score`. Útil para cenários de blue-green e compatibilidade.

### `segment_bias`
A nova versão piora em um segmento específico (região Nordeste + canal loja). Útil para shadow.

### `better_but_costly`
A nova versão tende a ter melhor aderência ao ground truth, mas é mais lenta. Útil para champion/challenger.

### `business_drift`
A nova versão parece tecnicamente saudável, mas aprova clientes mais arriscados do que deveria. Útil para rollback funcional.

---

## Fluxo sugerido para a aula

### Etapa 1 — entendimento do cenário
Cada grupo lê um dos arquivos em `scenarios/` e identifica:
- qual é a mudança;
- qual é o risco principal;
- qual estratégia de rollout faz mais sentido.

### Etapa 2 — planejamento
O grupo registra:
- estratégia escolhida;
- critérios de promoção;
- sinais que pretende observar;
- gatilho de rollback.

### Etapa 3 — execução
O grupo configura o router, gera tráfego e observa os logs.

### Etapa 4 — decisão
O grupo decide entre:
- **Go**
- **No-Go**
- **Rollback técnico**
- **Rollback funcional**

### Etapa 5 — apresentação rápida
Cada grupo apresenta:
- o que fez;
- o que observou;
- por que continuou ou voltou.

---

## Modelo de entrega para os alunos
Cada grupo deve responder:

1. **Qual estratégia escolhemos e por quê?**
2. **Quais métricas ou sinais observamos?**
3. **O que aconteceu durante o rollout?**
4. **A mudança deveria seguir para produção completa?**
5. **Se voltamos, esse rollback foi técnico ou funcional?**

---

## Sugestão de critérios de avaliação
- **Coerência da estratégia escolhida**
- **Capacidade de observar sinais relevantes**
- **Qualidade da decisão Go / No-Go**
- **Clareza da justificativa operacional**

---

## Exemplo rápido de execução do cenário 1 (canary)

### 1. Subir v1
```bash
uvicorn app_v1:app --port 8001 --reload
```

### 2. Subir v2 com latência anômala
```bash
ISSUE_MODE=latency_spike uvicorn app_v2:app --port 8002 --reload
```

### 3. Subir router
```bash
uvicorn router:app --port 8000 --reload
```

### 4. Resetar logs
```bash
curl -X POST http://127.0.0.1:8000/admin/reset \
  -H "Content-Type: application/json" \
  -d '{"delete_existing_files": true}'
```

### 5. Configurar canary 10%
```bash
curl -X POST http://127.0.0.1:8000/admin/config \
  -H "Content-Type: application/json" \
  -d '{"mode":"canary","canary_percent":0.10,"active_env":"blue"}'
```

### 6. Gerar tráfego
```bash
python traffic_generator.py --requests 120 --sleep-ms 10
```

### 7. Analisar
```bash
python analyze_results.py
```

### 8. Pergunta final do grupo
- A latência observada é aceitável para ampliar o rollout?
- Vale subir para 50%?
- O grupo recomendaria Go ou No-Go?

---

## Observação importante para o professor
O laboratório foi construído para **ser simples o suficiente para caber em aula**, mas rico o bastante para gerar discussão. O objetivo principal não é testar conhecimento de framework web, e sim forçar os alunos a tomar decisões de rollout com base em sinais operacionais.

Se quiser tornar o lab mais desafiador em outra turma, você pode:
- pedir que os alunos editem o router;
- incluir thresholds formais de promoção;
- exigir captura de telas dos logs;
- pedir relatório final em formato Go / No-Go.
