import time
from fastapi import APIRouter

from .health_tracker import tracker

router = APIRouter()
_start_time = time.time()


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "uptime_seconds": round(time.time() - _start_time, 1),
    }


@router.get("/providers/health")
async def providers_health():
    return tracker.snapshot()
