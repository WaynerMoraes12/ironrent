"""Webhooks do Asaas.

- /webhooks/asaas: pagamentos e transferências. Autenticado pelo cabeçalho
  `asaas-access-token` (o token configurado no painel). Entrega "pelo menos uma vez":
  cada evento é processado uma única vez pelo seu id.
- /webhooks/asaas/transfer-validation: o Asaas pergunta antes de cada transferência sair;
  só aprovamos as que nós mesmos pedimos, no valor pedido.
"""

from __future__ import annotations

import hmac
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import get_db, get_now
from ..models import Booking, ChargeRequest, WebhookEvent
from ..services import booking as booking_svc
from ..services import payouts

router = APIRouter(prefix="/webhooks", tags=["webhooks"])
log = logging.getLogger("ironrent.webhooks")

PAID_EVENTS = ("PAYMENT_CONFIRMED", "PAYMENT_RECEIVED")


def _authenticate(token: str | None) -> None:
    expected = settings.asaas_webhook_token
    if not expected or not token or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Token do webhook inválido.")


def _ref(value: object) -> tuple[str, int] | None:
    kind, _, raw = str(value or "").partition(":")
    return (kind, int(raw)) if kind in ("booking", "charge") and raw.isdigit() else None


@router.post("/asaas")
async def asaas_event(
    request: Request, asaas_access_token: str | None = Header(default=None),
    db: Session = Depends(get_db), now: datetime = Depends(get_now),
):
    _authenticate(asaas_access_token)
    try:
        body = await request.json()
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON inválido.") from exc
    event_id, event = str(body.get("id") or ""), str(body.get("event") or "")
    if not event_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Evento sem id.")
    if db.get(WebhookEvent, event_id) is not None:
        return {"ok": True, "repetido": True}

    if event in PAID_EVENTS:
        payment = body.get("payment") or {}
        ref = _ref(payment.get("externalReference"))
        if ref and ref[0] == "booking":
            b = db.get(Booking, ref[1])
            if b is not None and b.payment_id in (None, payment.get("id")):
                booking_svc.on_booking_paid(db, b, str(payment.get("id")), now)
            elif b is not None and payment.get("id"):
                booking_svc.on_stray_payment(db, b, str(payment.get("id")))
        elif ref and ref[0] == "charge":
            cr = db.get(ChargeRequest, ref[1])
            if cr is not None and cr.payment_id == payment.get("id"):
                booking_svc.on_charge_paid(db, cr, now)
    elif event.startswith("TRANSFER_"):
        payouts.on_transfer_event(db, event, body.get("transfer") or {}, now)
    else:
        log.info("evento do Asaas ignorado: %s", event)

    db.add(WebhookEvent(id=event_id[:80], event=event[:60], received_at=now))
    try:
        db.commit()
    except IntegrityError:  # o mesmo evento chegou em paralelo e já foi registrado
        db.rollback()
    payouts.dispatch_queued(db, now)  # cobrança paga pode ter liberado multa ao cliente
    return {"ok": True}


@router.post("/asaas/transfer-validation")
async def asaas_transfer_validation(
    request: Request, asaas_access_token: str | None = Header(default=None), db: Session = Depends(get_db),
):
    _authenticate(asaas_access_token)
    try:
        body = await request.json()
    except ValueError:
        return {"status": "REFUSED", "refuseReason": "Requisição inválida."}
    if body.get("type") == "TRANSFER" and payouts.validate_transfer(db, body.get("transfer") or {}):
        return {"status": "APPROVED"}
    return {"status": "REFUSED", "refuseReason": "Transferência não reconhecida pelo IronRent."}
