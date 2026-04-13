import httpx
from .config import ProviderConfig

http_client = httpx.AsyncClient(
    timeout=httpx.Timeout(connect=5.0, read=120.0, write=5.0, pool=5.0),
    follow_redirects=True,
)


def _build_headers(provider: ProviderConfig) -> dict:
    h = {"Content-Type": "application/json"}
    if provider.api_key:
        h["Authorization"] = f"Bearer {provider.api_key}"
    return h


async def forward_request(provider: ProviderConfig, body: dict) -> httpx.Response:
    return await http_client.post(
        provider.url,
        json=body,
        headers=_build_headers(provider),
        timeout=provider.timeout_s or None,
    )
