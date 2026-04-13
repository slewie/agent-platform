import os
from typing import Optional

from pydantic import BaseModel
from fastapi import APIRouter, HTTPException

from .balancer import SmartBalancer
from .config import ProviderConfig


class Provider(BaseModel):
    model: str
    name: str
    url: str
    api_key_env: str = ""
    weight: int = 1
    priority: int = 1
    price_input_per_1k: float = 0.0
    price_output_per_1k: float = 0.0
    timeout_s: float = 60.0
    health_url: str = ""


_balancer: Optional[SmartBalancer] = None
ENTRIES: dict[str, Provider] = {}


def init(balancer: SmartBalancer) -> None:
    global _balancer
    _balancer = balancer
    ENTRIES.clear()


router = APIRouter(prefix="/v1/providers", tags=["providers"])


@router.post("", response_model=Provider)
async def register_provider(p: Provider):
    if _balancer is None:
        raise HTTPException(status_code=503, detail="balancer not ready")
    cfg = ProviderConfig(
        name=p.name,
        url=p.url,
        api_key=os.getenv(p.api_key_env, "") if p.api_key_env else "",
        weight=p.weight,
        priority=p.priority,
        price_input_per_1k=p.price_input_per_1k,
        price_output_per_1k=p.price_output_per_1k,
        timeout_s=p.timeout_s,
        health_url=p.health_url,
    )
    _balancer.add_provider(p.model, cfg)
    ENTRIES[p.name] = p
    return p


@router.get("")
async def list_providers():
    return [p.model_dump() for p in ENTRIES.values()]


@router.delete("/{name}")
async def delete_provider(name: str):
    if _balancer is None or not _balancer.remove_provider(name):
        raise HTTPException(status_code=404, detail="provider not found")
    ENTRIES.pop(name, None)
    return {"deleted": name}
