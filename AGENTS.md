# base-python — FastAPI modular monolith

A neutral production backend: REST API + taskiq worker from one codebase. Python 3.13, **uv**
(never pip/poetry), tools pinned in `mise.toml`. Run everything with `uv run …` or `mise run …`.

## Layout

```
src/app/
  main.py            create_app(): middleware, error handlers, routers, DI
  broker.py          taskiq broker (Redis streams) and WorkerContainer, what a tasks.py imports
  worker.py          entry points of the worker and the scheduler, with the per-process container
  cli.py             create-user, set-role, set-password
  core/              cross-cutting infrastructure, no business logic
    config.py        Settings (pydantic-settings) + production guards; the only env reader
    database.py      Base, UUIDPrimaryKeyMixin, TimestampMixin, engine/session factories
    ioc.py           Dishka container; worker_container.py for the worker and the CLI
    exceptions.py    AppError hierarchy (code + optional field), handlers, ERROR_RESPONSES
    security.py      argon2 hashing, JWT TokenEncoder (access/refresh/one-shot)
    mail.py          EmailSender: console / smtp / outbox
    storage.py       ObjectStorage: immutable, SHA-256-addressed objects on S3
    rate_limit.py    Redis fixed-window limiter, `rate_limit(scope)` dependency
    request_id.py    X-Request-ID, bound to structlog
    metrics.py       Prometheus, labelled by route template; observability.py optional Sentry
  shared/            Schema (camelCase), Page[T], ErrorCode, PageParams, BaseRepository, permissions + rbac/
  modules/           auth · users · tasks (reference CRUD) · files · health
    <module>/        models · schemas · repository · service · provider · router · tasks · templates
migrations/          Alembic (async), date-prefixed files
tests/               pytest against real Postgres, Redis and S3 (compose.yaml)
openapi.json         the committed contract; CI fails on breaking changes
```

## Architecture

```
router ──► service ──► repository ──► DB        (inside one module)
             └──► another module's SERVICE      (never its repository or models)
```

| Layer           | May depend on                                            | Must not                                                   |
| --------------- | -------------------------------------------------------- | ---------------------------------------------------------- |
| `router.py`     | its service, `CurrentUser`/`CurrentVerifiedUser`, schemas | touch repositories or the session, hold logic, `HTTPException` |
| `service.py`    | its repository, `AsyncSession` (commit), other services  | query another module's repository, models or tables        |
| `repository.py` | its model, `BaseRepository`                              | commit, know HTTP                                          |
| `models.py`     | `core.database`                                          | `relationship()` across modules (id + FK only)             |

`lint-imports` enforces these layers; `tests/core/test_architecture.py` fails when a module is
missing from the layer contract. `deptry` fails on undeclared or unused dependencies.

## Rules

- **Transactions:** repositories `flush()`; a service commits once per use case. Side effects
  (`.kiq()`, email) go after the commit: a rollback cannot un-send (ast-grep
  `no-side-effect-before-commit`).
- **Module boundaries:** `MODULE_DEPS` in `tests/core/test_architecture.py` lists which modules each
  module may import; a new edge is a reviewed change, and edges point one way (no cycles). Only the
  module whose `models.py` defines a table writes it: building a row (`Task(...)`),
  `insert/update/delete(Task)` or raw `INSERT`/`UPDATE`/`DELETE` SQL elsewhere fails the test.
  Reads are free, so a screen or report joins in one query; changing another module's rows goes
  through its service, where the table's rules live.
- **Record access:** `tests/core/test_record_access.py` calls every route with a `{param}` as another
  user and expects 403/404. A new kind of id needs a fixture there, or the test fails.
- **Errors:** raise `NotFoundError`, `ConflictError`, `ForbiddenError`… or an `AppError` subclass
  with an `ErrorCode` member (clients translate by code). Pass `field="camelCaseField"` when the
  error belongs to one input. Someone else's row answers 404 like a missing one.
- **Schemas** inherit `shared.schemas.Schema`; name them `<Entity>Read/Create/Update/Filter`; put
  constraints on fields. PATCH: a nullable column is `X | None` (null clears it), a NOT NULL one is
  `NotNull[X]` (may be omitted, `null` is a 422, OpenAPI shows no null). Client dates are
  `IsoDatetime` (a bare number is refused). Text holding U+0000 is refused by the base `Schema`.
- **Routers:** `APIRouter(prefix, tags, route_class=DishkaRoute)`, `FromDishka[Service]`, return
  type annotated, camelCase path params (`Path(alias="taskId")`). operationId = handler name, unique
  and `verb_noun` (tested).
- **Pagination:** `PageParams` (`page`, `pageSize` ≤ 100) → `Page[XRead]`, ordered by a total order
  ending with a unique column and backed by an index. `CursorParams` only for append-only feeds.
