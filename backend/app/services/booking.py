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
    with _booking_lock:
        # Conta dentro da seção crítica; em Postgres o FOR UPDATE no usuário serializa entre processos.
        db.scalar(select(User.id).where(User.id == customer.id).with_for_update())
        holds = db.scalar(
            select(func.count()).select_from(Booking).where(Booking.customer_id == customer.id, Booking.status == "PRE_RESERVADA")
        )
        if holds >= settings.max_active_holds_per_customer:
            raise _fail(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Você já tem {holds} pré-reservas aguardando pagamento. Pague ou cancele alguma antes de reservar outra.",
            )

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
        _refund_or_fail(db, b.payment_id or "", b.subtotal_cents)
        ledger.record_refund(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
        penalty = (b.subtotal_cents * settings.owner_cancel_penalty_bps + 5000) // 10000
        if who == "LOCADOR" and penalty:  # o cliente se programou: o locador que desiste paga multa a ele
            with _penalty_lock:  # dois cancelamentos ao mesmo tempo não usam o mesmo saldo duas vezes
                _apply_owner_penalty(db, b, penalty)
                db.commit()
            return b
    db.commit()
    return b


_penalty_lock = threading.Lock()


def _apply_owner_penalty(db: Session, b: Booking, penalty: int) -> None:
    """Só repassa ao cliente o que sai do saldo do locador; o resto é dívida dele e crédito pendente
    do cliente, pago conforme os próximos repasses do locador (a plataforma não paga do próprio bolso)."""
    owner_id = b.equipment.owner_id
    collected = min(penalty, max(0, ledger.balance(db, owner_id)["available_cents"]))
    b.owner_penalty_cents = penalty
    ledger.record_owner_penalty(db, b, penalty, collected, owner_id)
    if collected:
        get_provider().payout(b.customer_id, collected)


# ---------- Ciclo de vida ----------
from datetime import date  # noqa: E402

from ..timeutil import start_of_day_utc  # noqa: E402
from . import damage as damage_svc  # noqa: E402


def _charge_or_fail(db: Session, amount_cents: int) -> str:
    """Cobra do cliente (simulado). Se recusar, desfaz a transação e responde 402. Devolve o id do pagamento."""
    result = get_provider().charge(amount_cents, "PIX", None)
    if not result.ok:
        db.rollback()
        raise _fail(status.HTTP_402_PAYMENT_REQUIRED, result.message)
    return result.id


def _refund_or_fail(db: Session, payment_id: str, amount_cents: int) -> None:
    """Reembolsa no pagamento de origem. Se o meio de pagamento recusar, nada é gravado (502)."""
    result = get_provider().refund(payment_id, amount_cents)
    if not result.ok:
        db.rollback()
        raise _fail(status.HTTP_502_BAD_GATEWAY, f"O reembolso foi recusado pelo meio de pagamento: {result.message} Tente de novo.")


def _require_owner(b: Booking, user: User) -> None:
    if b.equipment.owner_id != user.id:
        raise _fail(status.HTTP_403_FORBIDDEN, "Apenas o locador pode fazer isso.")


def _require_customer(b: Booking, user: User) -> None:
    if b.customer_id != user.id:
        raise _fail(status.HTTP_403_FORBIDDEN, "Apenas o cliente pode fazer isso.")


def start(db: Session, b: Booking, user: User, now: datetime) -> Booking:
    _require_owner(b, user)
    if b.status != "PAGA":
        raise _fail(status.HTTP_409_CONFLICT, "A retirada só pode ser registrada em locações pagas.")
    if today_br(now) < b.start_date:
        raise _fail(status.HTTP_409_CONFLICT, "A retirada só pode ser registrada a partir da data de início.")
    transition(db, b, ("PAGA",), "EM_ANDAMENTO", started_at=now)
    db.commit()
    return b


def no_show(db: Session, b: Booking, user: User, now: datetime) -> Booking:
    _require_owner(b, user)
    if b.status != "PAGA":
        raise _fail(status.HTTP_409_CONFLICT, "Só locações pagas e não retiradas podem ser marcadas como não comparecimento.")
    if now < start_of_day_utc(b.start_date) + timedelta(hours=settings.no_show_grace_hours):
        raise _fail(
            status.HTTP_409_CONFLICT,
            f"Aguarde {settings.no_show_grace_hours} h a partir do início da locação para registrar o não comparecimento.",
        )
    transition(
        db, b, ("PAGA",), "CANCELADA", cancelled_by="NO_SHOW",
        charge_contest_until=now + timedelta(hours=settings.charge_contest_hours),
    )
    # O cliente perde a primeira diária; o repasse dela espera o prazo de contestação.
    first_sub, first_fee, first_payout = engine.quote(b.daily_rate_cents, 1, b.units, b.fee_bps)
    owner_id = b.equipment.owner_id
    get_provider().refund(b.payment_id or "", b.subtotal_cents - first_sub)
    ledger.record_partial_refund(db, b, first_sub, first_fee, first_payout, owner_id)
    db.commit()
    return b


def _check_return_date(b: Booking, returned: date, now: datetime) -> None:
    if returned < b.start_date:
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "A devolução não pode ser antes do início da locação.")
    if returned > today_br(now):
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data de devolução não pode estar no futuro.")


