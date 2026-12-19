"""Arquivos privados (documentos de posse), servidos só com link assinado e válido."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse

from ..services.media import CONTENT_TYPES, private_media_stream

router = APIRouter(tags=["mídia"])


@router.get("/media-private/{name}")
def private_file(name: str, exp: int | None = None, sig: str | None = None):
    chunks = private_media_stream(name, exp, sig)
    if chunks is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Link inválido ou expirado. Abra o documento de novo pelo anúncio.")
    return StreamingResponse(
        chunks, media_type=CONTENT_TYPES.get(Path(name).suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )
