# Agent Platform

## Содержимое

```
proxy/app/ - FastAPI-прокси
mock_llm/app/ - три мок llm для локальных прогонов
config/ - YAML-конфиги (балансер, auth, guardrails, OTEL, Grafana)
scripts/ - smoke и нагрузочные тесты
reports/ - сравнение стратегий балансировки
```

## Архитектура

```
client -> proxy:8000 -> mock-llm-1..3 (или внешние API)
                │          
                └── OTLP -> otel-collector -> prometheus -> grafana
                └── runs  -> mlflow
```

Пример одного запроса `POST /v1/chat/completions`:

```bash
curl -s http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"model":"minimax/minimax-m2.5","messages":[{"role":"user","content":"Hi"}]}'
```

Внутри:
```
Bearer -> AuthMiddleware -> guardrails.check_input
      -> SmartBalancer.select(model)       (health / latency / round_robin)
      -> providers.forward_request
      -> prometheus + mlflow + response
```

## Quick start

```bash
cp .env.example .env
docker compose up -d --build
docker logs llm-proxy | grep -A3 bootstrap    # достать admin-токен
```

Эндпоинты: proxy `:8000`, Grafana `:3000` (admin/admin), Prometheus `:9090`, MLflow `:5000`.

## API

Все пути, кроме `/health`, `/metrics`, `/docs`, `/v1/auth/tokens`, требуют авторизации через bearer токен

Поддерживаемые модели: `minimax/minimax-m2.5`, `deepseek-chat`, `GigaChat`

### Авторизация

```bash
curl -X POST http://localhost:8000/v1/auth/tokens \
  -H "Authorization: Bearer $ADMIN" -H 'Content-Type: application/json' \
  -d '{"principal_id":"u1","kind":"user","scopes":["llm:invoke"]}'
```

### Провайдеры и агенты
CRUD на `/v1/providers` и `/v1/agents`; агент после регистрации получает свой токен со scope `agent:invoke:<id>`. Smoke-примеры - в `scripts/test_provider_registry.sh`, `scripts/test_agent_registry.sh`.

## Guardrails

Файл `proxy/app/guardrails.py` содержит regex правила на prompt injection на секреты и лимиты `max_input_chars` / `max_messages`
