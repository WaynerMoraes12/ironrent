"""Dinheiro que sai da plataforma por PIX: saque do locador e multa paga ao cliente."""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import mail
from ..config import settings
from ..locks import user_lock
from ..models import Payout, User
from ..payments import get_provider
from ..text import money

WAITING_KEY = "AGUARDANDO_CHAVE"


def withdrawn_cents(db: Session, user_id: int) -> int:
    """Saques que saíram ou estão saindo (os que falharam voltam ao saldo)."""
    return int(db.scalar(
        select(func.coalesce(func.sum(Payout.amount_cents), 0))
        .where(Payout.user_id == user_id, Payout.kind == "SAQUE", Payout.status != "FALHOU")
    ))


def _send(db: Session, p: Payout, now: datetime) -> None:
    """Pede o PIX ao provedor. Sem chave PIX, fica aguardando a pessoa cadastrar uma."""
    user = db.get(User, p.user_id)
    assert user is not None
    if not user.pix_key or not user.pix_key_type:
        p.status = WAITING_KEY
        return
    p.pix_key, p.pix_key_type = user.pix_key, user.pix_key_type
    db.flush()  # p.id entra na referência da transferência
    t = get_provider().transfer(
        amount_cents=p.amount_cents, pix_key=p.pix_key, pix_key_type=p.pix_key_type, ref=f"payout:{p.id}",
        description="Saque IronRent" if p.kind == "SAQUE" else "Multa por cancelamento (IronRent)",
    )
    p.transfer_id = t.id or None
    p.status = t.status
    p.fail_reason = t.message or None if t.status == "FALHOU" else None
    if t.status == "CONCLUIDO":
        p.done_at = now


def request_withdrawal(db: Session, user: User, amount_cents: int, now: datetime) -> Payout:
    from . import ledger  # import local: ledger usa withdrawn_cents

    if amount_cents < settings.min_withdrawal_cents:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"O saque mínimo é {money(settings.min_withdrawal_cents)}.")
    if not user.pix_key:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cadastre sua chave PIX em Minha conta para sacar.")
    with user_lock(db, user.id):  # dois pedidos ao mesmo tempo não sacam o mesmo saldo
        available = ledger.balance(db, user.id)["available_cents"]
        if amount_cents > available:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Saldo disponível para saque: {money(max(0, available))}.")
        p = Payout(user_id=user.id, kind="SAQUE", amount_cents=amount_cents, created_at=now)
        db.add(p)
        _send(db, p, now)
        db.commit()
    if p.status == "FALHOU":
        _notify_failed(p, user)
    return p


def pay_compensation(db: Session, customer_id: int, booking_id: int, amount_cents: int, now: datetime) -> Payout:
    """Multa do locador que chega ao cliente. Sem chave PIX, espera e avisa o cliente."""
    p = Payout(user_id=customer_id, booking_id=booking_id, kind="MULTA", amount_cents=amount_cents, created_at=now)
    db.add(p)
    _send(db, p, now)
    if p.status == WAITING_KEY:
        user = db.get(User, customer_id)
        assert user is not None
        mail.send(
            user.email, "Você tem um valor a receber no IronRent",
            f"Olá, {user.name}.\n\nO locador cancelou sua locação paga e você tem {money(amount_cents)} de multa a "
            f"receber. Para receber por PIX, cadastre sua chave PIX em Minha conta:\n{mail.link('/conta')}",
        )
    return p


def retry_waiting(db: Session, user: User, now: datetime) -> None:
    """Chave PIX nova ou corrigida: manda o que estava esperando (multas sem chave ou que falharam)."""
    retry = (WAITING_KEY, "FALHOU")
    with user_lock(db, user.id):
        ids = list(db.scalars(select(Payout.id).where(
            Payout.user_id == user.id, Payout.kind == "MULTA", Payout.status.in_(retry)
        )))
        for pid in ids:
            # Reserva a linha antes de pedir o PIX: outra requisição que chegue agora não manda de novo.
            claimed = db.execute(
                update(Payout).where(Payout.id == pid, Payout.status.in_(retry)).values(status="PENDENTE")
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed:
                p = db.get(Payout, pid, populate_existing=True)
                assert p is not None
                _send(db, p, now)
        db.commit()


def _notify_failed(p: Payout, user: User) -> None:
    what = "Seu saque" if p.kind == "SAQUE" else "O pagamento da multa"
    mail.send(
        user.email, f"{what} não foi concluído",
        f"Olá, {user.name}.\n\n{what} de {money(p.amount_cents)} não foi concluído"
        f"{': ' + p.fail_reason if p.fail_reason else '.'}\n\nConfira sua chave PIX em Minha conta e tente de novo:\n"
        f"{mail.link('/conta')}" + ("\n\nO valor voltou para o seu saldo." if p.kind == "SAQUE" else ""),
    )


def _find(db: Session, transfer: dict) -> Payout | None:
    ref = str(transfer.get("externalReference") or "")
    if ref.startswith("payout:") and ref[7:].isdigit():
        p = db.get(Payout, int(ref[7:]))
        if p is not None and (p.transfer_id is None or p.transfer_id == transfer.get("id")):
            return p
    return None


def on_transfer_event(db: Session, event: str, transfer: dict, now: datetime) -> None:
    p = _find(db, transfer)
    if p is None or p.status == "CONCLUIDO" or (p.status == "FALHOU" and event != "TRANSFER_DONE"):
        return  # desconhecida ou já resolvida (eventos podem chegar fora de ordem); se saiu, saiu
    p.transfer_id = p.transfer_id or transfer.get("id")
    if event == "TRANSFER_DONE":
        p.status, p.done_at = "CONCLUIDO", now
    elif event in ("TRANSFER_FAILED", "TRANSFER_CANCELLED"):
        p.status, p.fail_reason = "FALHOU", (transfer.get("failReason") or None)
    else:
        return
    db.commit()
    if p.status == "FALHOU":
        user = db.get(User, p.user_id)
        assert user is not None
        _notify_failed(p, user)


def validate_transfer(db: Session, transfer: dict) -> bool:
    """Webhook de validação de saque: só aprova transferência que nós pedimos, no valor pedido."""
    p = _find(db, transfer)
    if p is None or p.status != "PENDENTE":
        return False
    try:
        value_cents = round(float(transfer.get("value")) * 100)
    except (TypeError, ValueError):
        return False
    if value_cents != p.amount_cents:
        return False
    if p.transfer_id is None:  # pedido sem resposta: guarda o id que o Asaas deu
        p.transfer_id = transfer.get("id")
        db.commit()
    return True
