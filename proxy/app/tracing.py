import os
import logging
from contextlib import contextmanager

log = logging.getLogger(__name__)

_mlflow = None
_enabled = False


def init_otel(app) -> None:
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4318")
    tp = TracerProvider()
    tp.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces"))
    )
    trace.set_tracer_provider(tp)
    FastAPIInstrumentor.instrument_app(app)


def init_mlflow() -> None:
    global _mlflow, _enabled
    uri = os.getenv("MLFLOW_TRACKING_URI", "").strip()
    if not uri:
        log.info("MLflow disabled (MLFLOW_TRACKING_URI not set)")
        return
    try:
        import mlflow

        mlflow.set_tracking_uri(uri)
        exp = os.getenv("MLFLOW_EXPERIMENT", "llm-proxy")
        mlflow.set_experiment(exp)
        _mlflow = mlflow
        _enabled = True
        log.info("MLflow initialised (uri=%s, experiment=%s)", uri, exp)
    except Exception as e:
        log.warning("MLflow init failed: %s", e)


@contextmanager
def llm_span(model: str, provider: str, stream: bool):
    if not _enabled:
        yield _NoopSpan()
        return
    run = _mlflow.start_run(
        run_name=f"llm:{model}:{provider}", nested=_mlflow.active_run() is not None
    )
    try:
        _mlflow.set_tag("kind", "llm")
        _mlflow.set_tag("model", model)
        _mlflow.set_tag("provider", provider)
        _mlflow.set_tag("stream", str(stream))
        yield _Span(_mlflow)
    finally:
        _mlflow.end_run()


@contextmanager
def agent_span(agent_id: str, method: str):
    if not _enabled:
        yield _NoopSpan()
        return
    _mlflow.start_run(run_name=f"agent:{agent_id}")
    try:
        _mlflow.set_tag("kind", "agent")
        _mlflow.set_tag("agent_id", agent_id)
        _mlflow.set_tag("method", method)
        yield _Span(_mlflow)
    finally:
        _mlflow.end_run()


class _NoopSpan:
    def log_metric(self, *a, **kw):
        pass

    def log_metrics(self, *a, **kw):
        pass

    def set_tag(self, *a, **kw):
        pass

    def log_dict(self, *a, **kw):
        pass


class _Span:
    def __init__(self, mlflow):
        self._m = mlflow

    def log_metric(self, key: str, value: float):
        try:
            self._m.log_metric(key, float(value))
        except Exception:
            pass

    def log_metrics(self, d: dict):
        try:
            self._m.log_metrics({k: float(v) for k, v in d.items() if v is not None})
        except Exception:
            pass

    def set_tag(self, k: str, v):
        try:
            self._m.set_tag(k, v)
        except Exception:
            pass

    def log_dict(self, payload: dict, artifact_file: str):
        try:
            self._m.log_dict(payload, artifact_file)
        except Exception:
            pass
