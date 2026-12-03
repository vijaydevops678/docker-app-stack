#!/usr/bin/env bash
#
# smoke-test.sh - End-to-end test of the running stack, through Nginx, against the real database.
#
# Usage:   ./scripts/smoke-test.sh [base_url]      (default: http://localhost:8080)
# Example: make up && ./scripts/smoke-test.sh

set -euo pipefail

BASE=${1:-http://localhost:${HTTP_PORT:-8080}}
PASSED=0
BODY=""
STATUS=""

pass() { echo "  PASS  $1"; PASSED=$((PASSED + 1)); }
fail() { echo "  FAIL  $1"; echo "        response: $STATUS $BODY"; exit 1; }

# request <method> <path> [json_body] : sets STATUS and BODY
request() {
  local method=$1 path=$2 data=${3:-} out
  local args=(-s -X "$method" -w $'\n%{http_code}' --max-time 10)
  if [[ -n "$data" ]]; then
    args+=(-H 'Content-Type: application/json' --data "$data")
  fi
  out=$(curl "${args[@]}" "$BASE$path") || { STATUS="000"; BODY="(no response)"; return 0; }
  STATUS=${out##*$'\n'}
  BODY=${out%$'\n'*}
}

# json <python expression on d> : reads BODY as JSON
json() { python3 -c "import json, sys; d = json.load(sys.stdin); print($1)" <<< "$BODY"; }

expect() { # expect <description> <expected status>
  if [[ "$STATUS" == "$2" ]]; then pass "$1"; else fail "$1 (expected HTTP $2)"; fi
}

echo "Smoke testing $BASE"

for _ in $(seq 1 30); do
  request GET /ready
  [[ "$STATUS" == 200 ]] && break
  sleep 1
done
expect "stack is ready (/ready reports the database up)" 200
[[ "$(json 'd["database"]')" == up ]] || fail "database should be up"

request GET /
expect "GET / returns service info" 200
[[ "$(json 'd["service"]')" == tasks-api ]] || fail "service name"

request GET /health
expect "GET /health" 200

request GET /api/tasks
expect "GET /api/tasks lists tasks" 200
(( $(json 'len(d)') >= 3 )) || fail "seed data from db/init.sql should be present"
pass "seed data from db/init.sql is present"

request POST /api/tasks '{"title": "smoke test task"}'
expect "POST /api/tasks creates a task" 201
id=$(json 'd["id"]')
[[ "$(json 'd["title"]')" == "smoke test task" ]] || fail "title round trip"

request PATCH "/api/tasks/$id" '{"done": true}'
expect "PATCH marks the task done" 200
[[ "$(json 'd["done"]')" == True ]] || fail "done should be true"

request POST /api/tasks '{"title": ""}'
expect "POST with an empty title is rejected" 400

request DELETE "/api/tasks/$id"
expect "DELETE removes the task" 204

request DELETE "/api/tasks/$id"
expect "DELETE again returns 404" 404

request GET /no-such-page
expect "unknown path returns JSON 404" 404

headers=$(curl -s -D - -o /dev/null "$BASE/")
grep -qi '^x-content-type-options: nosniff' <<< "$headers" || { BODY=$headers; fail "security headers"; }
pass "security headers are set by Nginx"
if grep -qiE '^server: nginx/[0-9]' <<< "$headers"; then BODY=$headers; fail "Nginx version is hidden"; fi
pass "Nginx version is hidden (server_tokens off)"

echo "All $PASSED checks passed."