def _apply_return(db: Session, b: Booking, returned: date, now: datetime, contestable: bool = True) -> None:
    """Registra a data de devolução: cobra diárias extras ou devolve as não usadas. Chamar depois da transição.

    contestable: data informada pelo locador (o cliente pode contestar as diárias extras); a decidida
    pelo admin numa disputa não abre novo prazo.
    """
    _check_return_date(b, returned, now)
    b.returned_date = returned
    b.returned_at = now
    extra = max(0, (returned - b.end_date).days)
    b.extra_days = extra
    if extra:
        sub, fee, payout = engine.quote(b.daily_rate_cents, extra, b.units, b.fee_bps)
        b.extra_subtotal_cents = sub
        b.extra_payment_id = _charge_or_fail(db, sub)
        ledger.record_rental_charge(db, b, sub, fee, payout, b.equipment.owner_id)
        if contestable:
            b.charge_contest_until = now + timedelta(hours=settings.charge_contest_hours)
    unused = max(0, (b.end_date - returned).days)
    if unused and settings.refund_unused_days:
        _refund_days(db, b, unused)
        b.unused_days += unused
        b.unused_refund_cents += engine.quote(b.daily_rate_cents, unused, b.units, b.fee_bps)[0]


def _refund_days(db: Session, b: Booking, days: int, payment_id: str | None = None) -> None:
    sub, fee, payout = engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)
    _refund_or_fail(db, payment_id or b.payment_id or "", sub)
    ledger.record_refund(db, b, sub, fee, payout, b.equipment.owner_id)


def _payouts_settled(b: Booking, now: datetime) -> bool:
    """Repasse liberável: sem contestação aberta e sem prazo de contestação correndo."""
    if b.charge_contest == "ABERTA":
        return False
    return not (b.charge_contest is None and b.charge_contest_until is not None and now <= b.charge_contest_until)


def _release_if_settled(db: Session, b: Booking, now: datetime) -> None:
    if b.status in ("CONCLUIDA", "CANCELADA") and _payouts_settled(b, now):
        ledger.release_payouts(db, b)
        # repasse liberado reduz a dívida de multa do locador: o que ela cobre vai ao cliente
        for customer_id, amount in ledger.pay_pending_compensations(db, b.equipment.owner_id):
            get_provider().payout(customer_id, amount)


