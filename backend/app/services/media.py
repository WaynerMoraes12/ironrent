"""Arquivos enviados: validação, arquivo temporário para o tratamento e gravação no armazenamento.

O envio chega de dois jeitos: multipart (disco local, app nativo) ou já no Blob em
incoming/{usuário}/... (site, para passar do limite de corpo da Vercel). Nos dois casos vira
um arquivo temporário validado, tratado como sempre, e o recebido é apagado.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import tempfile
import time
import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..storage import UnsafeName, get_storage

_CHUNK = 1024 * 1024
_INCOMING = re.compile(r"^incoming/(\d+)/[0-9a-fA-F-]{32,36}(\.[a-z0-9]{2,5})$")
CONTENT_TYPES = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
    ".heic": "image/heic", ".heif": "image/heif", ".pdf": "application/pdf",
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
}


def _rule(kind: str, filename: str) -> tuple[int, str]:
    rule = settings.upload_rules.get(kind)
    if rule is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Tipo de mídia inválido. Use VIDEO, DOCUMENTO ou FOTO.")
    max_bytes, extensions = rule
    ext = Path(filename or "").suffix.lower()
    if ext not in extensions:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Formato {ext or '(sem extensão)'} não aceito para {kind}. Aceitos: {', '.join(sorted(extensions))}.",
        )
    return max_bytes, ext


def _to_temp(chunks: Iterable[bytes], ext: str, max_bytes: int) -> Path:
    fd, name = tempfile.mkstemp(suffix=ext, prefix="ironrent-")
    path = Path(name)
    written = 0
    try:
        with os.fdopen(fd, "wb") as out:
            for chunk in chunks:
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status.HTTP_413_CONTENT_TOO_LARGE, f"Arquivo maior que o limite de {max_bytes // (1024 * 1024)} MB."
                    )
                out.write(chunk)
        if written == 0:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Arquivo vazio.")
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def _multipart_chunks(file: UploadFile) -> Iterator[bytes]:
    while chunk := file.file.read(_CHUNK):
        yield chunk


@contextmanager
def received(kind: str, user_id: int, file: UploadFile | None, blob_path: str | None) -> Iterator[tuple[Path, str]]:
    """Arquivo enviado (multipart ou incoming/ no Blob), validado, num temporário. Devolve (caminho, nome original)."""
    if file is not None:
        max_bytes, ext = _rule(kind, file.filename or "")
        tmp = _to_temp(_multipart_chunks(file), ext, max_bytes)
        original = file.filename or tmp.name
    elif blob_path:
        tmp, original = _claim(kind, user_id, blob_path)
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Envie o arquivo.")
    try:
        yield tmp, original
    finally:
        tmp.unlink(missing_ok=True)


def _claim(kind: str, user_id: int, blob_path: str) -> tuple[Path, str]:
    """Pega o que o próprio usuário mandou direto ao Blob. Caminho de outra pessoa (ou fora de incoming/) → 403."""
    m = _INCOMING.match(blob_path)
    if m is None or int(m.group(1)) != user_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Este envio não é seu. Envie o arquivo de novo.")
    storage = get_storage()
    try:
        max_bytes, ext = _rule(kind, blob_path)
        chunks = storage.stream(blob_path, private=True)
        if chunks is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Envio não encontrado. Envie o arquivo de novo.")
        try:
            return _to_temp(chunks, ext, max_bytes), blob_path.rsplit("/", 1)[-1]
        finally:
            chunks.close()  # fecha a leitura (no Windows, arquivo aberto não pode ser apagado)
    finally:
        try:
            storage.delete(blob_path, private=True)  # recebido (aceito ou recusado) não fica
        except UnsafeName:
            pass


def store_file(path: Path, private: bool) -> str:
    """Grava um arquivo pronto com nome aleatório. Devolve o nome."""
    ext = path.suffix.lower()
    name = f"{uuid.uuid4().hex}{ext}"
    with path.open("rb") as f:
        get_storage().put(name, f, private=private, content_type=CONTENT_TYPES.get(ext, "application/octet-stream"))
    return name


def write_media(data: bytes, ext: str) -> str:
    """Grava bytes gerados pelo servidor (ex.: foto tratada) com nome aleatório, no público."""
    name = f"{uuid.uuid4().hex}{ext}"
    get_storage().put(name, data, private=False, content_type=CONTENT_TYPES.get(ext, "application/octet-stream"))
    return name


def delete_media(name: str, private: bool = False) -> None:
    # nomes vêm do banco (uuid + extensão), nunca do usuário
    get_storage().delete(Path(name).name, private=private)


def _signature(name: str, exp: int) -> str:
    return hmac.new(settings.secret_key.encode(), f"{name}:{exp}".encode(), hashlib.sha256).hexdigest()


def private_media_url(name: str, now: float | None = None) -> str:
    """Link temporário (1 h) para um arquivo privado; só é gerado para o dono e a moderação."""
    exp = int(now if now is not None else time.time()) + settings.private_link_ttl_s
    return f"/media-private/{name}?exp={exp}&sig={_signature(name, exp)}"


def private_media_stream(name: str, exp: int | None, sig: str | None) -> Iterator[bytes] | None:
    """Conteúdo do arquivo se o link for válido e não tiver expirado; senão None."""
    if exp is None or sig is None or exp < time.time():
        return None
    if not hmac.compare_digest(sig, _signature(name, exp)):
        return None
    try:
        return get_storage().stream(Path(name).name, private=True)
    except UnsafeName:
        return None


def move_legacy_documents(db: Session) -> int:
    """Move para o diretório privado documentos gravados no público por versões antigas (só disco)."""
    from ..models import EquipmentMedia

    if settings.storage != "disk":
        return 0
    moved = 0
    for m in db.scalars(select(EquipmentMedia).where(EquipmentMedia.kind == "DOCUMENTO")):
        src = settings.media_dir / Path(m.path).name
        if src.is_file():
            settings.private_media_dir.mkdir(parents=True, exist_ok=True)
            src.replace(settings.private_media_dir / src.name)
            moved += 1
    return moved


def media_url(name: str) -> str:
    return get_storage().url(name)


INCOMING_MAX_AGE_S = 3600  # envio direto ao Blob não reclamado em 1 h é abandono (ou abuso): apaga


def sweep_incoming(now) -> int:
    """Apaga de incoming/ o que ninguém transformou em anexo. Chamado pelo agendamento."""
    from datetime import timedelta

    storage = get_storage()
    limit = now - timedelta(seconds=INCOMING_MAX_AGE_S)
    gone = 0
    for name, at in storage.list_private("incoming/"):
        if at < limit:
            storage.delete(name, private=True)
            gone += 1
    return gone
