from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from .auth import (
    Principal,
    PRINCIPALS,
    BOOTSTRAP_TOKENS,
    add_principal,
    issue,
    revoke,
)


router = APIRouter(prefix="/v1/auth", tags=["auth"])


class IssueIn(BaseModel):
    principal_id: str
    kind: str = "service"
    scopes: list[str] = Field(default_factory=list)
    label: str = ""
    ttl_s: int | None = None


class IssueOut(BaseModel):
    principal_id: str
    token: str


@router.post("/tokens", response_model=IssueOut)
async def issue_token(payload: IssueIn):
    add_principal(
        Principal(
            id=payload.principal_id,
            kind=payload.kind,
            scopes=payload.scopes,
            label=payload.label,
        )
    )
    return IssueOut(principal_id=payload.principal_id, token=issue(payload.principal_id))


@router.delete("/tokens/{token}")
async def revoke_token(token: str):
    if not revoke(token):
        raise HTTPException(status_code=404, detail="token not found")
    return {"revoked": token}


@router.get("/principals")
async def list_principals():
    return [p.__dict__ for p in PRINCIPALS.values()]


@router.get("/bootstrap")
async def list_bootstrap():
    return BOOTSTRAP_TOKENS
