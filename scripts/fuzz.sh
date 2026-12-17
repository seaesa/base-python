#!/usr/bin/env bash
# Fuzz every operation from the live OpenAPI document: no 5xx, responses match the contract.
# Needs the compose.yaml stack and a migrated database.
set -euo pipefail

port="${FUZZ_PORT:-8765}"
base="http://127.0.0.1:${port}"
uv run fastapi run src/app/main.py --port "$port" >/tmp/fuzz-api.log 2>&1 &
api=$!
trap 'kill "$api"' EXIT

for _ in $(seq 60); do
  if curl -fs "$base/api/v1/health/live" >/dev/null; then break; fi
  sleep 0.5
done

email="fuzz-$(date +%s)@example.com"
password="fuzz-password-$RANDOM-$RANDOM"
# An admin with a verified email, so the fuzzer reaches every protected route.
printf '%s\n' "$password" | uv run python -m app.cli create-user "$email" "Fuzz Admin" --role admin --password-stdin
token=$(curl -fs -X POST "$base/api/v1/auth/login" -H 'content-type: application/json' \
  -d "{\"email\":\"$email\",\"password\":\"$password\"}" |
  uv run python -c 'import json,sys; print(json.load(sys.stdin)["accessToken"])')

uv run schemathesis run "$base/openapi.json" \
  --header "Authorization: Bearer $token" \
  --suppress-health-check all
