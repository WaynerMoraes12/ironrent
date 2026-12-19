from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import SessionLocal, utcnow
from .models import User
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def get_now() -> datetime:
    return utcnow()


def _user_from(creds: HTTPAuthorizationCredentials | None, db: Session) -> User | None:
    decoded = decode_token(creds.credentials) if creds else None
    if decoded is None:
        return None
    user = db.get(User, decoded[0])
    # Token emitido antes da última troca de senha não vale mais.
    return user if user is not None and (user.token_version or 0) == decoded[1] else None


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    user = _user_from(creds, db)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada. Entre novamente.")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Acesso restrito à administração.")
    return user


def optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User | None:
    return _user_from(creds, db)
