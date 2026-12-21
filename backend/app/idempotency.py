"""Idempotency-Key: o mesmo pedido, repetido, não reserva, cobra nem saca duas vezes.

Caso real: o cliente toca em "Pagar" no 3G da obra, a resposta não chega, ele toca de novo (ou o
app repete sozinho). Com o cabeçalho ``Idempotency-Key``, a segunda chamada recebe a resposta da
primeira, marcada com ``Idempotent-Replayed: true``.

Regras (as mesmas do Stripe):
- a chave vale por usuário, por 24 h;
- a mesma chave com outro corpo ou outra rota é recusada (422);
- enquanto o primeiro pedido roda, um igual recebe 409;
- pedido recusado (4xx) ou que quebrou sem gravar nada não guarda resposta: a chave pode ser
  usada de novo;
- pedido que gravou algo e depois quebrou (o saque ficou registrado, o PIX deu erro) guarda o
  erro: repetir não executa de novo, e a resposta pede para conferir antes de tentar outra vez.

A chave é reservada (INSERT com UNIQUE) antes de executar, então dois pedidos iguais em paralelo
não executam os dois, nem entre instâncias da API.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .models import IdempotencyKey, User

TTL = timedelta(hours=24)
MAX_LEN = 80
REPLAYED = "Idempotent-Replayed"
STALE = timedelta(minutes=2)  # chave sem resposta há mais que isso: o processo caiu no meio
UNKNOWN = "Não deu para confirmar se o pedido terminou. Confira o extrato e suas locações antes de tentar de novo."


def fingerprint(scope: str, payload: object) -> str:
    """HMAC do pedido com o segredo do servidor.

    O corpo do pagamento pode trazer número de cartão; um SHA-256 simples dele seria revertido por
    força bruta (há poucos números de cartão válidos). Com a chave, o banco sozinho não revela nada.
    """
    if isinstance(payload, BaseModel):
        payload = payload.model_dump(mode="json")
    raw = json.dumps([scope, jsonable_encoder(payload)], sort_keys=True, separators=(",", ":"))
    return hmac.new(settings.secret_key.encode(), raw.encode(), hashlib.sha256).hexdigest()


def run(
    db: Session, user: User, key: str | None, scope: str, payload: object, now: datetime,
    action: Callable[[], object], status_code: int = status.HTTP_200_OK,
):
    """Executa ``action`` uma vez por (usuário, chave). Sem chave, só executa."""
    if key is None:
        return action()
    key = key.strip()
    if not 1 <= len(key) <= MAX_LEN:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Idempotency-Key deve ter de 1 a {MAX_LEN} caracteres.")
    digest = fingerprint(scope, payload)
    user_id = user.id

    # chave vencida e ainda não varrida pela tarefa periódica: vale como nova
    db.execute(delete(IdempotencyKey).where(
        IdempotencyKey.user_id == user_id, IdempotencyKey.key == key, IdempotencyKey.expires_at <= now))
    claim = IdempotencyKey(user_id=user_id, key=key, scope=scope, request_hash=digest, created_at=now, expires_at=now + TTL)
    db.add(claim)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return _replay(db, user_id, key, scope, digest, now)
    claim_id = claim.id

    wrote = False

    def _wrote(_session) -> None:
        nonlocal wrote
        wrote = True

    event.listen(db, "after_commit", _wrote)
    try:
        body = jsonable_encoder(action())
    except BaseException as exc:
        db.rollback()
        refused = isinstance(exc, HTTPException) and exc.status_code < 500
        if refused or not wrote:  # recusa de regra, ou nada gravado: a chave volta a ficar livre
            db.execute(delete(IdempotencyKey).where(IdempotencyKey.id == claim_id))
            db.commit()
            raise
        # Algo já foi gravado: repetir o pedido poderia sacar ou cobrar de novo. Guarda o erro.
        if isinstance(exc, HTTPException):
            status_code, body = exc.status_code, {"detail": exc.detail}
        else:
            status_code, body = status.HTTP_500_INTERNAL_SERVER_ERROR, {"detail": UNKNOWN}
        _store(db, claim_id, status_code, body)
        raise
    finally:
        event.remove(db, "after_commit", _wrote)
    _store(db, claim_id, status_code, body)
    return JSONResponse(body, status_code=status_code)


def _store(db: Session, claim_id: int, status_code: int, body: object) -> None:
    db.execute(
        update(IdempotencyKey).where(IdempotencyKey.id == claim_id)
        .values(response_status=status_code, response_body=json.dumps(body))
    )
    db.commit()


def _replay(db: Session, user_id: int, key: str, scope: str, digest: str, now: datetime) -> JSONResponse:
    row = db.scalar(select(IdempotencyKey).where(IdempotencyKey.user_id == user_id, IdempotencyKey.key == key))
    if row is None:  # apagada entre o INSERT e a leitura (o primeiro pedido falhou): tente de novo
        raise HTTPException(status.HTTP_409_CONFLICT, "Pedido anterior com esta chave falhou. Tente de novo.")
    if row.scope != scope or row.request_hash != digest:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Esta Idempotency-Key já foi usada em outro pedido.")
    if row.response_status is None:
        stale = db.scalar(select(func.count()).where(IdempotencyKey.id == row.id, IdempotencyKey.created_at <= now - STALE))
        if stale:
            raise HTTPException(status.HTTP_409_CONFLICT, UNKNOWN)
        raise HTTPException(status.HTTP_409_CONFLICT, "Ainda estamos processando o pedido igual a este. Aguarde alguns segundos.")
    return JSONResponse(json.loads(row.response_body or "null"), status_code=row.response_status, headers={REPLAYED: "true"})


def sweep(db: Session, now: datetime) -> int:
    n = db.execute(delete(IdempotencyKey).where(IdempotencyKey.expires_at <= now)).rowcount
    db.commit()
    return n
