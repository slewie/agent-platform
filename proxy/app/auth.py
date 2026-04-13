import os
import re
import uuid
from pathlib import Path
from dataclasses import dataclass, field

import yaml
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse


@dataclass
class Principal:
    id: str
    kind: str = "service"
    scopes: list[str] = field(default_factory=list)
    label: str = ""

    def has(self, scope: str) -> bool:
        if "*" in self.scopes or scope in self.scopes:
            return True
        for s in self.scopes:
            if s.endswith(":*") and scope.startswith(s[:-1]):
                return True
        return False


TOKENS: dict[str, Principal] = {}
PRINCIPALS: dict[str, Principal] = {}
BOOTSTRAP_TOKENS: dict[str, str] = {}


_RULES: list[tuple[str, re.Pattern, str]] = [
    ("POST",   re.compile(r"^/v1/chat/completions$"),                "llm:invoke"),
    ("POST",   re.compile(r"^/v1/agents$"),                          "agent:register"),
    ("GET",    re.compile(r"^/v1/agents/?$"),                        "agent:read"),
    ("GET",    re.compile(r"^/v1/agents/[^/]+$"),                    "agent:read"),
    ("DELETE", re.compile(r"^/v1/agents/[^/]+$"),                    "agent:register"),
    ("POST",   re.compile(r"^/v1/agents/(?P<id>[^/]+)/invoke$"),     "agent:invoke:{id}"),
    ("*",      re.compile(r"^/v1/providers.*$"),                     "provider:manage"),
    ("POST",   re.compile(r"^/v1/auth/tokens$"),                     "auth:issue"),
    ("DELETE", re.compile(r"^/v1/auth/tokens/[^/]+$"),               "auth:issue"),
    ("GET",    re.compile(r"^/v1/auth/principals$"),                 "auth:issue"),
    ("GET",    re.compile(r"^/v1/auth/bootstrap$"),                  "auth:issue"),
]

_PUBLIC = [
    re.compile(r"^/health$"),
    re.compile(r"^/metrics.*$"),
    re.compile(r"^/docs.*$"),
    re.compile(r"^/openapi.json$"),
    re.compile(r"^/redoc.*$"),
    re.compile(r"^/providers/health$"),
]


def is_public(path: str) -> bool:
    return any(r.match(path) for r in _PUBLIC)


def required_scope(method: str, path: str) -> str | None:
    for m, pat, scope in _RULES:
        if m != "*" and m != method:
            continue
        mo = pat.match(path)
        if not mo:
            continue
        return scope.format(**mo.groupdict())
    return None


def init(config_path: str | None) -> None:
    TOKENS.clear()
    PRINCIPALS.clear()
    BOOTSTRAP_TOKENS.clear()

    if config_path and Path(config_path).exists():
        raw = yaml.safe_load(Path(config_path).read_text()) or {}
        for p in raw.get("principals") or []:
            pr = Principal(
                id=p["id"],
                kind=p.get("kind", "service"),
                scopes=list(p.get("scopes") or []),
                label=p.get("label", ""),
            )
            PRINCIPALS[pr.id] = pr
            tok = uuid.uuid4().hex
            TOKENS[tok] = pr
            BOOTSTRAP_TOKENS[pr.id] = tok

    if BOOTSTRAP_TOKENS and os.getenv("AUTH_PRINT_BOOTSTRAP", "1") == "1":
        print("[auth] bootstrap tokens:", flush=True)
        for pid, t in BOOTSTRAP_TOKENS.items():
            print(f"  {pid}: {t}", flush=True)


def add_principal(pr: Principal) -> None:
    PRINCIPALS[pr.id] = pr


def issue(principal_id: str) -> str:
    pr = PRINCIPALS.get(principal_id)
    if pr is None:
        raise KeyError(principal_id)
    tok = uuid.uuid4().hex
    TOKENS[tok] = pr
    return tok


def revoke(token: str) -> bool:
    return TOKENS.pop(token, None) is not None


class AuthMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, metrics_counter=None):
        super().__init__(app)
        self._m = metrics_counter

    async def dispatch(self, request, call_next):
        path = request.url.path
        if is_public(path):
            return await call_next(request)

        header = request.headers.get("authorization", "")
        token = header[7:].strip() if header.lower().startswith("bearer ") else ""
        pr = TOKENS.get(token) if token else None

        if pr is None:
            if self._m:
                self._m.labels(reason="unauthenticated").inc()
            return JSONResponse({"error": "unauthenticated"}, status_code=401)

        needed = required_scope(request.method, path)
        if needed and not pr.has(needed):
            if self._m:
                self._m.labels(reason="forbidden").inc()
            return JSONResponse(
                {"error": "forbidden", "required_scope": needed},
                status_code=403,
            )

        request.state.principal = pr
        return await call_next(request)