def settle_contest_windows(db: Session, now: datetime) -> None:
    """Prazos de contestação vencidos sem contestação: encerra e libera o repasse."""
    rows = db.scalars(
        select(Booking).where(
            Booking.charge_contest.is_(None), Booking.charge_contest_until.is_not(None), Booking.charge_contest_until < now
        )
    ).all()
    for b in rows:
        # Atômico: se a contestação chegou no último instante, ela vence e nada é liberado.
        result = db.execute(
            update(Booking)
            .where(Booking.id == b.id, Booking.charge_contest.is_(None), Booking.charge_contest_until < now)
            .values(charge_contest="ENCERRADA")
            .execution_options(synchronize_session=False)
        )
        db.refresh(b)
        if result.rowcount == 1:
            _release_if_settled(db, b, now)
    if rows:
        db.commit()


def _conclude(db: Session, b: Booking, damage_cents: int, damage_status: str, now: datetime) -> None:
    if damage_cents:
        _charge_or_fail(db, damage_cents)
        ledger.record_damage(db, b, damage_cents, b.equipment.owner_id)
    b.damage_amount_cents = damage_cents
    b.damage_status = damage_status
    _release_if_settled(db, b, now)


def register_return(db: Session, b: Booking, user: User, items: list, returned_date: date | None, now: datetime) -> Booking:
    _require_owner(b, user)
    if b.status != "EM_ANDAMENTO":
        raise _fail(status.HTTP_409_CONFLICT, "Só locações em andamento podem ter a devolução registrada.")
    damage_svc.validate_items(b, items)
    returned = returned_date or today_br(now)
    _check_return_date(b, returned, now)
    amount = damage_svc.amount_for(b, [it.pct_bps for it in items])
    transition(db, b, ("EM_ANDAMENTO",), "CONCLUIDA" if amount == 0 else "DEVOLVIDA")
    _apply_return(db, b, returned, now)
    damage_svc.replace_items(b, items)
    if amount == 0:
        _conclude(db, b, 0, "NENHUM", now)
    else:
        b.damage_status = "PENDENTE"
        b.damage_amount_cents = amount
    db.commit()
    return b


def accept_damage(db: Session, b: Booking, user: User, now: datetime) -> Booking:
    _require_customer(b, user)
    if b.status != "DEVOLVIDA" or b.damage_status != "PENDENTE":
        raise _fail(status.HTTP_409_CONFLICT, "Não há laudo de dano aguardando sua resposta.")
    transition(db, b, ("DEVOLVIDA",), "CONCLUIDA")
    _conclude(db, b, b.damage_amount_cents, "ACEITO", now)
    db.commit()
    return b


def contest_damage(db: Session, b: Booking, user: User, reason: str) -> Booking:
    _require_customer(b, user)
    if b.status != "DEVOLVIDA" or b.damage_status != "PENDENTE":
        raise _fail(status.HTTP_409_CONFLICT, "Não há laudo de dano aguardando sua resposta.")
    transition(db, b, ("DEVOLVIDA",), "EM_DISPUTA", damage_status="CONTESTADO", dispute_reason=reason.strip())
    db.commit()
    return b


def report_return(db: Session, b: Booking, user: User, reason: str, now: datetime) -> Booking:
    _require_customer(b, user)
    if b.status != "EM_ANDAMENTO" or today_br(now) <= b.end_date:
        raise _fail(status.HTTP_409_CONFLICT, "Você pode informar a devolução após a data final, se o locador não a registrou.")
    transition(db, b, ("EM_ANDAMENTO",), "EM_DISPUTA", dispute_reason=f"Cliente informa devolução: {reason.strip()}")
    db.commit()
    return b


def require_neutral_admin(b: Booking, admin: User) -> None:
    if admin.id in (b.customer_id, b.equipment.owner_id):
        raise _fail(status.HTTP_403_FORBIDDEN, "Você participa desta locação; outra pessoa da administração precisa decidir.")


