"""Extrato: todo movimento de dinheiro (simulado) vira lançamentos que somam zero por operação.

Convenção de sinal: positivo = valor a favor da parte; user_id None = plataforma.
"""

from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..models import Booking, LedgerEntry


def _add(db: Session, booking: Booking, user_id: int | None, kind: str, amount: int, available: bool = True) -> None:
    if amount == 0:
        return  # lançamento de R$ 0 só polui o extrato
    db.add(LedgerEntry(booking_id=booking.id, user_id=user_id, kind=kind, amount_cents=amount, available=available))


def record_rental_charge(db: Session, booking: Booking, subtotal: int, fee: int, payout: int, owner_id: int, available: bool = False) -> None:
    """Cobrança do cliente, taxa da plataforma e repasse (retido até a conclusão)."""
    _add(db, booking, booking.customer_id, "CHARGE", -subtotal)
    _add(db, booking, None, "FEE", fee)
    _add(db, booking, owner_id, "PAYOUT", payout, available=available)


def record_refund(db: Session, booking: Booking, subtotal: int, fee: int, payout: int, owner_id: int) -> None:
    _add(db, booking, booking.customer_id, "REFUND", subtotal)
    _add(db, booking, None, "FEE", -fee)
    _add(db, booking, owner_id, "PAYOUT", -payout, available=False)


def record_damage(db: Session, booking: Booking, amount: int, owner_id: int, available: bool = True) -> None:
    """Dano vai 100% ao locador, sem taxa da plataforma. Cobrado por link, o crédito espera o pagamento."""
    _add(db, booking, booking.customer_id, "DAMAGE_CHARGE", -amount)
    _add(db, booking, owner_id, "DAMAGE_CREDIT", amount, available=available)


def waive_damage(db: Session, booking: Booking, amount: int, owner_id: int) -> None:
    """Dano cobrado por link e nunca pago, perdoado pelo admin: desfaz a dívida do cliente e o crédito do locador."""
    _add(db, booking, booking.customer_id, "DAMAGE_CHARGE", amount)
    _add(db, booking, owner_id, "DAMAGE_CREDIT", -amount, available=False)


def release_payouts(db: Session, booking: Booking) -> None:
    db.execute(
        update(LedgerEntry)
        .where(LedgerEntry.booking_id == booking.id, LedgerEntry.kind.in_(("PAYOUT", "DAMAGE_CREDIT")))
        .values(available=True)
    )


def balance(db: Session, user_id: int) -> dict:
    def total(*conds) -> int:
        return int(db.scalar(select(func.coalesce(func.sum(LedgerEntry.amount_cents), 0)).where(LedgerEntry.user_id == user_id, *conds)))

    from .payouts import withdrawn_cents

    return {
        "pending_cents": total(LedgerEntry.kind.in_(("PAYOUT", "DAMAGE_CREDIT")), LedgerEntry.available.is_(False)),
        # o que já foi sacado (ou está saindo) não fica disponível de novo
        "available_cents": total(
            LedgerEntry.kind.in_(("PAYOUT", "DAMAGE_CREDIT", "OWNER_PENALTY")), LedgerEntry.available.is_(True)
        ) - withdrawn_cents(db, user_id),
    }



def record_owner_penalty(db: Session, booking: Booking, amount: int, collected: int, owner_id: int) -> None:
    """Locador que cancela locação paga: a multa sai do saldo dele (pode ficar negativo) e vai para o cliente.

    `collected` (já coberto pelo saldo do locador) é pago na hora; o restante fica como crédito
    pendente do cliente, a pagar quando o locador quitar a dívida.
    """
    _add(db, booking, owner_id, "OWNER_PENALTY", -amount)
    _add(db, booking, booking.customer_id, "COMPENSATION", collected)
    _add(db, booking, booking.customer_id, "COMPENSATION", amount - collected, available=False)


def pay_pending_compensations(db: Session, owner_id: int) -> list[tuple[int, int, int]]:
    """Multas pendentes do locador viram pagamento ao cliente na medida em que o saldo dele cobre a dívida.

    Devolve [(cliente, locação, valor)] a pagar agora. O saldo do locador já tem a multa inteira descontada,
    então pagar o cliente não mexe no saldo dele.
    """
    from ..models import Equipment

    db.flush()
    rows = list(db.scalars(
        select(LedgerEntry).join(Booking, LedgerEntry.booking_id == Booking.id).join(Equipment, Booking.equipment_id == Equipment.id)
        .where(Equipment.owner_id == owner_id, LedgerEntry.kind == "COMPENSATION", LedgerEntry.available.is_(False))
        .order_by(LedgerEntry.id)
    ))
    if not rows:
        return []
    debt = max(0, -balance(db, owner_id)["available_cents"])
    payable = sum(r.amount_cents for r in rows) - debt
    paid: list[tuple[int, int, int]] = []
    for r in rows:
        if payable <= 0:
            break
        x = min(r.amount_cents, payable)
        if x == r.amount_cents:
            r.available = True
        else:  # paga parte: divide o lançamento (a soma continua a mesma)
            r.amount_cents -= x
            db.add(LedgerEntry(booking_id=r.booking_id, user_id=r.user_id, kind="COMPENSATION", amount_cents=x, available=True))
        payable -= x
        paid.append((r.user_id, r.booking_id, x))
    return paid


def record_partial_refund(
    db: Session, booking: Booking, kept_subtotal: int, kept_fee: int, kept_payout: int, owner_id: int, kept_available: bool = False
) -> None:
    """Reembolsa tudo menos `kept_subtotal`; a parte retida é dividida e o repasse dela espera o prazo de contestação."""
    _add(db, booking, booking.customer_id, "REFUND", booking.subtotal_cents - kept_subtotal)
    _add(db, booking, None, "FEE", -(booking.fee_cents - kept_fee))
    _add(db, booking, owner_id, "PAYOUT", -booking.payout_cents, available=False)
    _add(db, booking, owner_id, "PAYOUT", kept_payout, available=kept_available)
