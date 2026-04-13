import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .balancer import SmartBalancer
from .providers import forward_request, http_client
from .streaming import create_streaming_response
from .models import ChatCompletionRequest
from .metrics import (
    REQUEST_COUNT,
    REQUEST_LATENCY,
    TTFT,
    TPOT,
    INPUT_TOKENS,
    OUTPUT_TOKENS,
    COST_USD,
    GUARDRAIL_HITS,
)
from .health_tracker import tracker
from .tokens import count_prompt_tokens, parse_usage, StreamTokenCounter
from .pricing import compute_cost
from .tracing import llm_span
from . import guardrails

router = APIRouter()
balancer: SmartBalancer = None


def set_balancer(b: SmartBalancer) -> None:
    global balancer
    balancer = b


MAX_RETRIES = 2


@router.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest, http_req: Request):
    principal = getattr(http_req.state, "principal", None)
    principal_id = principal.id if principal else "anonymous"

    # input guardrails
    rule = guardrails.check_input(request.messages)
    if rule:
        GUARDRAIL_HITS.labels(rule_id=rule, action="block", direction="in").inc()
        return _error_response(
            400,
            f"guardrail blocked: {rule}",
            extra={"rule_id": rule},
        )

    body = request.model_dump(exclude_none=True)
    model = request.model
    last_error = None
    tried = set()

    for attempt in range(MAX_RETRIES + 1):
        provider = balancer.select(model)
        if provider is None:
            if last_error:
                return _error_response(502, f"all providers failed: {last_error}")
            return _error_response(404, f"Model '{model}' not found")
        if provider.name in tried:
            remaining = [
                p
                for p in balancer.candidates(model)
                if p.name not in tried and tracker.is_available(p.name)
            ]
            if not remaining:
                break
            provider = remaining[0]
        tried.add(provider.name)

        try:
            if request.stream:
                return await _handle_stream(
                    model, provider, body, request, principal_id
                )
            return await _handle_nonstream(model, provider, body, request, principal_id)
        except _ProviderFailure as pf:
            last_error = str(pf)
            tracker.record_failure(provider.name)
            REQUEST_COUNT.labels(
                model=model, provider=provider.name, status_code=pf.status_code
            ).inc()
            continue

    return _error_response(502, f"all providers failed: {last_error}")


async def _handle_nonstream(model, provider, body, request, principal_id):
    t0 = time.monotonic()
    input_tokens_est = count_prompt_tokens(body.get("messages") or [])

    with llm_span(model, provider.name, stream=False) as span:
        span.set_tag("input_tokens_est", input_tokens_est)
        span.set_tag("principal_id", principal_id)
        try:
            resp = await forward_request(provider, body)
        except Exception as e:
            raise _ProviderFailure(502, f"{type(e).__name__}: {e}") from e

        duration = time.monotonic() - t0

        if resp.status_code >= 500:
            raise _ProviderFailure(resp.status_code, f"upstream {resp.status_code}")

        try:
            data = resp.json()
        except Exception:
            data = {}

        in_tok, out_tok = parse_usage(data)
        if in_tok == 0:
            in_tok = input_tokens_est
        cost = compute_cost(provider, in_tok, out_tok)

        tracker.record_success(provider.name, duration)

        REQUEST_COUNT.labels(
            model=model, provider=provider.name, status_code=resp.status_code
        ).inc()
        REQUEST_LATENCY.labels(model=model, provider=provider.name).observe(duration)
        INPUT_TOKENS.labels(model=model, provider=provider.name).inc(in_tok)
        OUTPUT_TOKENS.labels(model=model, provider=provider.name).inc(out_tok)
        COST_USD.labels(model=model, provider=provider.name).inc(cost)

        span.log_metrics(
            {
                "latency_s": duration,
                "input_tokens": in_tok,
                "output_tokens": out_tok,
                "cost_usd": cost,
            }
        )

        response = JSONResponse(content=data, status_code=resp.status_code)
        response.headers["X-Provider-Name"] = provider.name
        response.headers["X-Input-Tokens"] = str(in_tok)
        response.headers["X-Output-Tokens"] = str(out_tok)
        response.headers["X-Cost-USD"] = f"{cost:.6f}"
        return response


async def _handle_stream(model, provider, body, request, principal_id):
    t0 = time.monotonic()
    input_tokens_est = count_prompt_tokens(body.get("messages") or [])
    counter = StreamTokenCounter()
    first_token_ts: list[float] = []
    headers = {
        "Content-Type": "application/json",
        **({"Authorization": f"Bearer {provider.api_key}"} if provider.api_key else {}),
    }

    import httpx

    timeout = httpx.Timeout(
        connect=5.0, read=provider.timeout_s or 120.0, write=5.0, pool=5.0
    )

    async def relay():
        nonlocal first_token_ts
        try:
            async with http_client.stream(
                "POST", provider.url, json=body, headers=headers, timeout=timeout
            ) as upstream:
                if upstream.status_code >= 500:
                    tracker.record_failure(provider.name)
                    REQUEST_COUNT.labels(
                        model=model,
                        provider=provider.name,
                        status_code=upstream.status_code,
                    ).inc()
                    return
                async for line in upstream.aiter_lines():
                    if not line.strip():
                        continue
                    if not first_token_ts:
                        ttft = time.monotonic() - t0
                        first_token_ts.append(ttft)
                        TTFT.labels(model=model, provider=provider.name).observe(ttft)
                        span.log_metric("ttft_s", ttft)
                    counter.feed(line)
                    yield f"{line}\n\n"
        finally:
            total = time.monotonic() - t0
            out_tok = counter.final_completion_tokens()
            in_tok = counter.prompt_tokens_final or input_tokens_est
            cost = compute_cost(provider, in_tok, out_tok)

            if out_tok > 0 and first_token_ts:
                tpot = max(0.0, (total - first_token_ts[0]) / out_tok)
                TPOT.labels(model=model, provider=provider.name).observe(tpot)
                span.log_metric("tpot_s", tpot)

            REQUEST_COUNT.labels(
                model=model, provider=provider.name, status_code=200
            ).inc()
            REQUEST_LATENCY.labels(model=model, provider=provider.name).observe(total)
            INPUT_TOKENS.labels(model=model, provider=provider.name).inc(in_tok)
            OUTPUT_TOKENS.labels(model=model, provider=provider.name).inc(out_tok)
            COST_USD.labels(model=model, provider=provider.name).inc(cost)
            tracker.record_success(provider.name, total)
            span.log_metrics(
                {
                    "latency_s": total,
                    "input_tokens": in_tok,
                    "output_tokens": out_tok,
                    "cost_usd": cost,
                }
            )

    span_cm = llm_span(model, provider.name, stream=True)
    span = span_cm.__enter__()
    span.set_tag("input_tokens_est", input_tokens_est)
    span.set_tag("principal_id", principal_id)

    async def gen():
        try:
            async for chunk in relay():
                yield chunk
        finally:
            span_cm.__exit__(None, None, None)

    response = create_streaming_response(gen())
    response.headers["X-Provider-Name"] = provider.name
    return response


def _error_response(status: int, msg: str, extra: dict | None = None) -> JSONResponse:
    err = {"message": msg, "type": "proxy_error"}
    if extra:
        err.update(extra)
    return JSONResponse(status_code=status, content={"error": err})


class _ProviderFailure(Exception):
    def __init__(self, status_code: int, msg: str):
        super().__init__(msg)
        self.status_code = status_code
