"""Onde os arquivos ficam: disco (desenvolvimento) ou Vercel Blob (produção).

Público: fotos tratadas e vídeos sem metadados, entregues direto pelo endereço do arquivo.
Privado: documentos de posse e envios recém-chegados (incoming/), só pela API com link assinado.

No Blob, cada loja é pública ou privada desde a criação, então são duas lojas e dois tokens.
O cliente fala com a API REST do Blob do mesmo jeito que o SDK oficial (vercel-blob).
"""

from __future__ import annotations

import re
from collections.abc import Generator, Iterator
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO, Protocol
from urllib.parse import quote

import httpx

from .config import settings

_CHUNK = 1024 * 1024
_SEGMENT = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")


class UnsafeName(ValueError):
    """Nome de arquivo que poderia sair da pasta (.., barra inicial, contrabarra...)."""


def check_name(name: str) -> str:
    parts = name.split("/")
    if not name or not all(_SEGMENT.match(p) and p not in (".", "..") for p in parts):
        raise UnsafeName(name)
    return name


class Storage(Protocol):
    def put(self, name: str, data: bytes | BinaryIO, *, private: bool, content_type: str) -> None: ...
    def get(self, name: str, *, private: bool) -> bytes | None: ...
    def stream(self, name: str, *, private: bool) -> Generator[bytes, None, None] | None: ...
    def delete(self, name: str, *, private: bool) -> None: ...
    def url(self, name: str) -> str: ...
    def list_private(self, prefix: str) -> list[tuple[str, datetime]]: ...


class DiskStorage:
    """Pastas media/ (pública, servida em /media) e media_private/. Lê as pastas da configuração a cada uso."""

    def _path(self, name: str, private: bool) -> Path:
        root = settings.private_media_dir if private else settings.media_dir
        return root / check_name(name)

    def put(self, name: str, data: bytes | BinaryIO, *, private: bool, content_type: str) -> None:
        path = self._path(name, private)
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, bytes | bytearray | memoryview):
            path.write_bytes(data)
            return
        with path.open("wb") as out:
            while chunk := data.read(_CHUNK):
                out.write(chunk)

    def get(self, name: str, *, private: bool) -> bytes | None:
        path = self._path(name, private)
        return path.read_bytes() if path.is_file() else None

    def stream(self, name: str, *, private: bool) -> Iterator[bytes] | None:
        path = self._path(name, private)
        if not path.is_file():
            return None

        def chunks() -> Iterator[bytes]:
            with path.open("rb") as f:
                while chunk := f.read(_CHUNK):
                    yield chunk

        return chunks()

    def delete(self, name: str, *, private: bool) -> None:
        self._path(name, private).unlink(missing_ok=True)

    def url(self, name: str) -> str:
        return f"/media/{check_name(name)}"

    def list_private(self, prefix: str) -> list[tuple[str, datetime]]:
        """Arquivos privados sob o prefixo (ex.: incoming/), com a data de gravação."""
        root = settings.private_media_dir
        base = root / check_name(prefix.rstrip("/"))
        if not base.is_dir():
            return []
        return sorted(
            (p.relative_to(root).as_posix(), datetime.fromtimestamp(p.stat().st_mtime, tz=timezone.utc))
            for p in base.rglob("*") if p.is_file()
        )


class BlobError(RuntimeError):
    pass


def _store_id(token: str) -> str:
    prefix = "vercel_blob_rw_"
    store, sep, secret = token.removeprefix(prefix).partition("_")
    if not token.startswith(prefix) or not sep or not store or not secret:
        raise BlobError("Token do Vercel Blob em formato inválido (esperado vercel_blob_rw_<loja>_...).")
    return store.lower()


class BlobStorage:
    API = "https://vercel.com/api/blob"

    def __init__(self, public_token: str, private_token: str, *, client: httpx.Client | None = None) -> None:
        self._tokens = {False: public_token, True: private_token}
        self._stores = {False: _store_id(public_token), True: _store_id(private_token)}
        self._client = client or httpx.Client(timeout=httpx.Timeout(30, read=300))

    def _headers(self, private: bool) -> dict[str, str]:
        return {"authorization": f"Bearer {self._tokens[private]}", "x-api-version": "12"}

    def _delivery(self, name: str, private: bool) -> str:
        access = "private" if private else "public"
        return f"https://{self._stores[private]}.{access}.blob.vercel-storage.com/{quote(check_name(name), safe='/')}"

    def put(self, name: str, data: bytes | BinaryIO, *, private: bool, content_type: str) -> None:
        headers = self._headers(private) | {
            "x-vercel-blob-access": "private" if private else "public",
            "x-add-random-suffix": "0", "x-allow-overwrite": "0", "x-content-type": content_type,
        }
        if not isinstance(data, bytes | bytearray | memoryview):
            data = iter(lambda: data.read(_CHUNK), b"")  # envia em partes, sem carregar tudo na memória
        r = self._client.put(self.API, params={"pathname": check_name(name)}, headers=headers, content=data)
        if r.status_code >= 400:
            raise BlobError(f"Blob recusou o envio ({r.status_code}): {r.text[:200]}")

    def _open(self, name: str, private: bool) -> httpx.Response | None:
        request = self._client.build_request(
            "GET", self._delivery(name, private), headers=self._headers(private) if private else None
        )
        r = self._client.send(request, stream=True)
        if r.status_code == 404:
            r.close()
            return None
        if r.status_code >= 400:
            r.close()
            raise BlobError(f"Blob recusou a leitura ({r.status_code}).")
        return r

    def get(self, name: str, *, private: bool) -> bytes | None:
        r = self._open(name, private)
        if r is None:
            return None
        try:
            return r.read()
        finally:
            r.close()

    def stream(self, name: str, *, private: bool) -> Iterator[bytes] | None:
        r = self._open(name, private)
        if r is None:
            return None

        def chunks() -> Iterator[bytes]:
            try:
                yield from r.iter_bytes(_CHUNK)
            finally:
                r.close()

        return chunks()

    def delete(self, name: str, *, private: bool) -> None:
        r = self._client.post(f"{self.API}/delete", headers=self._headers(private),
                              json={"urls": [self._delivery(name, private)]})
        if r.status_code >= 400 and r.status_code != 404:
            raise BlobError(f"Blob recusou apagar ({r.status_code}).")

    def url(self, name: str) -> str:
        return self._delivery(name, private=False)

    def list_private(self, prefix: str) -> list[tuple[str, datetime]]:
        """Lista a loja privada sob o prefixo, página por página (GET /api/blob?prefix=&cursor=)."""
        found: list[tuple[str, datetime]] = []
        cursor: str | None = None
        while True:
            params = {"prefix": prefix, "limit": "1000"} | ({"cursor": cursor} if cursor else {})
            r = self._client.get(self.API, params=params, headers=self._headers(True))
            if r.status_code >= 400:
                raise BlobError(f"Blob recusou a listagem ({r.status_code}).")
            body = r.json()
            for b in body.get("blobs", []):
                at = datetime.fromisoformat(b["uploadedAt"].replace("Z", "+00:00"))
                found.append((b["pathname"], at))
            cursor = body.get("cursor")
            if not body.get("hasMore") or not cursor:
                return found


@lru_cache(maxsize=4)
def _blob(public_token: str, private_token: str) -> BlobStorage:
    return BlobStorage(public_token, private_token)


def get_storage() -> Storage:
    if settings.storage == "blob":
        return _blob(settings.blob_public_token, settings.blob_private_token)
    return DiskStorage()
