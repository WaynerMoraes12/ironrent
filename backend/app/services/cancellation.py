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
from ..models import Booking, Equipment, RebookingCredit
from ..payments import get_provider
from ..text import money
from ..timeutil import start_of_day_utc, today_br
from . import ledger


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
    b.cancel_fleet_units = b.equipment.units
    ledger.record_partial_refund(db, b, *split(b, fee), b.equipment.owner_id)


# Locações que de fato ocuparam a máquina: retiradas. Paga e não retirada ainda pode virar não comparecimento.
RAN = ("EM_ANDAMENTO", "DEVOLVIDA", "CONCLUIDA", "EM_DISPUTA")


class RefundRefused(Exception):
    """O estorno não foi confirmado. Não se repete sozinho: um "não" ambíguo (tempo esgotado) pode ter
    devolvido mesmo assim, e repetir devolveria duas vezes. A equipe confere no gateway."""


def no_show_deadline(b: Booking) -> datetime:
    """Até quando o locador pode registrar o não comparecimento de uma locação paga."""
    return start_of_day_utc(b.end_date + timedelta(days=1 + settings.no_show_deadline_days))


def _kept_until(b: Booking) -> date | None:
    """Último dia em que a locação ficou (ou vai ficar) com a máquina; None se nunca ficou."""
    if b.status not in ("PAGA", *RAN):
        return None
    return b.returned_date or b.end_date


def _paid_spans(db: Session, equipment_id: int, today: date, exclude_booking_id: int) -> list[tuple[int, int, int]]:
    """Agenda só com locações pagas: uma pré-reserva não paga não prova que a vaga estava tomada."""
    spans = []
    for b in db.scalars(select(Booking).where(
        Booking.equipment_id == equipment_id, Booking.id != exclude_booking_id, Booking.status.in_(("PAGA", "EM_ANDAMENTO")),
    )):
        end = max(b.end_date, today) if b.status == "EM_ANDAMENTO" else b.end_date
        spans.append((b.start_date.toordinal(), end.toordinal(), b.units))
    return spans


def record_rebooking(db: Session, new: Booking, now: datetime, first: date | None = None, last: date | None = None) -> None:
    """Locação nova acabou de ser paga (ou prorrogada de `first` a `last`): registra, dia a dia, quanto da
    vaga ela tirou de cancelamentos com retenção.

    É no pagamento que a ordem dos acontecimentos é conhecida: a agenda paga de agora (sem a locação nova)
    mais os cancelamentos ainda em aberto; o que faltar de vaga para ela saiu deles, e quem cancelou
    primeiro recebe primeiro. Uma vaga que já sobrava, ou dia já creditado a outra locação que ainda está
    com a máquina, não conta duas vezes. A frota é a menor entre a de agora e a do cancelamento: aumentar o
    anúncio depois não diminui a devolução. Não devolve nada agora (ver settle) e não faz commit: entra na
    mesma transação do pagamento, com a máquina travada."""
    first, last = first or new.start_date, last or new.end_date
    eq = db.scalar(select(Equipment).where(Equipment.id == new.equipment_id).with_for_update())
    assert eq is not None
    candidates = list(db.scalars(select(Booking).where(
        Booking.equipment_id == eq.id, Booking.id != new.id, Booking.status == "CANCELADA",
        Booking.cancel_fee_until.is_not(None), Booking.cancel_fee_cents > 0,
        Booking.start_date <= last, Booking.end_date >= first,
    ).order_by(Booking.id)).all())
    if not candidates:
        return
    s, e = first.toordinal(), last.toordinal()
    spans = _paid_spans(db, eq.id, today_br(now), exclude_booking_id=new.id)
    spans += [(c.start_date.toordinal(), c.end_date.toordinal(), c.units) for c in candidates]
    free = engine.free_units(eq.units, [(s, e)], spans, s, e)  # a agenda do locador não entra
    used: dict[tuple[int, date], int] = {}
    for cr, b in _credits(db, [c.id for c in candidates]):
        kept = _kept_until(b)
        if kept is not None and cr.day <= kept:
            used[(cr.cancelled_booking_id, cr.day)] = used.get((cr.cancelled_booking_id, cr.day), 0) + cr.units
    for offset, free_today in enumerate(free):
        day = first + timedelta(days=offset)
        # Frota do dia: a menor entre a de agora e a de cada cancelamento daquele dia.
        fleet = min([eq.units] + [c.cancel_fleet_units for c in candidates
                                  if c.cancel_fleet_units and c.start_date <= day <= c.end_date])
        free_today = max(0, free_today - (eq.units - fleet))
        taken = min(new.units, max(0, new.units - free_today))
        for c in candidates:
            if taken <= 0:
                break
            if c.start_date <= day <= c.end_date:
                got = min(taken, c.units - used.get((c.id, day), 0))
                if got > 0:
                    db.add(RebookingCredit(cancelled_booking_id=c.id, new_booking_id=new.id, day=day, units=got, created_at=now))
                    taken -= got


def _credits(db: Session, cancelled_ids: list[int]) -> list:
    return list(db.execute(
        select(RebookingCredit, Booking).join(Booking, RebookingCredit.new_booking_id == Booking.id)
        .where(RebookingCredit.cancelled_booking_id.in_(cancelled_ids))
    ).all())


def _undecided(b: Booking, now: datetime) -> bool:
    """Ainda não dá para saber até quando a locação nova ficou com a máquina."""
    if b.status == "PAGA":  # pode virar não comparecimento até o prazo do locador
        return now < no_show_deadline(b)
    if b.status in ("EM_ANDAMENTO", "EM_DISPUTA"):  # a devolução ainda vai ser registrada ou decidida
        return True
    if b.status in ("DEVOLVIDA", "CONCLUIDA"):  # uma contestação ainda pode trazer a data para antes
        return b.charge_contest == "ABERTA" or (
            b.charge_contest is None and b.charge_contest_until is not None and now <= b.charge_contest_until)
    return False


def waiting(db: Session, c: Booking, now: datetime) -> bool:
    """A conta espera alguma locação nova que tirou vaga deste cancelamento se resolver."""
    return any(_undecided(b, now) for _, b in _credits(db, [c.id]))


def rebooked_unit_days(db: Session, c: Booking, now: datetime) -> int:
    """Unidades-dia realugadas: só dias em que a locação nova de fato ficou com a máquina, e nunca mais
    unidades num dia do que o cancelamento liberou."""
    per_day: dict[date, int] = {}
    for cr, b in _credits(db, [c.id]):
        kept = None if _undecided(b, now) else _kept_until(b)
        if kept is not None and cr.day <= kept:
            per_day[cr.day] = per_day.get(cr.day, 0) + cr.units
    return sum(min(units, c.units) for units in per_day.values())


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
