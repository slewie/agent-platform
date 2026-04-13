import asyncio
import random
import time
import uuid

from fastapi import FastAPI
from fastapi.responses import StreamingResponse, JSONResponse

from .config import config
from .models import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatCompletionChunk,
    Choice,
    StreamChoice,
    DeltaContent,
    Message,
    Usage,
)
from .generator import generate_response_text, generate_tokens
from .health import router as health_router
from .metrics import metrics_app, REQUEST_COUNT, REQUEST_LATENCY

app = FastAPI(title=f"Mock LLM ({config.instance_name})")
app.include_router(health_router)
app.mount("/metrics", metrics_app)


@app.post("/admin/chaos")
async def admin_chaos(payload: dict):
    if "error_rate" in payload:
        config.error_rate = float(payload["error_rate"])
    if "min_latency_ms" in payload:
        config.min_latency_ms = int(payload["min_latency_ms"])
    if "max_latency_ms" in payload:
        config.max_latency_ms = int(payload["max_latency_ms"])
    return {
        "error_rate": config.error_rate,
        "min_latency_ms": config.min_latency_ms,
        "max_latency_ms": config.max_latency_ms,
    }


def _echo_text(request: ChatCompletionRequest) -> str:
    return " | ".join((m.content or "") for m in request.messages if m.role != "system")


@app.post("/v1/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    start_time = time.time()

    if random.random() < config.error_rate:
        REQUEST_COUNT.labels(
            instance=config.instance_name, model=config.model_name, status_code=500
        ).inc()
        return JSONResponse(
            {"error": {"message": "Ошибка", "type": "server_error"}}, 500
        )

    completion_id = f"chatcmpl-mock-{uuid.uuid4().hex[:8]}"
    created = int(time.time())

    if request.stream:
        return StreamingResponse(
            _stream_tokens(completion_id, created, request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
    else:
        await asyncio.sleep(
            random.uniform(config.min_latency_ms, config.max_latency_ms) / 1000
        )
        answer = _echo_text(request) if config.echo else generate_response_text(config.response_tokens)
        REQUEST_COUNT.labels(
            instance=config.instance_name, model=config.model_name, status_code=200
        ).inc()
        REQUEST_LATENCY.labels(
            instance=config.instance_name, model=config.model_name
        ).observe(time.time() - start_time)

        prompt_tokens = sum(len(m.content.split()) for m in request.messages)
        total_tokens = prompt_tokens + config.response_tokens
        return ChatCompletionResponse(
            id=completion_id,
            created=created,
            model=config.model_name,
            choices=[
                Choice(
                    index=0,
                    message=Message(role="assistant", content=answer),
                    finish_reason="stop",
                )
            ],
            usage=Usage(
                prompt_tokens=prompt_tokens,
                completion_tokens=config.response_tokens,
                total_tokens=total_tokens,
            ),
        )


async def _stream_tokens(
    completion_id: str, created: int, request: ChatCompletionRequest
):
    tokens = generate_tokens(config.response_tokens)

    chunk = ChatCompletionChunk(
        id=completion_id,
        created=created,
        choices=[StreamChoice(index=0, delta=DeltaContent(role="assistant"))],
        model=config.model_name,
    )
    yield f"data: {chunk.model_dump_json()}\n\n"

    for i, token in enumerate(tokens):
        await asyncio.sleep(config.token_delay_ms / 1000)
        if i == len(tokens) - 1:
            chunk = ChatCompletionChunk(
                id=completion_id,
                created=created,
                choices=[
                    StreamChoice(
                        index=0,
                        delta=DeltaContent(content=token),
                        finish_reason="stop",
                    )
                ],
                model=config.model_name,
            )
        else:
            chunk = ChatCompletionChunk(
                id=completion_id,
                created=created,
                choices=[StreamChoice(index=0, delta=DeltaContent(content=token))],
                model=config.model_name,
            )
        yield f"data: {chunk.model_dump_json()}\n\n"

    yield "data: [DONE]\n\n"
