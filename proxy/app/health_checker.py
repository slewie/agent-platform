import asyncio
import logging
import time

import httpx

from .balancer import SmartBalancer
from .health_tracker import tracker

log = logging.getLogger(__name__)


async def _probe(client: httpx.AsyncClient, provider) -> None:
    url = provider.health_url
    if not url:
        u = provider.url
        if u.endswith("/v1/chat/completions"):
            url = u[: -len("/v1/chat/completions")] + "/health"
        else:
            return
    t0 = time.monotonic()
    try:
        r = await client.get(url, timeout=5.0)
        if 200 <= r.status_code < 400:
            tracker.record_success(provider.name, time.monotonic() - t0)
        else:
            tracker.record_failure(provider.name)
    except Exception:
        tracker.record_failure(provider.name)


async def run(balancer: SmartBalancer, interval: float = 15.0):
    async with httpx.AsyncClient() as client:
        while True:
            try:
                providers = balancer.all_providers()
                if providers:
                    await asyncio.gather(
                        *[_probe(client, p) for p in providers], return_exceptions=True
                    )
            except Exception as e:
                log.warning("health_checker loop error: %s", e)
            await asyncio.sleep(interval)
