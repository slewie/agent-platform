import re

_RULES: list[tuple[str, re.Pattern, str]] = [
    ("POST", re.compile(r"^/v1/chat/completions$"), "llm:invoke"),
    ("POST", re.compile(r"^/v1/agents$"), "agent:register"),
    ("GET", re.compile(r"^/v1/agents/?$"), "agent:read"),
    ("GET", re.compile(r"^/v1/agents/[^/]+$"), "agent:read"),
    ("DELETE", re.compile(r"^/v1/agents/[^/]+$"), "agent:register"),
    ("POST", re.compile(r"^/v1/agents/(?P<id>[^/]+)/invoke$"), "agent:invoke:{id}"),
    ("*", re.compile(r"^/v1/providers.*$"), "provider:manage"),
    ("POST", re.compile(r"^/v1/auth/tokens$"), "auth:issue"),
    ("DELETE", re.compile(r"^/v1/auth/tokens/[^/]+$"), "auth:issue"),
    ("GET", re.compile(r"^/v1/auth/principals$"), "auth:issue"),
]

_PUBLIC = [
    re.compile(r"^/health$"),
    re.compile(r"^/metrics.*$"),
    re.compile(r"^/docs.*$"),
    re.compile(r"^/openapi.json$"),
    re.compile(r"^/redoc.*$"),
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


def has_scope(principal, scope: str) -> bool:
    if principal is None:
        return False
    return principal.has(scope)
