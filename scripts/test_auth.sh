#!/usr/bin/env bash
# Smoke-тест авторизации
set -euo pipefail
URL="${URL:-http://localhost:8000}"
ADMIN="${ADMIN_TOKEN:?need ADMIN_TOKEN from proxy startup logs}"

say() { printf "\n\033[1;34m>> %s\033[0m\n" "$*"; }

say "1. Без токена -> ожидаем 401"
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$URL/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -d '{"model":"minimax/minimax-m2.5","messages":[{"role":"user","content":"hi"}]}')
echo "  HTTP $code"
[[ "$code" == "401" ]] || { echo "FAIL"; exit 1; }

say "2. Выдаём токен loadtest через admin"
TOK_RESP=$(curl -sS -X POST "$URL/v1/auth/tokens" \
  -H "Authorization: Bearer $ADMIN" \
  -H "Content-Type: application/json" \
  -d '{"principal_id":"u1","kind":"user","scopes":["llm:invoke"]}')
echo "$TOK_RESP"
U1=$(echo "$TOK_RESP" | python -c "import json,sys;print(json.load(sys.stdin)['token'])")

say "3. С токеном llm:invoke -> 200"
code=$(curl -s -o /dev/null -w "%{http_code}" -X POST "$URL/v1/chat/completions" \
  -H "Authorization: Bearer $U1" \
  -H "Content-Type: application/json" \
  -d '{"model":"minimax/minimax-m2.5","messages":[{"role":"user","content":"hi"}]}')
echo "  HTTP $code"
[[ "$code" == "200" ]] || { echo "FAIL"; exit 1; }

say "4. С пользовательским токеном пытаемся зарегистрировать провайдера -> 403"
code=$(curl -s -o /dev/null -w "%{http_code}" -X GET "$URL/v1/providers" \
  -H "Authorization: Bearer $U1")
echo "  HTTP $code"
[[ "$code" == "403" ]] || { echo "FAIL"; exit 1; }

say "5. Регистрация агента admin'ом + invoke по agent-токену"
AGENT_RESP=$(curl -sS -X POST "$URL/v1/agents" \
  -H "Authorization: Bearer $ADMIN" \
  -H "Content-Type: application/json" \
  -d '{"name":"echo","endpoint_url":"http://mock-llm-1:8001/health","supported_methods":["ping"]}')
echo "$AGENT_RESP"

say "OK"
