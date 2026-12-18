"""Arquivos privados (documentos de posse), servidos só com link assinado e válido."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from ..services.media import private_media_path

router = APIRouter(tags=["mídia"])


@router.get("/media-private/{name}")
def private_file(name: str, exp: int | None = None, sig: str | None = None):
    path = private_media_path(name, exp, sig)
    if path is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Link inválido ou expirado. Abra o documento de novo pelo anúncio.")
    return FileResponse(path, headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})
