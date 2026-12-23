# base-python

FastAPI modular monolith to start a backend from: auth (JWT, email verification, password reset),
role-based permissions, users admin, a reference `tasks` CRUD module with page-based pagination,
file uploads to S3, background jobs on taskiq, Prometheus metrics, structured logs and strict tooling.

```bash
mise install
docker compose up -d --wait
uv sync && uv run alembic upgrade head
uv run python -m app.cli create-user admin@example.com "Admin" --role admin
uv run fastapi dev src/app/main.py     # http://localhost:8000/docs
```

Rules and architecture: [AGENTS.md](./AGENTS.md). API conventions shared with base-nest:
[docs/api-conventions.md](./docs/api-conventions.md).
