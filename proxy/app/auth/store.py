import json
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from . import tokens as tokenlib


@dataclass
class Principal:
    id: str
    kind: str  # user | agent | service
    scopes: list[str] = field(default_factory=list)
    label: str = ""

    def has(self, scope: str) -> bool:
        if scope in self.scopes or "*" in self.scopes:
            return True
        for s in self.scopes:
            if s.endswith(":*") and scope.startswith(s[:-1]):
                return True
        return False


class TokenStore:
    def __init__(self, secret: str, config_path: str | None, state_path: str):
        self._secret = secret
        self._config_path = Path(config_path) if config_path else None
        self._state_path = Path(state_path)
        self._lock = threading.Lock()
        self._principals: dict[str, Principal] = {}
        self._issued: dict[str, str] = {}
        self._load_config()
        self._load_state()

    def _load_config(self) -> None:
        if not self._config_path or not self._config_path.exists():
            return
        with open(self._config_path) as f:
            raw = yaml.safe_load(f) or {}
        for p in raw.get("principals") or []:
            pr = Principal(
                id=p["id"],
                kind=p.get("kind", "service"),
                scopes=list(p.get("scopes") or []),
                label=p.get("label", ""),
            )
            self._principals[pr.id] = pr

    def _load_state(self) -> None:
        if not self._state_path.exists():
            return
        try:
            data = json.loads(self._state_path.read_text())
        except Exception:
            return
        for p in data.get("principals") or []:
            pr = Principal(**p)
            # статические принципалы из config имеют приоритет
            self._principals.setdefault(pr.id, pr)
        self._issued.update(data.get("issued") or {})

    def _persist(self) -> None:
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._state_path.with_suffix(".tmp")
        payload = {
            "principals": [
                p.__dict__ for p in self._principals.values() if p.kind != "static"
            ],
            "issued": self._issued,
        }
        tmp.write_text(json.dumps(payload, indent=2))
        tmp.replace(self._state_path)

    def add_principal(self, principal: Principal) -> None:
        with self._lock:
            self._principals[principal.id] = principal
            self._persist()

    def issue(self, principal_id: str, ttl_s: int | None = None) -> str:
        with self._lock:
            pr = self._principals.get(principal_id)
            if pr is None:
                raise KeyError(principal_id)
            tok = tokenlib.mint(self._secret, pr.id, pr.kind, pr.scopes, ttl_s)
            self._issued[tok.split("_")[-1]] = pr.id
            self._persist()
            return tok

    def issue_static(self, token: str, principal: Principal) -> None:
        """Принять уже сформированный токен (из конфига)."""
        with self._lock:
            self._principals[principal.id] = principal
            self._issued[token.split("_")[-1]] = principal.id

    def revoke(self, token_id: str) -> bool:
        with self._lock:
            if token_id in self._issued:
                del self._issued[token_id]
                self._persist()
                return True
            return False

    def authenticate(self, token: str) -> Optional[Principal]:
        obj = tokenlib.verify(self._secret, token)
        if obj is None:
            return None
        sig_id = token.split("_")[-1]
        if self._issued and sig_id not in self._issued:
            # токен подписан, но отозван - отвергаем
            return None
        pr = self._principals.get(obj["id"])
        if pr is None:
            # токен для удалённого принципала
            return None
        # scopes берём из актуального принципала, не из токена
        return pr

    def list_principals(self) -> list[Principal]:
        return list(self._principals.values())

    def delete_principal(self, principal_id: str) -> bool:
        with self._lock:
            if principal_id in self._principals:
                del self._principals[principal_id]
                # отзываем все его токены
                self._issued = {
                    k: v for k, v in self._issued.items() if v != principal_id
                }
                self._persist()
                return True
            return False


_store: Optional[TokenStore] = None
_bootstrap_tokens: dict[str, str] = {}


def init(secret: str, config_path: str | None, state_path: str) -> TokenStore:
    global _store, _bootstrap_tokens
    _store = TokenStore(secret, config_path, state_path)
    _bootstrap_tokens = {}
    for p in _store.list_principals():
        tok = tokenlib.mint(secret, p.id, p.kind, p.scopes, None)
        _store._issued[tok.split("_")[-1]] = p.id
        _bootstrap_tokens[p.id] = tok
    if _bootstrap_tokens and os.getenv("AUTH_PRINT_BOOTSTRAP", "1") == "1":
        print("[auth] bootstrap tokens:")
        for pid, tok in _bootstrap_tokens.items():
            print(f"  {pid}: {tok}")
    return _store


def get_store() -> TokenStore:
    if _store is None:
        raise RuntimeError("auth store not initialised")
    return _store


def bootstrap_tokens() -> dict[str, str]:
    return dict(_bootstrap_tokens)
