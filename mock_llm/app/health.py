from fastapi import APIRouter
from .config import config

router = APIRouter()


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "instance": config.instance_name,
        "model": config.model_name,
    }