def resolve_dispute(db: Session, b: Booking, admin: User, items: list, returned_date: date | None, now: datetime) -> Booking:
    require_neutral_admin(b, admin)
    if b.status != "EM_DISPUTA":
        raise _fail(status.HTTP_409_CONFLICT, "Esta locação não está em disputa.")
    damage_svc.validate_items(b, items)
    needs_return = b.returned_date is None  # disputa aberta pelo cliente sem devolução registrada
    if needs_return:
        if returned_date is None:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe a data em que o equipamento foi devolvido.")
        _check_return_date(b, returned_date, now)
    amount = damage_svc.amount_for(b, [it.pct_bps for it in items])
    # A transição atômica vem antes de qualquer cobrança: decisão repetida ou concorrente não cobra de novo.
    transition(db, b, ("EM_DISPUTA",), "CONCLUIDA")
    if needs_return:
        _apply_return(db, b, returned_date, now, contestable=False)
    damage_svc.replace_items(b, items)
    _conclude(db, b, amount, "DECIDIDO" if amount or b.damage_status == "CONTESTADO" else "NENHUM", now)
    db.commit()
    return b


# ---------- Contestação de cobranças lançadas pelo locador ----------


def contest_charge(db: Session, b: Booking, user: User, reason: str, now: datetime) -> Booking:
    _require_customer(b, user)
    settle_contest_windows(db, now)
    db.refresh(b)
    if b.charge_contest_until is None:
        raise _fail(status.HTTP_409_CONFLICT, "Não há cobrança do locador para contestar nesta locação.")
    if b.charge_contest is not None or now > b.charge_contest_until:
        raise _fail(status.HTTP_409_CONFLICT, "O prazo para contestar esta cobrança terminou ou ela já foi contestada.")
    result = db.execute(
        update(Booking)
        .where(Booking.id == b.id, Booking.charge_contest.is_(None))
        .values(charge_contest="ABERTA", charge_contest_reason=reason.strip())
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise _fail(status.HTTP_409_CONFLICT, "Esta cobrança já foi contestada.")
    db.commit()
    db.refresh(b)
    return b


def resolve_charge(db: Session, b: Booking, admin: User, uphold: bool, returned_date: date | None, now: datetime) -> Booking:
    require_neutral_admin(b, admin)
    if b.charge_contest != "ABERTA":
        raise _fail(status.HTTP_409_CONFLICT, "Não há contestação de cobrança aberta nesta locação.")
    no_show = b.cancelled_by == "NO_SHOW"
    if not uphold and not no_show:
        if returned_date is None or not (b.start_date <= returned_date < (b.returned_date or b.start_date)):
            raise _fail(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Para reverter as diárias extras, informe a data real da devolução (antes da registrada pelo locador).",
            )
    # Atômico: decisão repetida ou concorrente não reembolsa duas vezes.
    result = db.execute(
        update(Booking)
        .where(Booking.id == b.id, Booking.charge_contest == "ABERTA")
        .values(charge_contest="MANTIDA" if uphold else "REVERTIDA")
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise _fail(status.HTTP_409_CONFLICT, "Esta contestação já foi decidida.")
    db.refresh(b)
    if not uphold:
        if no_show:  # o cliente compareceu: devolve a primeira diária retida
            _refund_days(db, b, 1)
        else:
            _correct_return_date(db, b, returned_date)  # type: ignore[arg-type]
    _release_if_settled(db, b, now)
    db.commit()
    return b


def _correct_return_date(db: Session, b: Booking, returned: date) -> None:
    """Data de devolução corrigida para antes: devolve as diárias extras e, se for o caso, as não usadas."""
    new_extra = max(0, (returned - b.end_date).days)
    if b.extra_days > new_extra:
        days = b.extra_days - new_extra
        _refund_days(db, b, days, payment_id=b.extra_payment_id)  # as extras foram outra cobrança
        b.extra_subtotal_cents -= engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)[0]
        b.extra_days = new_extra
    new_unused = max(0, (b.end_date - returned).days)
    if settings.refund_unused_days and new_unused > b.unused_days:
        days = new_unused - b.unused_days
        _refund_days(db, b, days)
        b.unused_days = new_unused
        b.unused_refund_cents += engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)[0]
    b.returned_date = returned
