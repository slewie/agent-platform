#!/usr/bin/env bash
set -euo pipefail
BASE=${BASE:-http://localhost:8000}
TOKEN="${TOKEN:?set TOKEN=<admin bootstrap token>}"
AUTH=(-H "Authorization: Bearer $TOKEN")

echo "== register agent =="
CARD=$(curl -s -X POST "$BASE/v1/agents" "${AUTH[@]}" -H 'Content-Type: application/json' -d '{
  "name": "echo-agent",
  "description": "returns its input",
  "endpoint_url": "http://mock-llm-1:8001/health",
  "supported_methods": ["ping"]
}')
echo "$CARD"
ID=$(echo "$CARD" | python -c 'import sys, json; print(json.load(sys.stdin)["id"])')

echo "== list =="
curl -s "$BASE/v1/agents" "${AUTH[@]}" | head -c 500; echo

echo "== get $ID =="
curl -s "$BASE/v1/agents/$ID" "${AUTH[@]}"; echo

echo "== delete =="
curl -s -X DELETE "$BASE/v1/agents/$ID" "${AUTH[@]}"; echo
