from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status

from ..config import settings

_CHUNK = 1024 * 1024


def save_upload(file: UploadFile, kind: str) -> str:
    """Valida tipo/tamanho e grava em media_dir. Devolve o nome do arquivo salvo."""
    rule = settings.upload_rules.get(kind)
    if rule is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Tipo de mídia inválido. Use VIDEO, DOCUMENTO ou FOTO.")
    max_bytes, extensions = rule
    ext = Path(file.filename or "").suffix.lower()
    if ext not in extensions:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Formato {ext or '(sem extensão)'} não aceito para {kind}. Aceitos: {', '.join(sorted(extensions))}.",
        )
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    dest = settings.media_dir / name
    written = 0
    try:
        with dest.open("wb") as out:
            while chunk := file.file.read(_CHUNK):
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status.HTTP_413_CONTENT_TOO_LARGE,
                        f"Arquivo maior que o limite de {max_bytes // (1024 * 1024)} MB.",
                    )
                out.write(chunk)
    except HTTPException:
        dest.unlink(missing_ok=True)
        raise
    if written == 0:
        dest.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Arquivo vazio.")
    return name


def write_media(data: bytes, ext: str) -> str:
    """Grava bytes gerados pelo servidor (ex.: foto tratada) com nome aleatório."""
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    (settings.media_dir / name).write_bytes(data)
    return name


def delete_media(name: str) -> None:
    # nomes vêm do banco (uuid + extensão), nunca do usuário
    (settings.media_dir / Path(name).name).unlink(missing_ok=True)


def media_url(name: str) -> str:
    return f"/media/{name}"
