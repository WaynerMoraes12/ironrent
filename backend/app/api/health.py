from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..deps import get_db
from ..engine import ENGINE_NAME

router = APIRouter(tags=["health"])


@router.get("/health")
def health():
    """Vivo: o processo responde. Não toca no banco (o balanceador chama isto o tempo todo)."""
    return {"status": "ok", "engine": ENGINE_NAME}


@router.get("/health/ready")
def ready(db: Session = Depends(get_db)):
    """Pronto: o banco responde e a versão do esquema é conhecida. 503 tira a instância do tráfego."""
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001 - qualquer falha do banco = não pronto
        return JSONResponse({"status": "not_ready", "database": "erro", "engine": ENGINE_NAME}, status_code=503)
    try:
        revision = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    except Exception:  # noqa: BLE001 - banco criado sem Alembic (testes)
        db.rollback()
        revision = None
    return {"status": "ready", "database": "ok", "engine": ENGINE_NAME, "schema": revision}
