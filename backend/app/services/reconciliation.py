"""Conciliação do extrato: confere, no banco inteiro, as regras que o dinheiro nunca pode quebrar.

1. Partidas dobradas: os lançamentos de cada locação somam zero (o que o cliente pagou virou
   taxa + repasse, o que voltou saiu dos mesmos lugares).
2. Pré-reserva ou reserva vencida não tem dinheiro lançado.
3. Locação paga tem a cobrança do cliente no extrato.
4. Na locação, taxa + repasse = total cobrado.
5. Ninguém sacou mais do que já recebeu de crédito liberado.

Tudo por agregação no SQL (uma consulta por regra), para rodar a cada tick sem pesar.
A tarefa periódica registra um erro no log quando algo quebra; o admin vê o relatório em
GET /admin/reconciliation.
"""

from __future__ import annotations

import logging

from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from ..models import Booking, LedgerEntry, Payout

log = logging.getLogger("ironrent.reconciliation")

PAID = ("PAGA", "EM_ANDAMENTO", "DEVOLVIDA", "CONCLUIDA", "EM_DISPUTA")
UNPAID = ("PRE_RESERVADA", "EXPIRADA")
OWNER_KINDS = ("PAYOUT", "DAMAGE_CREDIT", "OWNER_PENALTY")
CUSTOMER_KINDS = ("CHARGE", "REFUND", "DAMAGE_CHARGE", "COMPENSATION")


def _issue(rule: str, booking_id: int | None = None, user_id: int | None = None, **detail) -> dict:
    out: dict = {"rule": rule, "detail": detail}
    if booking_id is not None:
        out["booking_id"] = booking_id
    if user_id is not None:
        out["user_id"] = user_id
    return out


def run(db: Session) -> dict:
    issues: list[dict] = []
    amount = LedgerEntry.amount_cents

    for booking_id, total in db.execute(
        select(LedgerEntry.booking_id, func.sum(amount)).group_by(LedgerEntry.booking_id).having(func.sum(amount) != 0)
    ):
        issues.append(_issue("soma_diferente_de_zero", booking_id, sum_cents=int(total)))

    for booking_id, n in db.execute(
        select(Booking.id, func.count(LedgerEntry.id)).join(LedgerEntry, LedgerEntry.booking_id == Booking.id)
        .where(Booking.status.in_(UNPAID)).group_by(Booking.id)
    ):
        issues.append(_issue("lancamento_sem_pagamento", booking_id, entries=int(n)))

    has_charge = select(LedgerEntry.id).where(LedgerEntry.booking_id == Booking.id, LedgerEntry.kind == "CHARGE").exists()
    for (booking_id,) in db.execute(select(Booking.id).where(Booking.status.in_(PAID), ~has_charge)):
        issues.append(_issue("pago_sem_cobranca", booking_id))

    for booking_id, sub, fee, payout in db.execute(
        select(Booking.id, Booking.subtotal_cents, Booking.fee_cents, Booking.payout_cents)
        .where(Booking.fee_cents + Booking.payout_cents != Booking.subtotal_cents)
    ):
        issues.append(_issue("taxa_mais_repasse_diferente_do_total", booking_id,
                             subtotal_cents=sub, fee_cents=fee, payout_cents=payout))

    credited = (
        select(LedgerEntry.user_id.label("uid"), func.sum(amount).label("cents"))
        .where(LedgerEntry.kind.in_(("PAYOUT", "DAMAGE_CREDIT")), LedgerEntry.available.is_(True))
        .group_by(LedgerEntry.user_id).subquery()
    )
    withdrawn = (
        select(Payout.user_id.label("uid"), func.sum(Payout.amount_cents).label("cents"))
        .where(Payout.kind == "SAQUE", Payout.status != "FALHOU").group_by(Payout.user_id).subquery()
    )
    for uid, out_cents, in_cents in db.execute(
        select(withdrawn.c.uid, withdrawn.c.cents, func.coalesce(credited.c.cents, 0))
        .outerjoin(credited, credited.c.uid == withdrawn.c.uid)
        .where(withdrawn.c.cents > func.coalesce(credited.c.cents, 0))
    ):
        issues.append(_issue("saque_acima_do_credito", user_id=uid, withdrawn_cents=int(out_cents), credited_cents=int(in_cents)))

    def sum_kinds(kinds) -> int:
        return int(db.scalar(select(func.coalesce(func.sum(amount), 0)).where(LedgerEntry.kind.in_(kinds))))

    totals = {
        "customers_cents": sum_kinds(CUSTOMER_KINDS),
        "fees_cents": sum_kinds(("FEE",)),
        "owners_cents": sum_kinds(OWNER_KINDS),
        "withdrawn_cents": int(db.scalar(select(func.coalesce(func.sum(Payout.amount_cents), 0))
                                         .where(Payout.kind == "SAQUE", Payout.status != "FALHOU"))),
    }
    return {
        "ok": not issues,
        "bookings_checked": int(db.scalar(select(func.count()).select_from(Booking))),
        "issues": issues,
        "totals": totals,
    }


def check_and_alert(db: Session) -> int:
    """Para a tarefa periódica: devolve quantos problemas há e grita no log se houver algum."""
    rep = run(db)
    if rep["issues"]:
        log.error("conciliação falhou: %d problema(s): %s", len(rep["issues"]), rep["issues"][:20])
    return len(rep["issues"])
