#!/usr/bin/env bash
# Полный нагрузочный прогон: burst / sustained / mixed / chaos.
# Ожидает в окружении AUTH_TOKEN
# Пишет отчёты в reports/load_<timestamp>/*.json и summary.csv.

set -euo pipefail
URL="${URL:-http://localhost:8000}"
TOKEN="${AUTH_TOKEN:?need AUTH_TOKEN env var}"
CHAOS_TARGET="${CHAOS_TARGET:-http://localhost:8011}"  # mock-llm-1 proxied port
OUT_DIR="reports/load_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$OUT_DIR"

run() {
  local name="$1"; shift
  echo "=== $name ==="
  python scripts/load_test.py --url "$URL" --token "$TOKEN" --out "$OUT_DIR/${name}.json" "$@"
}

run burst      --scenario burst     --requests 200
run sustained  --scenario sustained --rps 20 --duration 30
run mixed      --scenario mixed     --rps 15 --duration 30
run chaos      --scenario chaos     --rps 15 --duration 45 --chaos-target "$CHAOS_TARGET"

python - <<PY > "$OUT_DIR/summary.csv"
import json, os
out = "$OUT_DIR"
files = ["burst", "sustained", "mixed", "chaos"]
print("scenario,total,success,errors,throughput_rps,p50,p95,p99")
for f in files:
    path = os.path.join(out, f + ".json")
    if not os.path.exists(path): continue
    s = json.load(open(path))
    lat = s["latency"]
    print(f"{f},{s['total']},{s['success']},{s['errors']},{s['throughput_rps']},{lat['p50']},{lat['p95']},{lat['p99']}")
PY

echo "Report dir: $OUT_DIR"
