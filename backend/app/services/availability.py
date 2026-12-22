"""Disponibilidade: quantas unidades de um equipamento estão livres em cada dia."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import engine
from ..models import Booking, ChargeRequest, Equipment

ACTIVE_STATUSES = ("PRE_RESERVADA", "PAGA", "EM_ANDAMENTO")


def expire_stale(db: Session, now: datetime) -> int:
    """Pré-reservas não pagas no prazo viram EXPIRADA e liberam as unidades."""
    result = db.execute(
        update(Booking)
        .where(Booking.status == "PRE_RESERVADA", Booking.expires_at < now)
        .values(status="EXPIRADA")
    )
    # Prorrogação não paga no prazo: os dias guardados voltam a ficar livres.
    db.execute(
        update(ChargeRequest)
        .where(ChargeRequest.kind == "PRORROGACAO", ChargeRequest.status == "PENDENTE", ChargeRequest.expires_at < now)
        .values(status="EXPIRADA")
    )
    db.commit()
    return result.rowcount or 0


def occupying(db: Session, equipment_id: int, today: date, exclude_booking_id: int | None = None) -> list[tuple[int, int, int]]:
    """(início, fim, unidades) em ordinais. Locação em andamento ocupa até max(fim, hoje)."""
    q = select(Booking).where(Booking.equipment_id == equipment_id, Booking.status.in_(ACTIVE_STATUSES))
    if exclude_booking_id is not None:
        q = q.where(Booking.id != exclude_booking_id)
    spans = []
    for b in db.scalars(q):
        end = max(b.end_date, today) if b.status == "EM_ANDAMENTO" else b.end_date
        spans.append((b.start_date.toordinal(), end.toordinal(), b.units))
    # Prorrogação aguardando pagamento guarda os dias seguintes ao fim da locação.
    q = (
        select(Booking.end_date, ChargeRequest.extend_to, Booking.units)
        .join(Booking, ChargeRequest.booking_id == Booking.id)
        .where(Booking.equipment_id == equipment_id, Booking.status == "EM_ANDAMENTO",
               ChargeRequest.kind == "PRORROGACAO", ChargeRequest.status == "PENDENTE")
    )
    if exclude_booking_id is not None:
        q = q.where(Booking.id != exclude_booking_id)
    for end, extend_to, units in db.execute(q):
        first = max(end, today).toordinal() + 1
        if first <= extend_to.toordinal():
            spans.append((first, extend_to.toordinal(), units))
    return spans


def peak_booked(db: Session, equipment_id: int, today: date) -> int:
    """Maior número de unidades ocupadas ao mesmo tempo, de hoje em diante."""
    events: list[tuple[int, int]] = []
    for s, e, units in occupying(db, equipment_id, today):
        if e >= today.toordinal():
            events += [(max(s, today.toordinal()), units), (e + 1, -units)]
    peak = current = 0
    for _, delta in sorted(events):  # no mesmo dia, saídas (negativas) contam antes das entradas
        current += delta
        peak = max(peak, current)
    return peak


def windows_of(eq: Equipment) -> list[tuple[int, int]]:
    return [(w.start_date.toordinal(), w.end_date.toordinal()) for w in eq.windows]


def free_units(db: Session, eq: Equipment, start: date, end: date, today: date) -> list[int]:
    return list(engine.free_units(eq.units, windows_of(eq), occupying(db, eq.id, today), start.toordinal(), end.toordinal()))


def check(db: Session, eq: Equipment, start: date, end: date, units: int, today: date) -> bool:
    return bool(engine.fits(eq.units, windows_of(eq), occupying(db, eq.id, today), start.toordinal(), end.toordinal(), units))
