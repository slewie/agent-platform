import re
from pathlib import Path

import yaml


RULES: list[tuple[re.Pattern, str]] = [
    # prompt injection
    (re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+(?:instructions|messages|prompts)", re.I), "pi_ignore_previous"),
    (re.compile(r"<\|(?:system|im_start|im_end)\|>"), "pi_chat_tpl_marker"),
    (re.compile(r"\[INST\].*\[/INST\]", re.I | re.DOTALL), "pi_llama_marker"),
    # secrets
    (re.compile(r"AKIA[0-9A-Z]{16}"), "sec_aws_access_key"),
    (re.compile(r"sk-(?:proj-)?[A-Za-z0-9_\-]{32,}"), "sec_openai_key"),
    (re.compile(r"ghp_[A-Za-z0-9]{36,}"), "sec_github_pat"),
]

_MAX_CHARS = 32000
_MAX_MESSAGES = 64
_ACTIVE: list[tuple[re.Pattern, str]] = list(RULES)


def init(config_path: str | None) -> None:
    global _ACTIVE, _MAX_CHARS, _MAX_MESSAGES
    if not config_path or not Path(config_path).exists():
        _ACTIVE = list(RULES)
        return
    cfg = yaml.safe_load(Path(config_path).read_text()) or {}
    disabled = set(cfg.get("disabled_rules") or [])
    _ACTIVE = [(p, r) for p, r in RULES if r not in disabled]
    _MAX_CHARS = int(cfg.get("max_input_chars", 32000))
    _MAX_MESSAGES = int(cfg.get("max_messages", 64))


def check_input(messages) -> str | None:
    """Возвращает rule_id первого совпадения или None."""
    if len(messages) > _MAX_MESSAGES:
        return "size_messages"
    text = "\n".join(
        (m.content if hasattr(m, "content") else m.get("content", "")) or ""
        for m in messages
    )
    if len(text) > _MAX_CHARS:
        return "size_chars"
    for pat, rid in _ACTIVE:
        if pat.search(text):
            return rid
    return None
