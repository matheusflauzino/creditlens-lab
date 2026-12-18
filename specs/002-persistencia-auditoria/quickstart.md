# Quickstart: validar persistência e auditoria

Guia do que deve funcionar depois de `/speckit-implement`. Requer Docker com Compose e `uv`.

## Subir

```sh
cp .env.example .env          # preencha as senhas locais; o .env não é versionado
docker compose up --build -d  # api, mongo e postgres; espere os três ficarem "healthy"
uv run pytest                 # sobe MongoDB e Postgres próprios em contêiner; precisa do Docker
uv run ruff check . && uv run mypy
```

## Cenários

Contrato em [contracts/openapi.yaml](./contracts/openapi.yaml); campos em
[data-model.md](./data-model.md). Use o exemplo do Swagger (`http://localhost:8000/docs`) ou
`curl` com o corpo da etapa 1 mais `"customer_id": "cli-0001"`.

| Passo | Esperado |
|---|---|
| `POST /v1/evaluations` com o exemplo (score 632, faixa C) | `201`, `Location` apontando para a decisão, e `proposal_id` e `decision_id` na resposta |
| `GET /v1/decisions/{decision_id}` | `200`, o mesmo conteúdo da resposta anterior mais os dados da proposta |
| `POST /v1/proposals/{proposal_id}/evaluations` com `{"requester": "outra.pessoa"}` | `201`, novo `decision_id`, mesmo score, faixa, PD e hash |
| `GET /v1/proposals/{proposal_id}/decisions` | `200`, as duas decisões, da mais antiga para a mais recente |
| `GET /v1/customers/cli-0001/portfolio` | `200`, `decision_id` da reavaliação (a mais recente) |
| `GET /v1/customers/ninguem/portfolio` | `404` |
| `GET /v1/decisions/nao-e-uuid` | `422` |
| `PUT` ou `DELETE` em qualquer rota de decisão | `405` |

## Persistência e reconstrução

```sh
docker compose restart                      # reinicia os três serviços
curl -s localhost:8000/v1/decisions/<id>    # a decisão continua igual

docker compose exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "TRUNCATE portfolio"'
docker compose exec api python -m creditlens.rebuild
curl -s localhost:8000/v1/customers/cli-0001/portfolio   # a posição voltou, idêntica
```

## Falha de armazenamento

```sh
docker compose stop mongo
# POST /v1/evaluations -> 503, sem decisão na resposta
docker compose start mongo
```

## Carga

```sh
uv run python scripts/load_test.py   # avaliação p95 < 1 s com 20 simultâneas, já gravando
```
