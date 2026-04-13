#!/usr/bin/env bash
set -euo pipefail
BASE=${BASE:-http://localhost:8000}
TOKEN="${TOKEN:?set TOKEN=<admin bootstrap token>}"
AUTH=(-H "Authorization: Bearer $TOKEN")

echo "== register provider =="
curl -s -X POST "$BASE/v1/providers" "${AUTH[@]}" -H 'Content-Type: application/json' -d '{
  "model": "minimax/minimax-m2.5",
  "name": "mock-dyn",
  "url": "http://mock-llm-1:8001/v1/chat/completions",
  "health_url": "http://mock-llm-1:8001/health",
  "weight": 1,
  "priority": 3,
  "price_input_per_1k": 0.0005,
  "price_output_per_1k": 0.0015,
  "timeout_s": 20
}'; echo

echo "== list =="
curl -s "$BASE/v1/providers" "${AUTH[@]}"; echo

echo "== hit chat endpoint (mix may include mock-dyn) =="
for i in 1 2 3 4; do
  curl -s -D- -o /dev/null "$BASE/v1/chat/completions" \
    "${AUTH[@]}" -H 'Content-Type: application/json' \
    -d '{"model":"minimax/minimax-m2.5","messages":[{"role":"user","content":"hi"}]}' \
    | grep -i 'X-Provider-Name\|X-Cost-USD' || true
done

echo "== delete =="
curl -s -X DELETE "$BASE/v1/providers/mock-dyn" "${AUTH[@]}"; echo
