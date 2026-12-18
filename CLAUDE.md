# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

CreditLens Lab: a small, fictional credit-scoring platform built for study and portfolio posts. All data is synthetic and the scoring rules are arbitrary; results must never be presented as real credit decisions. Stages 1 (scoring API, `specs/001-api-scoring-credito`), 2 (MongoDB audit + Postgres portfolio, `specs/002-persistencia-auditoria`) and 3 (PySpark batch + expected-default report + SQL tuning, `specs/003-batch-inadimplencia-esperada`) exist. Planned later stages: CI + Terraform + OpenTelemetry, and an architecture README. Language convention: code and API field names in English; user-facing messages, docs and specs in Portuguese.

## Commands

```sh
uv sync                                   # install (Python 3.12, deps locked in uv.lock)
cp .env.example .env                      # once; .env is gitignored (compose and local runs need it)
uv run pytest                             # all tests; needs Docker (real MongoDB/Postgres via testcontainers, ~2 min)
uv run pytest tests/unit/test_model.py::test_band_boundaries   # one test
uv run ruff check . && uv run ruff format --check .
uv run mypy                               # strict; covers src, tests, scripts
docker compose up --build -d              # API :8000 (Swagger at /docs) + MongoDB + Postgres; stop with `docker compose down`
docker compose exec api python -m creditlens.rebuild   # rebuild the Postgres portfolio from the Mongo history
uv run python -m creditlens.synthetic.portfolio --customers 100000 --seed 42 --reset   # load synthetic portfolio (needs POSTGRES_DSN)
uv run python -m creditlens.batch --reference-date 2026-12-18   # PySpark batch; needs a JDK; reference date cannot be in the future
uv run python scripts/explain_portfolio.py [--create-index|--drop-index]   # EXPLAIN before/after for the analytics query
uv run python scripts/load_test.py        # needs the compose stack running; passes if p95 < 1 s on POST and both GETs
```

Run ruff, mypy and pytest together before calling work done; the constitution requires all three to pass.

## Architecture

- `src/creditlens/scoring/` is a pure, stdlib-only package (no FastAPI/Pydantic imports). It is the **single** score implementation: the API uses it now and the future PySpark batch must reuse it (constitution principle III). Entry point is `evaluate()`; `model.py` computes penalties and caps, `pd.py` converts score to PD, `factors.py` picks the top-3 reducing factors, `hashing.py` builds the input hash.
- `src/creditlens/api/` is the FastAPI layer: `schemas.py` (Pydantic v2 models), `errors.py` (422 handler producing `{"errors": [{"field", "reason"}]}` in Portuguese), `examples.py` (named Swagger examples), `app.py` (`POST /v1/evaluations`, `GET /health`).
- `src/creditlens/service.py` is the application service (`EvaluationService`: `evaluate_new`, `reevaluate`, `get_decision`, `get_history`, `get_position`) and owns `NotFoundError`/`IntegrityError`. `src/creditlens/storage/` has `AuditStore` (MongoDB, pymongo) and `PortfolioStore` (Postgres, psycopg_pool); `config.py` reads `MONGO_URL/MONGO_DB/POSTGRES_DSN`; `records.py` holds the dataclasses shared by both stores; `rebuild.py` is the `python -m` entry point. `create_app(settings)` opens both stores in the lifespan, so tests use `with TestClient(create_app(settings))`.
- `src/creditlens/synthetic/` generates seeded synthetic proposals (property tests, load test) and `portfolio.py`, which bulk-loads a synthetic `portfolio` table for the batch (optional invalid rows and old model version).
- `src/creditlens/batch/` is the PySpark job (`python -m creditlens.batch`): `job.py` (JDBC read, `mapInArrow` calling `scoring.evaluate()`, publish), `report.py` (pure report math and rendering), `publish.py` (staging, swap, lock, recovery, runs registry), `identity.py`, `validate.py`, `config.py`, `cli.py`. SQL for the analytics/tuning lives in `sql/analytics/`.

Things that need several files to understand:

