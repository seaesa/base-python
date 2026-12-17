# API conventions

This service stands alone. It knows nothing about the apps that call it: web, mobile, another
service or a script are all just HTTP clients. What it publishes is the contract below and
`openapi.json`; each client generates its own SDK from that file with the generator it likes
(openapi-typescript, orval, openapi-generator…). Nothing here may point into a client's repo.

## Contract

- `openapi.json` (OpenAPI 3.1) is committed and served at `GET /openapi.json`. `mise run openapi`
  rewrites it; CI fails when it is stale, and `oasdiff breaking` fails on a breaking change
  against `main`.
- A breaking change (removing a field, route or enum value, making an input field required,
  changing a type) goes to a new version prefix, `/api/v2`. Within a version only add. A change
  oasdiff reports that only corrects the document to what the API already did is listed in
  `openapi.breaking-ignore` with the reason, reviewed like code.
- Error responses are documented as `application/problem+json`; `mise run fuzz` (schemathesis)
  checks every operation's responses against the document.
- Every operation has a stable, unique `operationId` (the handler name, e.g. `list_tasks`), so generated SDK names do not move.

## Requests

- JSON only, `camelCase` keys, UTF-8. Timestamps are RFC 3339 in UTC (`2026-12-17T09:30:00Z`).
  Ids are UUIDs.
- `PATCH` is a partial update: an absent field is left alone; `null` clears a field only where the
  schema allows it, otherwise it is refused (`null_not_allowed`).
- Auth: `Authorization: Bearer <access token>` (short-lived JWT) and a refresh token that rotates
  on every use. Permissions are checked on the server for every call; a client hiding a button is
  never the check.
- Correlation: send `X-Request-ID` to follow a call through the logs; the response echoes it
  (a new one is made when absent).

## Responses

- Lists are paged: `?page=&pageSize=` gives `{items,total,page,pageSize}`. Filters are query
  params named after the field (`?status=done&q=…`).
- `201` with the created resource, `204` for a delete, `200` otherwise.
- Errors are RFC 9457 problem details, `Content-Type: application/problem+json`:

  ```json
  {
    "type": "about:blank",
    "title": "Conflict",
    "status": 409,
    "detail": "Email already registered",
    "instance": "/api/v1/auth/register",
    "code": "email_taken",
    "errors": [{ "field": "email", "code": "email_taken", "message": "…" }],
    "requestId": "…"
  }
  ```

  Clients branch on `code` (a stable enum in the schema), never on `detail`, and show `errors`
  next to their fields. A 5xx never carries internal details.
- `429` carries `Retry-After`.

## Operations

- `GET /api/v1/health/live`: the process answers (no dependency checked) — liveness probe.
- `GET /api/v1/health`: Postgres and Redis answer, else `503` — readiness probe.
- `GET /metrics`: Prometheus. Logs are JSON lines on stdout with `requestId`.
- Configuration comes only from environment variables (twelve-factor); links the service puts in
  emails are per-deploy URL templates (`VERIFY_EMAIL_URL`, `RESET_PASSWORD_URL`, `TASK_URL`).
