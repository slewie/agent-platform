import threading

from .config import ProviderConfig, ModelConfig
from .strategies import Strategy, build as build_strategy


class SmartBalancer:
    def __init__(self, models: dict[str, ModelConfig], strategy_name: str = "health"):
        self._models = dict(models)
        self._lock = threading.RLock()
        self._strategy: Strategy = build_strategy(strategy_name)
        self._strategy_name = strategy_name

    def select(self, model: str) -> ProviderConfig | None:
        with self._lock:
            mc = self._models.get(model)
            if mc is None or not mc.providers:
                return None
            return self._strategy.pick(model, list(mc.providers))

    def candidates(self, model: str) -> list[ProviderConfig]:
        with self._lock:
            mc = self._models.get(model)
            return list(mc.providers) if mc else []

    def models(self) -> list[str]:
        with self._lock:
            return list(self._models.keys())

    def all_providers(self) -> list[ProviderConfig]:
        seen = {}
        with self._lock:
            for mc in self._models.values():
                for p in mc.providers:
                    seen[p.name] = p
        return list(seen.values())

    def add_provider(self, model: str, provider: ProviderConfig) -> None:
        with self._lock:
            mc = self._models.get(model)
            if mc is None:
                mc = ModelConfig(providers=[])
                self._models[model] = mc
            mc.providers = [p for p in mc.providers if p.name != provider.name]
            mc.providers.append(provider)

    def remove_provider(self, name: str) -> bool:
        removed = False
        with self._lock:
            for mc in self._models.values():
                before = len(mc.providers)
                mc.providers = [p for p in mc.providers if p.name != name]
                if len(mc.providers) < before:
                    removed = True
        return removed

    def set_strategy(self, name: str) -> None:
        with self._lock:
            self._strategy = build_strategy(name)
            self._strategy_name = name

    @property
    def strategy_name(self) -> str:
        return self._strategy_name


WeightedRoundRobin = SmartBalancer