- **Access control:** check permissions, never roles. Add a `Permission`, grant it in
  `shared/rbac/policy.csv` (member < manager < admin), guard with
  `Depends(require_permission(Permission.X))`. Owned data is still filtered by owner in the service.
- **Background work:** taskiq tasks in `<module>/tasks.py`: `@broker.task async def …(…, container:
  AsyncContainer = WorkerContainer)`, listed in the `worker` command of `mise.toml`. A periodic job
  adds `schedule=[{"cron": …}]` and is listed in `scheduler` too. Retry with `stamina` inside the
  task. Tasks are idempotent and run inline in tests.
- **Email:** render a template, then `await send_email.kiq(...)`; tests read `OutboxEmailSender.messages`.
- **Files:** upload through `files` (size cap `MAX_UPLOAD_BYTES`, type allow-list), download through a
  short-lived signed URL; the API never streams file bytes.
- **Configuration:** a field on `Settings`, the development value in `.env.development` (and
  `.env.test`). Never read `os.environ`.
- **Migrations** must be safe on a live table: nullable or server-default columns, indexes
  `CONCURRENTLY` in their own migration, batched backfills. `env.py` sets `lock_timeout`.
- **Observability:** `structlog` only, request id bound by middleware, `/metrics` for Prometheus,
  optional Sentry (`SENTRY_DSN`). `/health/live` (liveness) and `/health` (readiness, 503 until Postgres and Redis answer).
- **One library per problem:** banned alternatives are listed under `banned-api` in
  `pyproject.toml`.
- **Placement:** a file sits where `structure.config.json` allows it: a module is flat
  (`router, schemas, service, repository, models, provider, tasks, templates`), a router needs its
  `schemas.py`, `tests/modules/<m>/` mirrors a module that exists, no `utils`/`helpers`.
- **Public routes:** `tests/core/test_openapi.py` lists every operation reachable without a token;
  a new public route fails it until the list is updated on purpose.
- **One way per job:** before adding a function, constant or file, look for the one that exists;
  the Stop hook (`tools/agent/review-new-surface.mjs`) lists new surface once per session and the
  PostToolUse hook lints each edited file. Duplicated blocks fail `lint:layout` (pylint).

## Adding a module

1. `modules/<name>/` with models, schemas, repository, service, provider, router.
2. Register provider and router in `modules/__init__.py`; add the module to the import-linter layers
   and its allowed dependencies to `MODULE_DEPS`.
3. `uv run alembic revision --autogenerate -m "<change>"`, review, `uv run alembic upgrade head`.
4. Tests in `tests/modules/<name>/` for the business rules.
5. `mise run openapi` and commit `openapi.json`.

## Commands

```bash
mise install && lefthook install   # pinned tools; hooks: secrets, ruff, typos before commit, check before push
docker compose up -d --wait   # Postgres, Redis, S3 (RustFS), Mailpit
uv sync && uv run alembic upgrade head
uv run fastapi dev src/app/main.py         # http://localhost:8000/docs
mise run worker                             # background jobs; `mise run scheduler` queues the periodic ones
mise run check                              # everything CI runs
mise run check:fast                         # the pre-push gate: static checks, no database or network
```

`mise run check` = ruff (format + strict rules) · mypy --strict · basedpyright (every rule) ·
vulture (dead code) · ast-grep project rules (`tools/ast-grep`) · import-linter layers · deptry ·
file layout · env documented (`env-check`) · duplicated code · gitleaks · typos · hadolint ·
shellcheck · actionlint · zizmor (workflow security) · alembic check + squawk (safe migrations) ·
openapi.json current + oasdiff breaking vs `main` · pytest with 85% branch coverage, property
tests (hypothesis), files ≤ 300 lines and functions ≤ 60 (`tests/core/test_architecture.py`).

CI also runs `mise run test:diff` (changed lines ≥ 90% covered, on PRs), `mise run fuzz`
(schemathesis over every operation of the live OpenAPI: no 5xx, responses match the contract;
a check is turned off per operation with its reason in `schemathesis.toml`, never globally) and
`mise run audit` (known CVEs). `mise run mutate` (mutmut) runs weekly (`mutation.yml`).
`mise run load` (k6, `scripts/load.js`, the same script for base-nest and base-python) hits a running
build at `BASE_URL`: 20 users for 30 s must stay under p95 200 ms with < 1% errors.
Commit headers follow Conventional Commits; `scripts/commit_msg.py` (commit-msg hook) takes a scope only from
the repo areas or a package under `src/app` and `src/app/modules`, header 100 characters at most.

Errors are RFC 9457 problem details; the HTTP contract clients rely on is `docs/api-conventions.md`.

Done = `mise run check` green.
