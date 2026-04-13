import os
import yaml
from dataclasses import dataclass, field


@dataclass
class ProviderConfig:
    name: str
    url: str
    api_key: str
    weight: int = 1
    priority: int = 1
    price_input_per_1k: float = 0.0
    price_output_per_1k: float = 0.0
    timeout_s: float = 60.0
    health_url: str = ""


@dataclass
class ModelConfig:
    providers: list[ProviderConfig] = field(default_factory=list)


def _resolve_key(env_name: str) -> str:
    if not env_name:
        return ""
    return os.getenv(env_name, "")


def load_config(path: str) -> dict[str, ModelConfig]:
    with open(path) as f:
        raw = yaml.safe_load(f) or {}

    out: dict[str, ModelConfig] = {}
    for model_name, model_data in (raw.get("models") or {}).items():
        providers = []
        for p in model_data.get("providers", []):
            providers.append(ProviderConfig(
                name=p["name"],
                url=p["url"],
                api_key=_resolve_key(p.get("api_key_env", "")),
                weight=int(p.get("weight", 1)),
                priority=int(p.get("priority", 1)),
                price_input_per_1k=float(p.get("price_input_per_1k", 0.0)),
                price_output_per_1k=float(p.get("price_output_per_1k", 0.0)),
                timeout_s=float(p.get("timeout_s", 60.0)),
                health_url=p.get("health_url", ""),
            ))
        out[model_name] = ModelConfig(providers=providers)
    return out
