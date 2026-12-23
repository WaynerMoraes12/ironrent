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
cliente que cancelou, na proporção dos dias e unidades realugados. A conta é feita quando o período da
locação cancelada termina, só com locações que de fato aconteceram; o repasse do resto ao locador sai aí.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import engine, mail
from ..config import settings
from ..models import Booking, RebookingCredit
from ..payments import get_provider
from ..text import money
from ..timeutil import start_of_day_utc, today_br
from . import availability, ledger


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


# Locações que de fato ocuparam a máquina: retiradas. Paga e não retirada ainda pode virar não comparecimento.
RAN = ("EM_ANDAMENTO", "DEVOLVIDA", "CONCLUIDA", "EM_DISPUTA")


class RefundRefused(Exception):
    """O estorno não foi confirmado. Não se repete sozinho: um "não" ambíguo (tempo esgotado) pode ter
    devolvido mesmo assim, e repetir devolveria duas vezes. A equipe confere no gateway."""


def record_rebooking(db: Session, new: Booking, now: datetime) -> None:
    """Locação nova acabou de ser paga: registra quanto da vaga ela tirou de cancelamentos com retenção.

    É no pagamento que a ordem dos acontecimentos é conhecida: a agenda de agora (sem a locação nova) mais
    os cancelamentos ainda em aberto; o que faltar de vaga para ela saiu deles, e quem cancelou primeiro
    recebe primeiro. Uma vaga que já sobrava, ou dois cancelamentos seguidos da mesma vaga, não contam
    duas vezes. Não devolve nada agora: a reserva nova ainda pode ser cancelada (ver settle)."""
    candidates = list(db.scalars(select(Booking).where(
        Booking.equipment_id == new.equipment_id, Booking.id != new.id, Booking.status == "CANCELADA",
        Booking.cancel_fee_until.is_not(None), Booking.cancel_fee_cents > 0,
        Booking.start_date <= new.end_date, Booking.end_date >= new.start_date,
    ).order_by(Booking.id)).all())
    if not candidates:
        return
    eq = new.equipment
    s, e = new.start_date.toordinal(), new.end_date.toordinal()
    spans = availability.occupying(db, eq.id, today_br(now), exclude_booking_id=new.id)
    spans += [(c.start_date.toordinal(), c.end_date.toordinal(), c.units) for c in candidates]
    free = engine.free_units(eq.units, [(s, e)], spans, s, e)  # a agenda do locador não entra
    unit_days = {c.id: 0 for c in candidates}
    for offset, free_today in enumerate(free):
        taken, day = min(new.units, max(0, new.units - free_today)), s + offset
        for c in candidates:
            if taken <= 0:
                break
            if c.start_date.toordinal() <= day <= c.end_date.toordinal():
                got = min(taken, c.units)
                unit_days[c.id] += got
                taken -= got
    for c in candidates:
        if unit_days[c.id]:
            db.add(RebookingCredit(cancelled_booking_id=c.id, new_booking_id=new.id, unit_days=unit_days[c.id], created_at=now))
    db.commit()


def _credits(db: Session, c: Booking) -> list:
    return list(db.execute(
        select(RebookingCredit, Booking).join(Booking, RebookingCredit.new_booking_id == Booking.id)
        .where(RebookingCredit.cancelled_booking_id == c.id)
    ).all())


def _happened(b: Booking, now: datetime) -> bool | None:
    """A locação nova aconteceu? None = ainda não dá para saber (paga, não retirada, período em curso).
    Paga e nunca marcada como não comparecimento até o fim do período conta como acontecida."""
    if b.status in RAN:
        return True
    if b.status == "PAGA":
        return True if now >= start_of_day_utc(b.end_date + timedelta(days=1)) else None
    return False


def waiting(db: Session, c: Booking, now: datetime) -> bool:
    """A conta espera alguma locação nova que tirou vaga deste cancelamento acontecer ou não."""
    return any(_happened(b, now) is None for _, b in _credits(db, c))


def rebooked_unit_days(db: Session, c: Booking, now: datetime) -> int:
    return sum(cr.unit_days for cr, b in _credits(db, c) if _happened(b, now))


def settle(db: Session, c: Booking, now: datetime) -> int:
    """Fim do período da locação cancelada: devolve ao cliente a parte realugada da retenção. Chamar dentro
    da transação que já tomou a liberação (cancel_fee_until zerado de forma atômica); não faz commit."""
    unit_days = rebooked_unit_days(db, c, now)
    total = ((c.end_date - c.start_date).days + 1) * c.units
    amount = min(c.cancel_fee_cents * unit_days // total, c.cancel_fee_cents - c.cancel_fee_refunded_cents)
    if amount <= 0:
        return 0
    try:
        refund = get_provider().refund(c.payment_id or "", amount)
    except Exception as exc:  # noqa: BLE001  gateway fora do ar: mesmo tratamento de uma recusa
        raise RefundRefused(str(exc)) from exc
    if not refund.ok:
        raise RefundRefused(refund.message)
    c.cancel_fee_refunded_cents += amount
    ledger.record_refund(db, c, *split(c, amount), c.equipment.owner_id)
    mail.send(
        c.customer.email, f"Devolução do cancelamento: locação #{c.id}",
        f"Olá, {c.customer.name}.\n\n{c.equipment.name} foi alugada de novo em datas que você tinha reservado. "
        f"Como o locador não ficou com a máquina parada, devolvemos {money(amount)} do valor retido no "
        f"cancelamento, pelo mesmo meio de pagamento.\n{mail.link(f'/booking/{c.id}')}",
    )
    return amount
