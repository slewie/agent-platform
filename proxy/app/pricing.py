from .config import ProviderConfig


def compute_cost(
    provider: ProviderConfig, input_tokens: int, output_tokens: int
) -> float:
    return (
        provider.price_input_per_1k * input_tokens / 1000.0
        + provider.price_output_per_1k * output_tokens / 1000.0
    )
