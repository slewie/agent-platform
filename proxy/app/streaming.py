from fastapi.responses import StreamingResponse


def create_streaming_response(upstream_lines) -> StreamingResponse:
    """Оборачивает async-генератор sse-строк в StreamingResponse"""
    return StreamingResponse(
        upstream_lines,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
