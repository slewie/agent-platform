from .rules import Rule, scan_credit_cards


class StreamScanner:
    """
    Инкрементальный сканер над накапливающимся plain-text из SSE-чанков.

    Работает по скользящему окну: держит последние WINDOW символов, чтобы ловить совпадения, разорванные между чанками. Возвращает отредактированный кусок текста и флаг попаданий
    """

    WINDOW = 512

    def __init__(self, rules: list[Rule]):
        self._rules = rules
        self._buf = ""
        self.hits: set[str] = set()

    def feed(self, text: str) -> str:
        """
        Принимает очередной кусок текста и возвращает безопасный для отдачи кусок. 
        Остаток длиной WINDOW кладётся во внутренний буфер до следующего вызова или flush().
        """
        window = self._buf + text
        redacted = self._redact(window)
        if len(redacted) <= self.WINDOW:
            self._buf = redacted
            return ""
        safe = redacted[: -self.WINDOW]
        self._buf = redacted[-self.WINDOW :]
        return safe

    def flush(self) -> str:
        redacted = self._redact(self._buf)
        self._buf = ""
        return redacted

    def _redact(self, text: str) -> str:
        out = text
        for r in self._rules:
            if r.pattern.search(out):
                self.hits.add(r.id)
                out = r.pattern.sub(r.redact_with, out)
        cards = scan_credit_cards(out)
        if cards:
            self.hits.add("sec_credit_card")
            for start, end, _ in reversed(cards):
                out = out[:start] + "[REDACTED:sec_credit_card]" + out[end:]
        return out
