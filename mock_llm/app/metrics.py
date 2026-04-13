from prometheus_client import Counter, Histogram, make_asgi_app

REQUEST_COUNT = Counter(
    "mock_llm_requests_total",
    "Total requests to mock LLM",
    ["instance", "model", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "mock_llm_request_duration_seconds",
    "Request latency in seconds",
    ["instance", "model"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 2.0, 5.0],
)

metrics_app = make_asgi_app()
