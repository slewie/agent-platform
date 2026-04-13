import time
import threading
from dataclasses import dataclass, field

from .metrics import PROVIDER_HEALTHY, PROVIDER_LATENCY_EWMA, PROVIDER_CIRCUIT_STATE

STATE_CLOSED = 0
STATE_HALF_OPEN = 1
STATE_OPEN = 2

_EWMA_ALPHA = 0.3
_FAIL_THRESHOLD = 3
_COOLDOWN_S = 30.0


@dataclass
class _State:
    latency_ewma: float = 0.5
    consecutive_failures: int = 0
    state: int = STATE_CLOSED
    opened_at: float = 0.0
    lock: threading.Lock = field(default_factory=threading.Lock)


class HealthTracker:
    def __init__(self):
        self._by_name: dict[str, _State] = {}
        self._registry_lock = threading.Lock()

    def _get(self, provider: str) -> _State:
        with self._registry_lock:
            st = self._by_name.get(provider)
            if st is None:
                st = _State()
                self._by_name[provider] = st
                PROVIDER_HEALTHY.labels(provider=provider).set(1)
                PROVIDER_CIRCUIT_STATE.labels(provider=provider).set(STATE_CLOSED)
            return st

    def record_success(self, provider: str, latency: float) -> None:
        st = self._get(provider)
        with st.lock:
            st.latency_ewma = (
                _EWMA_ALPHA * latency + (1 - _EWMA_ALPHA) * st.latency_ewma
            )
            st.consecutive_failures = 0
            if st.state != STATE_CLOSED:
                st.state = STATE_CLOSED
                PROVIDER_CIRCUIT_STATE.labels(provider=provider).set(STATE_CLOSED)
                PROVIDER_HEALTHY.labels(provider=provider).set(1)
            PROVIDER_LATENCY_EWMA.labels(provider=provider).set(st.latency_ewma)

    def record_failure(self, provider: str) -> None:
        st = self._get(provider)
        with st.lock:
            st.consecutive_failures += 1
            if st.consecutive_failures >= _FAIL_THRESHOLD and st.state != STATE_OPEN:
                st.state = STATE_OPEN
                st.opened_at = time.time()
                PROVIDER_CIRCUIT_STATE.labels(provider=provider).set(STATE_OPEN)
                PROVIDER_HEALTHY.labels(provider=provider).set(0)

    def is_available(self, provider: str) -> bool:
        st = self._get(provider)
        with st.lock:
            if st.state == STATE_CLOSED or st.state == STATE_HALF_OPEN:
                return True

            if time.time() - st.opened_at >= _COOLDOWN_S:
                st.state = STATE_HALF_OPEN
                PROVIDER_CIRCUIT_STATE.labels(provider=provider).set(STATE_HALF_OPEN)
                return True
            return False

    def latency(self, provider: str) -> float:
        return self._get(provider).latency_ewma

    def snapshot(self) -> dict:
        out = {}
        with self._registry_lock:
            for name, st in self._by_name.items():
                out[name] = {
                    "state": st.state,
                    "latency_ewma": st.latency_ewma,
                    "consecutive_failures": st.consecutive_failures,
                }
        return out


tracker = HealthTracker()
