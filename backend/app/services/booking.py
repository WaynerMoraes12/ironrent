"""Regras do ciclo de vida da locação."""

from __future__ import annotations

import threading
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import engine
from ..config import settings
from ..models import Booking, Equipment, User
from ..payments import get_provider
from ..schemas import BookingIn
from ..terms import TERM_VERSION
from ..timeutil import today_br
from . import availability, ledger
from .verification import classify

MAX_RENTAL_DAYS = 365

# Serializa "verificar disponibilidade + gravar" dentro do processo. Em Postgres,
# o SELECT ... FOR UPDATE no equipamento faz o mesmo entre processos.
_booking_lock = threading.Lock()


def _fail(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def transition(db: Session, b: Booking, from_statuses: tuple[str, ...], to_status: str, **values) -> None:
    """Muda o status de forma atômica (UPDATE ... WHERE status IN ...).

    Se outra requisição já mudou o status, nada é alterado e a operação é recusada com 409:
    isso impede cobrar, reembolsar ou repassar duas vezes.
    """
    result = db.execute(
        update(Booking)
        .where(Booking.id == b.id, Booking.status.in_(from_statuses))
        .values(status=to_status, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise _fail(status.HTTP_409_CONFLICT, "O status desta locação mudou. Atualize a página e tente de novo.")
    db.flush()
    db.refresh(b)


def get_visible(db: Session, booking_id: int, user: User) -> Booking:
    b = db.get(Booking, booking_id)
    if b is None:
        raise _fail(status.HTTP_404_NOT_FOUND, "Locação não encontrada.")
    if not (user.is_admin or b.customer_id == user.id or b.equipment.owner_id == user.id):
        raise _fail(status.HTTP_403_FORBIDDEN, "Você não participa desta locação.")
    return b


def create(db: Session, data: BookingIn, customer: User, now: datetime) -> Booking:
    if not data.accept_terms:
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "É preciso aceitar o Termo de Responsabilidade.")
    if data.term_version != TERM_VERSION:
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "O Termo de Responsabilidade foi atualizado. Leia e aceite a versão atual.")

    availability.expire_stale(db, now)
    holds = db.scalar(
        select(func.count()).select_from(Booking).where(Booking.customer_id == customer.id, Booking.status == "PRE_RESERVADA")
    )
    if holds >= settings.max_active_holds_per_customer:
        raise _fail(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Você já tem {holds} pré-reservas aguardando pagamento. Pague ou cancele alguma antes de reservar outra.",
        )

    with _booking_lock:
        eq = db.scalar(select(Equipment).where(Equipment.id == data.equipment_id).with_for_update())
        if eq is None or eq.status != "APROVADO":
            raise _fail(status.HTTP_404_NOT_FOUND, "Equipamento não encontrado.")
        if eq.owner_id == customer.id:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Você não pode alugar o próprio equipamento.")

        today = today_br(now)
        if data.end_date < data.start_date:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data de devolução deve ser igual ou posterior à de retirada.")
        if data.start_date < today:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data de retirada já passou.")
        days = (data.end_date - data.start_date).days + 1
        if days > MAX_RENTAL_DAYS:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Locações de até {MAX_RENTAL_DAYS} dias.")
        if data.units > eq.units:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Este anúncio tem {eq.units} unidade(s).")

        windows = availability.windows_of(eq)
        s, e = data.start_date.toordinal(), data.end_date.toordinal()
        if not engine.fits(eq.units, windows, [], s, e, data.units):
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "O período escolhido está fora das datas disponibilizadas pelo locador.")
        if not availability.check(db, eq, data.start_date, data.end_date, data.units, today):
            raise _fail(status.HTTP_409_CONFLICT, "Não há unidades livres em todo o período. Veja o calendário e escolha outras datas.")

        size, fee_bps = classify(eq.declared_value_cents)
        subtotal, fee, payout = engine.quote(eq.daily_rate_cents, days, data.units, fee_bps)
        b = Booking(
            equipment_id=eq.id, customer_id=customer.id, start_date=data.start_date, end_date=data.end_date,
            units=data.units, status="PRE_RESERVADA", daily_rate_cents=eq.daily_rate_cents,
            declared_value_cents=eq.declared_value_cents, size_class=size, fee_bps=fee_bps,
            subtotal_cents=subtotal, fee_cents=fee, payout_cents=payout, term_version=TERM_VERSION,
            term_accepted_at=now, expires_at=now + timedelta(minutes=settings.pre_reservation_minutes),
        )
        db.add(b)
        db.commit()
        db.refresh(b)
        return b


def pay(db: Session, b: Booking, user: User, method: str, card_number: str | None, now: datetime) -> Booking:
    if b.customer_id != user.id:
        raise _fail(status.HTTP_403_FORBIDDEN, "Somente o cliente paga a locação.")
    if b.status == "PRE_RESERVADA" and b.expires_at is not None and b.expires_at < now:
        b.status = "EXPIRADA"
        db.commit()
    if b.status == "EXPIRADA":
        raise _fail(status.HTTP_410_GONE, "A pré-reserva expirou. Faça uma nova reserva.")
    if b.status != "PRE_RESERVADA":
        raise _fail(status.HTTP_409_CONFLICT, "Esta locação não está aguardando pagamento.")
    if method == "CARTAO" and not (card_number or "").strip():
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe o número do cartão.")

    transition(db, b, ("PRE_RESERVADA",), "PAGA", expires_at=None)  # reserva o direito de cobrar uma única vez
    result = get_provider().charge(b.subtotal_cents, method, card_number)  # type: ignore[arg-type]
    if not result.ok:
        db.rollback()  # volta para PRE_RESERVADA
        raise _fail(status.HTTP_402_PAYMENT_REQUIRED, result.message)
    b.payment_id = result.id
    ledger.record_rental_charge(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
    db.commit()
    return b


def cancel(db: Session, b: Booking, user: User, now: datetime) -> Booking:
    today = today_br(now)
    is_customer = b.customer_id == user.id
    is_owner = b.equipment.owner_id == user.id
    if is_customer:
        allowed = b.status == "PRE_RESERVADA" or (b.status == "PAGA" and today < b.start_date)
        who = "CLIENTE"
    elif is_owner:
        allowed = b.status in ("PRE_RESERVADA", "PAGA")
        who = "LOCADOR"
    else:
        raise _fail(status.HTTP_403_FORBIDDEN, "Você não participa desta locação.")
    if not allowed:
        raise _fail(status.HTTP_409_CONFLICT, "Esta locação não pode mais ser cancelada.")

    was_paid = b.status == "PAGA"
    transition(db, b, (b.status,), "CANCELADA", cancelled_by=who, expires_at=None)
    if was_paid:
        get_provider().refund(b.payment_id or "", b.subtotal_cents)
        ledger.record_refund(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
    db.commit()
    return b
