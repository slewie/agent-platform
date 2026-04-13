#!/bin/bash
set -e

BASE_URL="${1:-http://localhost:8000}"
TOKEN="${TOKEN:?set TOKEN=<admin bootstrap token>}"
AUTH=(-H "Authorization: Bearer $TOKEN")
PASS=0
FAIL=0

echo "=== Smoke Test: Non-Streaming ==="
echo "Target: $BASE_URL"
echo ""

for MODEL in "minimax/minimax-m2.5" "deepseek-chat" "GigaChat"; do
    echo "Model: $MODEL"
    RESPONSE=$(curl -s -w "\n%{http_code}" \
        -X POST "$BASE_URL/v1/chat/completions" \
        "${AUTH[@]}" \
        -H "Content-Type: application/json" \
        -d "{
            \"model\": \"$MODEL\",
            \"messages\": [{\"role\": \"user\", \"content\": \"Hello, test request\"}],
            \"stream\": false
        }")

    HTTP_CODE=$(echo "$RESPONSE" | tail -1)
    BODY=$(echo "$RESPONSE" | sed '$d')

    if [ "$HTTP_CODE" = "200" ]; then
        echo "  Status: $HTTP_CODE OK"
        PASS=$((PASS + 1))
    else
        echo "  Status: $HTTP_CODE FAIL"
        echo "  Body: $BODY"
        FAIL=$((FAIL + 1))
    fi
    echo ""
done

echo "Round-Robin Test (minimax/minimax-m2.5, 4 requests)"
for i in 1 2 3 4; do
    PROVIDER=$(curl -s -D - \
        -X POST "$BASE_URL/v1/chat/completions" \
        "${AUTH[@]}" \
        -H "Content-Type: application/json" \
        -d '{"model":"minimax/minimax-m2.5","messages":[{"role":"user","content":"test"}],"stream":false}' \
        2>/dev/null | grep -i "x-provider-name" | tr -d '\r')
    echo "  Request $i: $PROVIDER"
done
echo ""

echo "Health Check"
curl -s "$BASE_URL/health"
echo ""

echo ""
echo "=== Results: $PASS passed, $FAIL failed ==="
