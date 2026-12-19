from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError

from .config import settings

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerificationError:
        return False


def create_token(user_id: int, version: int = 0) -> str:
    exp = datetime.now(timezone.utc) + timedelta(hours=settings.token_ttl_hours)
    return jwt.encode({"sub": str(user_id), "v": version, "exp": exp}, settings.secret_key, algorithm="HS256")


def decode_token(token: str) -> tuple[int, int] | None:
    """(id do usuário, versão do token) ou None se inválido."""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        return int(payload["sub"]), int(payload.get("v", 0))
    except (jwt.PyJWTError, KeyError, ValueError, TypeError):
        return None
