import random
import threading
from typing import Protocol

from .config import ProviderConfig
from .health_tracker import tracker


class Strategy(Protocol):
    def pick(self, model: str, providers: list[ProviderConfig]) -> ProviderConfig | None: ...


class RoundRobin:
    def __init__(self):
        self._counters: dict[str, int] = {}
        self._lock = threading.Lock()

    def pick(self, model, providers):
        if not providers:
            return None
        expanded = []
        for p in providers:
            expanded.extend([p] * max(1, p.weight))
        with self._lock:
            i = self._counters.get(model, 0)
            self._counters[model] = (i + 1) % len(expanded)
        return expanded[i % len(expanded)]


class HealthAware:
    def __init__(self):
        self._rr = RoundRobin()

    def pick(self, model, providers):
        alive = [p for p in providers if tracker.is_available(p.name)]
        if not alive:
            return None
        return self._rr.pick(model, alive)


class LatencyAware:
    def pick(self, model, providers):
        alive = [p for p in providers if tracker.is_available(p.name)]
        if not alive:
            return None
        weights = []
        for p in alive:
            lat = max(0.01, tracker.latency(p.name))
            weights.append(max(0.0, p.priority) / lat)
        s = sum(weights)
        if s <= 0:
            return random.choice(alive)
        r = random.random() * s
        acc = 0.0
        for p, w in zip(alive, weights):
            acc += w
            if r <= acc:
                return p
        return alive[-1]


def build(name: str) -> Strategy:
    name = (name or "").lower()
    if name == "round_robin":
        return RoundRobin()
    if name == "latency":
        return LatencyAware()
    return HealthAware()

