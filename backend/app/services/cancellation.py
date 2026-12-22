"""Política de cancelamento do cliente.

Na locação de máquina pesada, a reserva tira a máquina do mercado: o locador recusa outras obras para
aquelas datas. Por isso, quanto mais perto da retirada o cliente cancela, mais fica com o locador:

- até `cancel_free_days` dias antes (7): devolve tudo;
- até `cancel_late_days` dias antes (2): retém `cancel_mid_bps` (50%);
- mais perto: retém tudo;
- em qualquer caso, nunca mais que `cancel_cap_days` diárias (uma semana), para que cancelar uma
  locação de seis meses não custe três meses.

A retenção existe porque o locador ficaria com a máquina parada. Se outra pessoa alugar as mesmas datas
usando a vaga que o cancelamento abriu, ele não perdeu nada naqueles dias, e o valor retido volta ao
cliente que cancelou, na proporção dos dias e unidades realugados. O repasse da retenção ao locador só
é liberado quando o período da locação cancelada termina.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import engine, mail
from ..config import settings
from ..models import Booking
from ..payments import get_provider
from ..text import money
from ..timeutil import start_of_day_utc, today_br
from . import availability, ledger

log = logging.getLogger(__name__)


def free_until(start: date) -> date:
    """Último dia em que o cliente cancela sem custo."""
    return start - timedelta(days=settings.cancel_free_days)


def half_until(start: date) -> date:
    """Último dia em que o cliente cancela retendo só a parte intermediária."""
    return start - timedelta(days=settings.cancel_late_days)


def fee_for(b: Booking, today: date) -> int:
    """Quanto fica com o locador se o cliente cancelar hoje uma locação paga."""
    days_ahead = (b.start_date - today).days
    if days_ahead >= settings.cancel_free_days:
        return 0
    if days_ahead >= settings.cancel_late_days:
        fee = (b.subtotal_cents * settings.cancel_mid_bps + 5000) // 10000
    else:
        fee = b.subtotal_cents
    days = (b.end_date - b.start_date).days + 1
    cap = engine.quote(b.daily_rate_cents, min(days, settings.cancel_cap_days), b.units, b.fee_bps)[0]
    return min(fee, cap)


def split(b: Booking, cents: int) -> tuple[int, int, int]:
    """(valor, taxa, repasse) de um valor avulso, com o mesmo arredondamento da cotação."""
    return engine.quote(cents, 1, 1, b.fee_bps)


def retain(db: Session, b: Booking, fee: int) -> None:
    """Grava a retenção num cancelamento do cliente: devolve o resto e segura o repasse até o fim do período."""
    b.cancel_fee_cents = fee
    b.cancel_fee_until = start_of_day_utc(b.end_date + timedelta(days=1))
    ledger.record_partial_refund(db, b, *split(b, fee), b.equipment.owner_id)


def give_back_freed_dates(db: Session, new: Booking, now: datetime) -> None:
    """Locação nova paga: se ela ocupou a vaga aberta por cancelamentos com retenção, devolve a esses
    clientes a parte dos dias e unidades realugados. Falha no gateway não desfaz o pagamento da nova
    locação: fica no log e a retenção segue a regra normal."""
    candidates = list(db.scalars(
        select(Booking).where(
            Booking.equipment_id == new.equipment_id, Booking.id != new.id, Booking.status == "CANCELADA",
            Booking.cancel_fee_until.is_not(None), Booking.cancel_fee_cents > Booking.cancel_fee_refunded_cents,
            Booking.start_date <= new.end_date, Booking.end_date >= new.start_date,
        ).order_by(Booking.id)
    ))
    if not candidates:
        return
    eq = new.equipment
    s, e = new.start_date.toordinal(), new.end_date.toordinal()
    # Como estaria a agenda sem os cancelamentos: o que faltar de vaga, a nova locação tirou deles.
    spans = availability.occupying(db, eq.id, today_br(now), exclude_booking_id=new.id)
    spans += [(c.start_date.toordinal(), c.end_date.toordinal(), c.units) for c in candidates]
    free = engine.free_units(eq.units, availability.windows_of(eq), spans, s, e)
    unit_days = {c.id: 0 for c in candidates}
    for offset, free_today in enumerate(free):
        taken = min(new.units, max(0, new.units - free_today))
        day = s + offset
        for c in candidates:  # quem cancelou primeiro recebe primeiro
            if taken <= 0:
                break
            if c.start_date.toordinal() <= day <= c.end_date.toordinal():
                got = min(taken, c.units)
                unit_days[c.id] += got
                taken -= got
    for c in candidates:
        if unit_days[c.id]:
            _give_back(db, c, unit_days[c.id], now)


def _give_back(db: Session, c: Booking, unit_days: int, now: datetime) -> None:
    total = ((c.end_date - c.start_date).days + 1) * c.units
    amount = min(c.cancel_fee_cents * unit_days // total, c.cancel_fee_cents - c.cancel_fee_refunded_cents)
    if amount <= 0:
        return
    # Atômico: duas locações pagas ao mesmo tempo não devolvem além do que foi retido.
    result = db.execute(
        update(Booking)
        .where(Booking.id == c.id, Booking.cancel_fee_until.is_not(None),
               Booking.cancel_fee_refunded_cents + amount <= Booking.cancel_fee_cents)
        .values(cancel_fee_refunded_cents=Booking.cancel_fee_refunded_cents + amount)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return
    refund = get_provider().refund(c.payment_id or "", amount)
    if not refund.ok:
        db.rollback()
        log.warning("Devolução da retenção da locação %s recusada: %s", c.id, refund.message)
        return
    ledger.record_refund(db, c, *split(c, amount), c.equipment.owner_id)
    db.commit()
    db.refresh(c)
    mail.send(
        c.customer.email, f"Devolução do cancelamento: locação #{c.id}",
        f"Olá, {c.customer.name}.\n\n{c.equipment.name} foi alugada de novo em datas que você tinha reservado. "
        f"Como o locador não ficou com a máquina parada, devolvemos {money(amount)} do valor retido no "
        f"cancelamento, pelo mesmo meio de pagamento.\n{mail.link(f'/booking/{c.id}')}",
    )
