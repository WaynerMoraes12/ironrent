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
from ..models import Booking
from ..payments import get_provider
from ..text import money
from ..timeutil import start_of_day_utc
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
    b.cancel_fleet_units = b.equipment.units
    b.cancel_fee_until = start_of_day_utc(b.end_date + timedelta(days=1))
    ledger.record_partial_refund(db, b, *split(b, fee), b.equipment.owner_id)


# Locações que de fato ocuparam a máquina: retiradas. Paga e não retirada ainda pode virar não comparecimento.
RAN = ("EM_ANDAMENTO", "DEVOLVIDA", "CONCLUIDA", "EM_DISPUTA")


class RefundRefused(Exception):
    """O estorno não foi confirmado. Não se repete sozinho: um "não" ambíguo (tempo esgotado) pode ter
    devolvido mesmo assim, e repetir devolveria duas vezes. A equipe confere no gateway."""


def _overlapping(db: Session, c: Booking, *conds) -> list[Booking]:
    return list(db.scalars(select(Booking).where(
        Booking.equipment_id == c.equipment_id, Booking.start_date <= c.end_date, Booking.end_date >= c.start_date, *conds
    ).order_by(Booking.id)).all())


def waiting(db: Session, c: Booking) -> bool:
    """Há locação paga nas datas que ainda não foi retirada: a conta espera ela acontecer ou não."""
    return bool(_overlapping(db, c, Booking.id != c.id, Booking.status == "PAGA"))


def rebooked_unit_days(db: Session, c: Booking) -> int:
    """Quantas unidades-dia do período cancelado acabaram alugadas por outra locação que aconteceu.

    Conta só quando o período terminou: uma reserva nova ainda pode ser cancelada de graça, e devolver na
    hora abria um drible (um parceiro reservava dias lá na frente e cancelava depois). Dia a dia, o que as
    locações reais mais as canceladas com retenção passam da frota saiu da vaga aberta pelos cancelamentos;
    quem cancelou primeiro recebe primeiro. A agenda do locador fica de fora: fechar a agenda depois não
    pode parecer realocação."""
    s, e = c.start_date.toordinal(), c.end_date.toordinal()
    ran = _overlapping(db, c, Booking.id != c.id, Booking.status.in_(RAN))
    cancelled = _overlapping(db, c, Booking.status == "CANCELADA", Booking.cancelled_by == "CLIENTE", Booking.cancel_fee_cents > 0)
    fleet = c.cancel_fleet_units or c.equipment.units
    rented = [(b.start_date.toordinal(), (b.returned_date or b.end_date).toordinal(), b.units) for b in ran]
    freed = [(x.start_date.toordinal(), x.end_date.toordinal(), x.units) for x in cancelled]
    total = 0
    for day in range(s, e + 1):  # até 365 dias e poucas locações: conta direto
        on = sum(u for a, b, u in rented if a <= day <= b)
        # Só locação que aconteceu ocupa vaga liberada: dois cancelamentos somados não "realugam" nada.
        excess = min(on, max(0, on + sum(u for a, b, u in freed if a <= day <= b) - fleet))
        for x in cancelled:
            if excess <= 0:
                break
            if x.start_date.toordinal() <= day <= x.end_date.toordinal():
                got = min(excess, x.units)
                excess -= got
                if x.id == c.id:
                    total += got
    return total


def settle(db: Session, c: Booking, now: datetime) -> int:
    """Fim do período da locação cancelada: devolve ao cliente a parte realugada da retenção. Chamar dentro
    da transação que já tomou a liberação (cancel_fee_until zerado de forma atômica); não faz commit."""
    unit_days = rebooked_unit_days(db, c)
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
