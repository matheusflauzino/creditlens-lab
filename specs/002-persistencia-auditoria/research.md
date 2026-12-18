# Research

## Drivers síncronos
- **Decision**: `pymongo.MongoClient` e `psycopg_pool.ConnectionPool` dentro de endpoints
  síncronos do FastAPI (executados em threadpool).
- **Rationale**: a etapa 1 já usa `def`; os dois clientes são seguros entre threads; evita
  introduzir `async` sem ganho para este volume.
- **Alternatives**: `AsyncMongoClient` e `AsyncConnectionPool` (exigem endpoints `async` e
  fixtures assíncronas); SQLAlchemy (camada extra para uma tabela).

## Gravar sem transação
- **Decision**: inserir a proposta e, em seguida, a decisão, sem transação. Se a decisão falhar,
  a avaliação responde `503`; a proposta fica sem decisões (órfã).
- **Rationale**: transações no MongoDB exigem conjunto de réplicas, o que complica o Compose e os
  testes. A órfã é inofensiva: não aparece em consulta de decisão, tem histórico vazio, e nenhuma
  decisão é devolvida sem registro (SC-003).
- **Alternatives**: transação com réplica de nó único (atomicidade, mais infraestrutura);
  gravar a proposta embutida na decisão (duplica dados e quebra a reavaliação por proposta).

## Tipos no MongoDB
- **Decision**: dinheiro e PD como `Decimal128`; UUID com `uuidRepresentation="standard"`; cliente
  com `tz_aware=True`; `evaluated_at` truncado para milissegundos antes de ser usado.
- **Rationale** (confirmado na documentação do PyMongo): o BSON guarda data em milissegundos, então
  microssegundos se perderiam e o registro divergiria da resposta; UUID sem representação
  explícita dá erro; sem `tz_aware`, as datas voltam sem fuso.
- **Alternatives**: dinheiro como texto (perde consulta numérica); UUID como texto.

## Imutabilidade
- **Decision**: o repositório expõe apenas inserir e consultar, e a API não tem rotas `PUT`,
  `PATCH` nem `DELETE`. Testes conferem as duas coisas.
- **Rationale**: atende o FR-005 sem infraestrutura extra.
- **Alternatives**: usuário do MongoDB com permissão só de inserir e consultar (reforço
  possível numa etapa futura); validador `$jsonSchema` nas coleções.

## Carteira como projeção
- **Decision**: uma linha por cliente, com `INSERT ... ON CONFLICT (customer_id) DO UPDATE ...
  WHERE (portfolio.decided_at, portfolio.decision_id) < (EXCLUDED.decided_at,
  EXCLUDED.decision_id)`. A reconstrução lê a decisão mais recente de cada cliente no MongoDB e
  aplica o mesmo upsert.
- **Rationale**: o predicado resolve avaliações simultâneas (FR-014) e torna a reconstrução
  idempotente. Colunas tipadas e planas deixam o Spark ler a tabela inteira por JDBC (FR-017).
- **Alternatives**: `TRUNCATE` e recarga (janela sem dados para o batch); documento no MongoDB
  (não atende o pedido de tabelas relacionais).

## Falha na carteira
- **Decision**: se o upsert falhar depois de a decisão estar gravada, registrar um `warning` e
  devolver a decisão. A carteira se corrige na próxima avaliação do cliente ou pela reconstrução.
- **Rationale**: o registro é a fonte da verdade (assumption da spec).

## Integridade na reavaliação
- **Decision**: ao reavaliar, recalcular o hash dos dados guardados e compará-lo com o hash
  gravado; se divergir, responder erro `500` e não criar decisão.
- **Rationale**: pega adulteração ou erro de conversão antes de produzir uma decisão nova.

## Criação de índices e tabela
- **Decision**: ao iniciar a API, `create_index` (idempotente) no MongoDB e
  `CREATE TABLE IF NOT EXISTS` no Postgres.
- **Rationale**: uma tabela e três índices não justificam migrador.
- **Alternatives**: Alembic. Reavaliar quando o esquema precisar evoluir (etapa 3).

## Testes com bancos reais
- **Decision**: `testcontainers` (`PostgresContainer(driver=None)` para psycopg 3, e
  `MongoDbContainer`) com fixtures de sessão; pasta `tests/integration` e testes de contrato
  usam esses bancos. `tests/unit` continua sem Docker.
- **Rationale**: o princípio V pede bancos reais em contêiner, e `uv run pytest` continua sendo
  o único comando.
- **Alternatives**: depender de `docker compose up` antes dos testes; mocks (proibidos pela
  constituição para persistência). O CI da etapa 4 precisará de acesso ao Docker.

## Compose, credenciais e imagens
- **Decision**: `mongo:8.0` e `postgres:18`, com volumes nomeados, healthchecks e `depends_on`
  condicional. Usuários e senhas vêm de `.env` (ignorado pelo git); `.env.example` traz
  marcadores. Portas dos bancos publicadas só em `127.0.0.1`.
- **Rationale**: a constituição proíbe credenciais versionadas. Postgres 19 acabou de sair, então
  fico na 18.
- **A confirmar na implementação**: o caminho do volume do Postgres 18 (`/var/lib/postgresql`),
  verificado com um teste de reinício.

## Configuração
- **Decision**: `Settings` como dataclass lida de `MONGO_URL`, `MONGO_DB` e `POSTGRES_DSN`.
- **Rationale**: três variáveis não justificam `pydantic-settings`.

## Códigos HTTP
- **Decision**: avaliação e reavaliação `201` com `Location`; consultas `200`; inexistente `404`;
  identificador malformado `422`; armazenamento indisponível `503`; todos os erros no formato
  `Errors` já existente.

## Verificação na documentação (via Context7, 2026-12-18)
- PyMongo: datas truncam microssegundos; `tz_aware=True` devolve datas com fuso;
  `uuidRepresentation` é obrigatório para UUID; `Decimal128.to_decimal()` converte de volta;
  `ServerSelectionTimeoutError` é a falha típica de banco fora do ar (subclasse de `PyMongoError`).
- psycopg_pool: `ConnectionPool(..., open=False)` com `open()` e `close()` no ciclo de vida; o
  padrão `open=True` é desencorajado; `pool.connection()` faz commit ou rollback ao sair.
- testcontainers: `PostgresContainer(driver=None)` gera URL sem driver, adequada ao psycopg 3.

## Arquivos de ambiente
- **Decision**: o `.gitignore` e o `.dockerignore` da etapa 1 ignoram `.env.*`; acrescentar a
  exceção `!.env.example` para que o modelo seja versionado.
