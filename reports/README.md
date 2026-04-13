# Нагрузочные прогоны

Сценарии: `scripts/load_test.py` (burst / sustained / mixed / chaos), полный запуск - `scripts/run_load_suite.sh`. Результаты последнего прогона - `load/`, сравнение стратегий балансировки - `strategy_compare/`.

## Последний прогон (папка `load`)

| scenario | total | ok | err | throughput, rps | p50, ms | p95, ms | p99, ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| burst     | 200 | 159 | 41  | 5.63 | 18.2 | 29.8 | 32.2 |
| sustained | 598 | 478 | 120 | 5.19 | 32.0 | 66.6 | 69.2 |
| mixed     | 448 | 401 | 47  | 5.41 | 29.3 | 48.2 | 60.2 |
| chaos     | 673 | 534 | 139 | 5.52 | 44.0 | 69.0 | 78.4 |


# Сравнение стратегий балансировки

Сценарий `mixed`, 30 с, 15 RPS, один стенд (моки + неживые реальные апстримы). Прокси рестартовался между прогонами с разным `BALANCER_STRATEGY`.

| strategy    | total | ok  | err | rps  | p50, ms | p95, ms | p99, ms | avg, ms |
|-------------|------:|----:|----:|-----:|--------:|--------:|--------:|--------:|
| round_robin |   448 | 390 |  58 | 5.58 |   31.33 |   52.28 |   72.41 |   31.33 |
| health      |   448 | 403 |  45 | 4.15 |   37.59 |   59.55 |   75.32 |   36.85 |
| latency     |   448 | 394 |  54 | 4.58 |   30.39 |   65.87 |   77.63 |   33.08 |

Наблюдения:
- **health** - наивысший success (403/448): фильтрует провайдеров в OPEN и не пускает на них трафик. Немного ниже RPS, тк отказы тратят меньше времени, но живые провайдеры получают пропорционально больше нагрузки и медленнее отвечают.
- **round_robin** - худший success (390/448): гонит в том числе на deepseek/openrouter/gigachat без ключей, они отвечают 402/502
- **latency** - лучший p50 (трафик уходит на быстрый `mock-3`), но хвост хуже, тк концентрация на одном провайдере раздувает его очередь.


# Как повторить

```bash
# Поднять стенд
docker compose up -d --build
AUTH_TOKEN=$(docker logs llm-proxy 2>&1 | awk '/^  admin:/ {print $2}' | tail -1)

# Прогнать полное нагрузочное тестирование
sh scripts/run_load_suite.sh

# Сравнить стратегии вручную, перезапуская proxy с разными BALANCER_STRATEGY
BALANCER_STRATEGY=round_robin docker compose up -d proxy
python scripts/load_test.py --scenario mixed --rps 15 --duration 30 \
  --out reports/strategy_compare/round_robin.json
```
