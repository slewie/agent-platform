#!/bin/bash

BASE_URL="${1:-http://localhost:8000}"
TOKEN="${TOKEN:?set TOKEN=<admin bootstrap token>}"

echo "=== Smoke Test: Streaming ==="
echo "Target: $BASE_URL"
echo ""

for MODEL in "minimax/minimax-m2.5" "deepseek-chat" "GigaChat"; do
    echo "Model: $MODEL (streaming)"
    echo "  Chunks:"

    curl -N --max-time 30 -s \
        -X POST "$BASE_URL/v1/chat/completions" \
        -H "Authorization: Bearer $TOKEN" \
        -H "Content-Type: application/json" \
        -d "{
            \"model\": \"$MODEL\",
            \"messages\": [{\"role\": \"user\", \"content\": \"Hello\"}],
            \"stream\": true
        }" | while IFS= read -r line; do
        if [ -n "$line" ]; then
            echo "    $line"
        fi
    done

    echo "  (done)"
    echo ""
done

echo "=== Streaming test complete ==="
