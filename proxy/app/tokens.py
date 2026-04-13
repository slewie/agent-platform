import json

try:
    import tiktoken

    _enc = tiktoken.get_encoding("cl100k_base")
except Exception:
    _enc = None


def _len(text: str) -> int:
    if _enc is None:
        return max(1, len(text) // 4)
    return len(_enc.encode(text))


def count_prompt_tokens(messages: list) -> int:
    total = 0
    for m in messages:
        if isinstance(m, dict):
            content = m.get("content", "") or ""
            role = m.get("role", "") or ""
        else:
            content = getattr(m, "content", "") or ""
            role = getattr(m, "role", "") or ""
        total += _len(role) + _len(content) + 4
    return total + 2


def parse_usage(response_json: dict) -> tuple[int, int]:
    u = (response_json or {}).get("usage") or {}
    return int(u.get("prompt_tokens", 0)), int(u.get("completion_tokens", 0))


class StreamTokenCounter:
    """Аккумулирует SSE-чанки OpenAI формата, считает выходные токены и ловит usage из финального chunk"""

    def __init__(self):
        self.output_tokens = 0
        self.prompt_tokens_final = 0
        self.completion_tokens_final = 0
        self._text_buf = []

    def feed(self, line: str) -> None:
        line = line.strip()
        if not line or not line.startswith("data:"):
            return
        payload = line[5:].strip()
        if not payload or payload == "[DONE]":
            return
        try:
            obj = json.loads(payload)
        except ValueError:
            return
        if "usage" in obj and obj["usage"]:
            u = obj["usage"]
            self.prompt_tokens_final = int(u.get("prompt_tokens", 0) or 0)
            self.completion_tokens_final = int(u.get("completion_tokens", 0) or 0)
        for ch in obj.get("choices") or []:
            delta = ch.get("delta") or {}
            piece = delta.get("content")
            if piece:
                self._text_buf.append(piece)
                self.output_tokens += 1

    def final_completion_tokens(self) -> int:
        if self.completion_tokens_final:
            return self.completion_tokens_final
        if _enc is not None and self._text_buf:
            return _len("".join(self._text_buf))
        return self.output_tokens
