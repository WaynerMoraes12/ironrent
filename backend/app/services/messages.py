"""Mensagens da locação. Antes do pagamento, telefone, e-mail e link de WhatsApp ficam escondidos,
para o negócio não ser fechado por fora (sem a proteção do pagamento retido e do laudo)."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from .. import mail
from ..models import Booking, BookingMessage, Equipment, User
from ..timeutil import today_br
from .contacts import HIDDEN, mask_contacts, mask_split  # noqa: F401 - HIDDEN reexportado
from .reviews import public_name

# Pago (ou depois): os dois lados podem trocar contato.
PAID = ("PAGA", "EM_ANDAMENTO", "DEVOLVIDA", "EM_DISPUTA", "CONCLUIDA")
CLOSE_AFTER_DAYS = 30
SPLIT_WINDOW = timedelta(minutes=15)  # número dividido: só junta com a mensagem anterior recente de quem escreve


def contacts_open(b: Booking) -> bool:
    return b.status in PAID


def _role(b: Booking, user: User) -> str:
    if b.customer_id == user.id:
        return "customer"
    if b.equipment.owner_id == user.id:
        return "owner"
    return "admin" if user.is_admin else "none"


def _closed(b: Booking, now: datetime) -> bool:
    if b.status == "EXPIRADA":
        return True
    if b.status in ("CANCELADA", "CONCLUIDA"):
        last = max(b.end_date, b.returned_date or b.end_date)
        return today_br(now) > last + timedelta(days=CLOSE_AFTER_DAYS)
    return False


def thread(db: Session, b: Booking, user: User, now: datetime) -> list[BookingMessage]:
    role = _role(b, user)
    if role == "none":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Você não participa desta locação.")
    if role != "admin":  # a moderação lê sem marcar como lida
        db.execute(
            update(BookingMessage)
            .where(BookingMessage.booking_id == b.id, BookingMessage.sender_id != user.id, BookingMessage.read_at.is_(None))
            .values(read_at=now)
        )
        db.commit()
    return list(db.scalars(select(BookingMessage).where(BookingMessage.booking_id == b.id).order_by(BookingMessage.id)))


def send(db: Session, b: Booking, user: User, body: str, now: datetime) -> BookingMessage:
    role = _role(b, user)
    if role not in ("customer", "owner"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o cliente e o locador escrevem nesta conversa.")
    if _closed(b, now):
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta conversa foi encerrada.")
    text = body.strip()
    masked = False
    if not contacts_open(b):
        text, masked = mask_contacts(text)
        previous = db.scalar(
            select(BookingMessage.body).where(
                BookingMessage.booking_id == b.id, BookingMessage.sender_id == user.id,
                BookingMessage.created_at >= now - SPLIT_WINDOW,
            ).order_by(BookingMessage.id.desc()).limit(1)
        )
        if previous:  # metade do número na mensagem anterior, o resto nesta
            text, split = mask_split(previous, text)
            masked = masked or split
    recipient = b.customer if role == "owner" else b.equipment.owner
    waiting = db.scalar(
        select(func.count(BookingMessage.id)).where(
            BookingMessage.booking_id == b.id, BookingMessage.sender_id == user.id, BookingMessage.read_at.is_(None)
        )
    )
    msg = BookingMessage(booking_id=b.id, sender_id=user.id, body=text, masked=masked, created_at=now)
    db.add(msg)
    db.commit()
    db.refresh(msg)
    if not waiting:  # um aviso por leva: as próximas esperam a pessoa ler
        mail.send(
            recipient.email,
            f"Nova mensagem sobre a locação de {b.equipment.name}",
            f"Olá, {recipient.name}.\n\n{public_name(user.name)} escreveu:\n\n“{text}”\n\n"
            f"Responda pelo site: {mail.link(f'/booking/{b.id}')}",
        )
    return msg


def unread(db: Session, user: User) -> list[tuple[int, int]]:
    rows = db.execute(
        select(BookingMessage.booking_id, func.count(BookingMessage.id))
        .join(Booking, Booking.id == BookingMessage.booking_id)
        .join(Equipment, Equipment.id == Booking.equipment_id)
        .where(
            or_(Booking.customer_id == user.id, Equipment.owner_id == user.id),
            BookingMessage.sender_id != user.id,
            BookingMessage.read_at.is_(None),
        )
        .group_by(BookingMessage.booking_id)
        .order_by(BookingMessage.booking_id)
    ).all()
    return [(bid, n) for bid, n in rows]
