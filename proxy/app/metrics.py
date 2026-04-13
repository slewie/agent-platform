from prometheus_client import Counter, Histogram, Gauge, make_asgi_app

REQUEST_COUNT = Counter(
    "llm_proxy_requests_total",
    "Total proxied LLM requests",
    ["model", "provider", "status_code"],
)

REQUEST_LATENCY = Histogram(
    "llm_proxy_request_duration_seconds",
    "Proxied request latency in seconds",
    ["model", "provider"],
    buckets=[0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0],
)

TTFT = Histogram(
    "llm_proxy_ttft_seconds",
    "Time to first token",
    ["model", "provider"],
    buckets=[0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0],
)

TPOT = Histogram(
    "llm_proxy_tpot_seconds",
    "Time per output token",
    ["model", "provider"],
    buckets=[0.01, 0.025, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.5, 1.0],
)

INPUT_TOKENS = Counter(
    "llm_proxy_input_tokens_total",
    "Prompt tokens consumed",
    ["model", "provider"],
)

OUTPUT_TOKENS = Counter(
    "llm_proxy_output_tokens_total",
    "Completion tokens produced",
    ["model", "provider"],
)

COST_USD = Counter(
    "llm_proxy_request_cost_usd_total",
    "Accumulated cost in USD",
    ["model", "provider"],
)

PROVIDER_HEALTHY = Gauge(
    "llm_proxy_provider_healthy",
    "Provider availability (1=up, 0=ejected)",
    ["provider"],
)

PROVIDER_LATENCY_EWMA = Gauge(
    "llm_proxy_provider_latency_ewma_seconds",
    "EWMA of provider response latency",
    ["provider"],
)

PROVIDER_CIRCUIT_STATE = Gauge(
    "llm_proxy_provider_circuit_state",
    "Circuit breaker state (0=closed, 1=half_open, 2=open)",
    ["provider"],
)

AGENT_INVOCATIONS = Counter(
    "llm_proxy_agent_invocations_total",
    "A2A agent invocations",
    ["agent_id", "status"],
)

GUARDRAIL_HITS = Counter(
    "llm_proxy_guardrail_hits_total",
    "Guardrail rule triggers",
    ["rule_id", "action", "direction"],
)

AUTH_FAILURES = Counter(
    "llm_proxy_auth_failures_total",
    "Failed auth checks",
    ["reason"],
)

metrics_app = make_asgi_app()
