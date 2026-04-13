import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import (
    agent_registry,
    guardrails,
    health_checker,
    provider_registry,
    router,
    tracing,
)
from .auth import AuthMiddleware, init as auth_init
from .auth_router import router as auth_router
from .balancer import SmartBalancer
from .config import load_config
from .health import router as health_router
from .metrics import AUTH_FAILURES, metrics_app


@asynccontextmanager
async def lifespan(app: FastAPI):
    models = load_config(
        os.getenv("BALANCER_CONFIG_PATH", "/app/config/balancer_config.yaml")
    )
    balancer = SmartBalancer(
        models, strategy_name=os.getenv("BALANCER_STRATEGY", "health")
    )
    router.set_balancer(balancer)

    provider_registry.init(balancer)
    agent_registry.init()
    auth_init(os.getenv("AUTH_CONFIG_PATH", "/app/config/auth.yaml"))
    guardrails.init(os.getenv("GUARDRAILS_CONFIG_PATH", "/app/config/guardrails.yaml"))
    tracing.init_mlflow()

    hc_task = None
    if os.getenv("HEALTH_CHECK_ENABLED", "1") == "1":
        interval = float(os.getenv("HEALTH_CHECK_INTERVAL_S", "15"))
        hc_task = asyncio.create_task(health_checker.run(balancer, interval))

    try:
        yield
    finally:
        if hc_task:
            hc_task.cancel()
            try:
                await hc_task
            except (asyncio.CancelledError, Exception):
                pass
        from .providers import http_client

        await http_client.aclose()


app = FastAPI(title="LLM Proxy / Agent Platform", lifespan=lifespan)
tracing.init_otel(app)
app.add_middleware(AuthMiddleware, metrics_counter=AUTH_FAILURES)
app.include_router(router.router)
app.include_router(health_router)
app.include_router(provider_registry.router)
app.include_router(agent_registry.router)
app.include_router(auth_router)
app.mount("/metrics", metrics_app)
