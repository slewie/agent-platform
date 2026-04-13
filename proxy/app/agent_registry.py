import uuid
from typing import Any

import httpx
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from .metrics import AGENT_INVOCATIONS
from .tracing import agent_span
from .auth import Principal, add_principal, issue as auth_issue


class AgentCard(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: str = ""
    version: str = "0.1.0"
    endpoint_url: str
    supported_methods: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class InvokePayload(BaseModel):
    method: str
    params: dict[str, Any] = Field(default_factory=dict)


AGENTS: dict[str, AgentCard] = {}


def init() -> None:
    AGENTS.clear()


router = APIRouter(prefix="/v1/agents", tags=["agents"])


@router.post("")
async def register(card: AgentCard):
    AGENTS[card.id] = card
    try:
        add_principal(
            Principal(
                id=f"agent:{card.id}",
                kind="agent",
                scopes=[f"agent:invoke:{card.id}"],
                label=card.name,
            )
        )
        token = auth_issue(f"agent:{card.id}")
    except Exception:
        token = ""
    return {**card.model_dump(), "token": token}


@router.get("")
async def list_agents():
    return [c.model_dump() for c in AGENTS.values()]


@router.get("/{agent_id}")
async def get_agent(agent_id: str):
    c = AGENTS.get(agent_id)
    if c is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return c


@router.delete("/{agent_id}")
async def delete_agent(agent_id: str):
    if AGENTS.pop(agent_id, None) is None:
        raise HTTPException(status_code=404, detail="agent not found")
    return {"deleted": agent_id}


@router.post("/{agent_id}/invoke")
async def invoke_agent(agent_id: str, payload: InvokePayload):
    card = AGENTS.get(agent_id)
    if card is None:
        raise HTTPException(status_code=404, detail="agent not found")
    if card.supported_methods and payload.method not in card.supported_methods:
        raise HTTPException(
            status_code=400, detail=f"method '{payload.method}' not supported"
        )

    with agent_span(agent_id, payload.method) as span:
        span.log_dict(
            {"method": payload.method, "params": payload.params}, "input.json"
        )
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                r = await client.post(
                    card.endpoint_url,
                    json={"method": payload.method, "params": payload.params},
                )
            AGENT_INVOCATIONS.labels(agent_id=agent_id, status=str(r.status_code)).inc()
            span.log_metric("upstream_status", r.status_code)
            try:
                body = r.json()
            except Exception:
                body = {"raw": r.text}
            span.log_dict(
                body if isinstance(body, dict) else {"data": body}, "output.json"
            )
            return {"status_code": r.status_code, "body": body}
        except httpx.HTTPError as e:
            AGENT_INVOCATIONS.labels(agent_id=agent_id, status="error").inc()
            raise HTTPException(status_code=502, detail=f"upstream error: {e}")
