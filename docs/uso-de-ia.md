# Uso de IA neste projeto

Registro exigido pelo princípio VII da constituição.

## O que foi feito com IA

O Claude Code (modelo Claude Sonnet 5.5), guiado pelo Spec Kit v1.5.1, produziu:

- a constituição, a especificação, o plano, o modelo de dados, o contrato e a lista de tarefas
  em `.specify/` e `specs/001-api-scoring-credito/`;
- todo o código de `src/`, os testes de `tests/`, o `scripts/load_test.py`, o `Dockerfile`, o
  `compose.yaml` e o `README.md`.

Decisões de domínio que a IA propôs e o autor ainda precisa aprovar: pesos e tetos do score,
a curva da PD, as faixas e as validações cruzadas do histórico de atrasos.

## O que a IA verificou durante a geração

- Rodou testes, Ruff e mypy estrito (82 testes passando na entrega).
- Consultou a documentação atual de Pydantic, FastAPI, Starlette, uv e Docker via Context7. Isso
  mudou o plano em dois pontos: o modo estrito do Pydantic recusa dinheiro em texto (daí um
  validador próprio) e o `TestClient` do Starlette passou a exigir `httpx2`.
- Subiu o contêiner e executou o roteiro do `quickstart.md` e o teste de carga.

## Etapa 2: persistência e auditoria

Feito pelo Claude Code (Sonnet 5.5) com o Spec Kit, em `specs/002-persistencia-auditoria/`:
especificação, plano, pesquisa, modelo de dados, contrato, quickstart e tarefas; em `src/`, o
serviço (`service.py`), as lojas `storage/audit_store.py` (MongoDB) e `storage/portfolio_store.py`
(Postgres), a reconstrução `rebuild.py` e as novas rotas; os testes de integração e de contrato;
o `compose.yaml` com os dois bancos.

Como foi verificado:

- Testes escritos antes do código e vistos falhar (tarefas de teste vêm antes das de implementação).
- Os testes de armazenamento rodam contra MongoDB e Postgres reais em contêineres, não contra
  mocks (constituição, princípio V). Isso pegou diferenças que um mock esconderia: o BSON guarda
  datas só em milissegundos e dinheiro precisa de `Decimal128`.
- Documentação atual de pymongo, psycopg, psycopg_pool e testcontainers consultada via Context7;
  os caminhos antigos `testcontainers.mongodb` e `testcontainers.postgres` estão obsoletos.
- Quickstart executado contra o Compose: reinício dos serviços, MongoDB parado (503 sem decisão),
  Postgres parado (decisão gravada, aviso no log) e reconstrução da carteira (402 clientes).
- Teste de corrida: 40 clientes com duas decisões aplicadas em paralelo terminam sempre na mais
  recente.

Decisões de design que a IA propôs e o autor ainda precisa aprovar: gravar a proposta antes da
decisão sem transação (uma proposta órfã é tolerada), tratar falha da carteira como aviso, usar o
desempate por `decision_id` e recalcular o hash na reavaliação (divergência vira `500`).

## Revisão do autor

Preencha conforme revisar. Nada abaixo foi marcado pela IA.

- [ ] Li `src/creditlens/scoring/` (modelo, PD, hash, fatores) e concordo com as regras.
- [ ] Li os schemas e o tratamento de erros em `src/creditlens/api/`.
- [ ] Li os testes e entendo o que cada um garante.
- [ ] Conferi o `Dockerfile` e o `compose.yaml`.
- [ ] Li `service.py`, `storage/` e `rebuild.py` e concordo com a ordem de gravação e com o tratamento de falhas.
- [ ] Li os testes de integração e entendo o que cada um garante contra os bancos reais.
- [ ] Alterei ou rejeitei estes pontos propostos pela IA: _(liste)_
