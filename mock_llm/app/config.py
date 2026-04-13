import os


class MockConfig:

    instance_name: str = os.getenv("INSTANCE_NAME", "mock-llm-default")
    model_name: str = os.getenv("MOCK_MODEL_NAME", "mock-gpt")
    min_latency_ms: int = int(os.getenv("MOCK_MIN_LATENCY_MS", "200"))
    max_latency_ms: int = int(os.getenv("MOCK_MAX_LATENCY_MS", "600"))
    response_tokens: int = int(os.getenv("MOCK_RESPONSE_TOKENS", "30"))
    error_rate: float = float(os.getenv("MOCK_ERROR_RATE", "0.0"))
    token_delay_ms: int = int(os.getenv("MOCK_TOKEN_DELAY_MS", "50"))
    echo: bool = os.getenv("MOCK_ECHO", "0") == "1"


config = MockConfig()