- **Money is `Decimal`, and JSON money must be a string** (`"3000.00"`). Pydantic strict mode rejects strings for `Decimal`, so `schemas.py` uses a `BeforeValidator` that requires `str` matching `[0-9]{1,12}(\.[0-9]{1,2})?`. Integers and booleans use `strict=True`. Never introduce `float` for money or PD.
- **Field order in `Proposal` matters.** Cross-field checks are `field_validator`s reading `info.data`, which only holds already-validated earlier fields; this is how all errors are reported together (a `model_validator` would be skipped once any field fails). Keep declaration order equal to `data-model.md`.
- **Model changes ripple.** Scorecard weights, ceilings, band limits and the PD curve live in `scoring/model.py` / `pd.py` and are documented in `specs/001-api-scoring-credito/data-model.md` and `research.md`. Changing them means bumping `MODEL_VERSION` in `scoring/types.py` and updating the pinned values in `tests/unit/test_model.py`, `tests/contract/test_evaluations.py`, `tests/contract/test_examples.py` and the quickstart (the reference example scores 632, band C, PD 0.0895).
- The input hash covers only the proposal data (money normalized to 2 decimals), never the requester or timestamp, so identical data always gives an identical hash.
- **Audit records are append-only.** `AuditStore` exposes only inserts and reads (`tests/contract/test_immutability.py` pins the public method list and that OpenAPI declares only GET/POST); do not add update/delete code or routes. A decision is never returned unless it was stored: Mongo failure -> `StorageUnavailable` -> 503. A Postgres failure after the decision is stored only logs a warning.
- **Portfolio rule:** one row per `customer_id`; the upsert only replaces the row when `(decided_at, decision_id)` is greater, and `rebuild` applies the same rule, so replays and races converge. BSON keeps milliseconds only, so timestamps are truncated to ms (`utc_now_ms`) and money/PD go to Mongo as `Decimal128`.
- `Proposal.customer_id` (required, `[A-Za-z0-9_-]{1,64}`) is declared right after `requester` and is excluded from the input hash, like `requester`.
- `tests/conftest.py` starts MongoDB/Postgres containers once per session and gives each test a fresh Mongo database and an empty `portfolio` table. Import testcontainers from `testcontainers.community.*` (the old paths are deprecated).
- `tests/contract/test_traceability.py` validates responses against `specs/002-persistencia-auditoria/contracts/openapi.yaml` (v2.0.0); moving that file breaks the test.

Batch rules (stage 3):

- **The batch only reads Postgres** and never reimplements the score: rows go through `creditlens.scoring.evaluate()` inside `mapInArrow` (exact `Decimal` via Arrow decimal128). `mapInArrow` needs pandas, pinned `<3` for PySpark 4.3. The `batch` dependency group is part of `dev`; `uv sync --no-dev` drops it, so the API image stays small.
- **Publish = staging dir + swap**: write everything under `.staging/`, `manifest.json` last, then move the old key dir to `.trash/` and `os.replace` the new one. A key dir without `manifest.json` is not valid. `recover_key` cleans leftovers at the start of the next run, under a per-key `flock` (busy -> exit 2).
- `execution_id` is deterministic: `<date>_<model_version>_<12 hex of the snapshot fingerprint>`; the fingerprint hashes sorted `customer_id:decision_id` lines. Results and report carry no timestamps (only `manifest.json` and `runs/` do), so reruns on the same snapshot are byte-identical in `results/` and `report.json`.
- `BATCH_FAIL_AT=publish` is a test-only failure hook (used by tests and quickstart); never set it in real runs.
- mypy: `pyarrow` has no types, so there is one `ignore_missing_imports` override in `pyproject.toml`, justified by a comment there.

## Spec Kit workflow

The project is driven by GitHub Spec Kit (`specify-cli` v1.5.1) with the Claude integration: skills `/speckit-constitution`, `-specify`, `-plan`, `-tasks`, `-implement`, plus optional `-clarify`, `-analyze`, `-checklist`, `-converge`. Features live in `specs/NNN-name/` (spec, plan, research, data-model, contracts, quickstart, tasks); `.specify/feature.json` points at the active one. `data-model.md` is the canonical source for field constraints.

`.specify/memory/constitution.md` (v1.0.0) is binding. The rules most likely to matter when coding: synthetic data only and nothing from any employer or client; mypy strict with every suppression justified in a comment beside it; decisions must be reproducible and traceable (model version + input hash); the batch must be idempotent and reprocessable; tests ship with each behavior change, and persistence is tested against real MongoDB/Postgres containers rather than mocks; code generated by AI must be read and tested by the author, and `docs/uso-de-ia.md` records that (its review checklist is for the author to fill in, not Claude).

## Gotchas

- `TestClient` needs `httpx2` (Starlette deprecated plain `httpx`); it is already a dev dependency.
- A comment that begins with `# type: ignore` is parsed by mypy as a directive. Put explanations in a separate comment line that does not start with those words.
- `.claude/settings.json` disables Claude co-author/PR attribution and the session link in commits; do not add those trailers.
