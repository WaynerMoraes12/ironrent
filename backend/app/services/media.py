from __future__ import annotations

import hashlib
import hmac
import time
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from fastapi import HTTPException, UploadFile, status

from ..config import settings

_CHUNK = 1024 * 1024


def _dir(private: bool) -> Path:
    return settings.private_media_dir if private else settings.media_dir


def save_upload(file: UploadFile, kind: str, private: bool = False) -> str:
    """Valida tipo/tamanho e grava em media_dir (ou no privado). Devolve o nome do arquivo salvo."""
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
    _dir(private).mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{ext}"
    dest = _dir(private) / name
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


def delete_media(name: str, private: bool = False) -> None:
    # nomes vêm do banco (uuid + extensão), nunca do usuário
    (_dir(private) / Path(name).name).unlink(missing_ok=True)


def _signature(name: str, exp: int) -> str:
    return hmac.new(settings.secret_key.encode(), f"{name}:{exp}".encode(), hashlib.sha256).hexdigest()


def private_media_url(name: str, now: float | None = None) -> str:
    """Link temporário (1 h) para um arquivo privado; só é gerado para o dono e a moderação."""
    exp = int(now if now is not None else time.time()) + settings.private_link_ttl_s
    return f"/media-private/{name}?exp={exp}&sig={_signature(name, exp)}"


def private_media_path(name: str, exp: int | None, sig: str | None) -> Path | None:
    """Caminho do arquivo se o link for válido e não tiver expirado; senão None."""
    if exp is None or sig is None or exp < time.time():
        return None
    if not hmac.compare_digest(sig, _signature(name, exp)):
        return None
    path = settings.private_media_dir / Path(name).name
    return path if path.is_file() else None


def move_legacy_documents(db: Session) -> int:
    """Move para o diretório privado documentos gravados no público por versões antigas."""
    from ..models import EquipmentMedia

    moved = 0
    for m in db.scalars(select(EquipmentMedia).where(EquipmentMedia.kind == "DOCUMENTO")):
        src = settings.media_dir / Path(m.path).name
        if src.is_file():
            settings.private_media_dir.mkdir(parents=True, exist_ok=True)
            src.replace(settings.private_media_dir / src.name)
            moved += 1
    return moved


def media_url(name: str) -> str:
    return f"/media/{name}"
