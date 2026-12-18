from fastapi import APIRouter

from ..engine import ENGINE_NAME

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    return {"status": "ok", "engine": ENGINE_NAME}
