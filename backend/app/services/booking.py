"""Regras do ciclo de vida da locação."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import engine, mail
from ..config import settings
from ..locks import user_lock
from ..models import Booking, ChargeRequest, Equipment, User, WebhookEvent
from ..payments import Customer, get_provider
from ..schemas import BookingIn
from ..terms import TERM_VERSION
from ..text import money
from ..timeutil import today_br
from . import availability, cancellation, hours, ledger, payouts
from .verification import classify

MAX_RENTAL_DAYS = 365

# Serializa "verificar disponibilidade + gravar" dentro do processo. Em Postgres,
# o SELECT ... FOR UPDATE no equipamento faz o mesmo entre processos.
_booking_lock = threading.Lock()


log = logging.getLogger(__name__)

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
            hours_per_day=eq.hours_per_day, extra_hour_cents=hours.equipment_hour_price(eq),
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
    provider = get_provider()
    if provider.is_async:
        # Gateway: o cliente paga na página do provedor; o webhook confirma depois.
        if not user.cpf_cnpj:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Para pagar, informe seu CPF ou CNPJ em Minha conta.")
        with user_lock(db, user.id):  # dois cliques (ou duas abas) não criam duas cobranças
            db.refresh(b)
            if b.payment_id and b.payment_url:
                return b  # mesmo link: não cria uma segunda cobrança
            if b.status != "PRE_RESERVADA":
                raise _fail(status.HTTP_409_CONFLICT, "Esta locação não está aguardando pagamento.")
            charge = provider.create_charge(
                amount_cents=b.subtotal_cents, description=f"IronRent: locação #{b.id}, {b.equipment.name}",
                ref=f"booking:{b.id}", customer=_customer(user), method=method,  # type: ignore[arg-type]
            )
            if charge.status == "RECUSADA":
                raise _fail(status.HTTP_402_PAYMENT_REQUIRED, charge.message)
            user.provider_customer_id = charge.customer_provider_id or user.provider_customer_id
            b.payment_id, b.payment_url = charge.id, charge.url
            db.commit()
        if charge.status == "PAGA":
            on_booking_paid(db, b, charge.id, now)
        return b

    if method == "CARTAO" and not (card_number or "").strip():
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe o número do cartão.")
    transition(db, b, ("PRE_RESERVADA",), "PAGA", expires_at=None)  # reserva o direito de cobrar uma única vez
    charge = provider.create_charge(
        amount_cents=b.subtotal_cents, description=f"IronRent: locação #{b.id}", ref=f"booking:{b.id}",
        customer=_customer(user), method=method, card_number=card_number,  # type: ignore[arg-type]
    )
    if charge.status != "PAGA":
        db.rollback()  # volta para PRE_RESERVADA
        raise _fail(status.HTTP_402_PAYMENT_REQUIRED, charge.message)
    b.payment_id = charge.id
    ledger.record_rental_charge(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
    cancellation.record_rebooking(db, b, now)
    db.commit()
    _notify_paid(b)
    return b


def _customer(user: User) -> Customer:
    return Customer(user_id=user.id, name=user.name, email=user.email, cpf_cnpj=user.cpf_cnpj, phone=user.phone,
                    provider_id=user.provider_customer_id)


def _notify_paid(b: Booking) -> None:
    eq = b.equipment
    period = f"{b.start_date:%d/%m/%Y} a {b.end_date:%d/%m/%Y}"
    mail.send(
        b.customer.email, f"Pagamento confirmado: locação #{b.id}",
        f"Olá, {b.customer.name}.\n\nRecebemos o pagamento da locação de {eq.name} ({period}). "
        f"Combine a retirada com {eq.owner.name} pela página da locação:\n{mail.link(f'/booking/{b.id}')}",
    )
    mail.send(
        eq.owner.email, f"Nova locação paga: {eq.name}",
        f"Olá, {eq.owner.name}.\n\n{b.customer.name} pagou a locação de {eq.name} ({period}, {b.units} unidade(s)). "
        f"O seu repasse fica disponível depois da devolução.\n{mail.link(f'/booking/{b.id}')}",
    )


def on_booking_paid(db: Session, b: Booking, payment_id: str, now: datetime) -> None:
    """Webhook: o pagamento da pré-reserva entrou. Repetido ou fora de ordem, não paga duas vezes."""
    if b.payment_refunded_at is not None or b.status not in ("PRE_RESERVADA", "EXPIRADA", "CANCELADA"):
        return  # já confirmada antes, ou já devolvida
    room = False
    if b.status != "CANCELADA" and today_br(now) <= b.start_date:  # depois do início, a locação já não serve
        availability.expire_stale(db, now)
        spans = availability.occupying(db, b.equipment_id, today_br(now), exclude_booking_id=b.id)
        eq = b.equipment
        room = bool(engine.fits(eq.units, availability.windows_of(eq), spans,
                                b.start_date.toordinal(), b.end_date.toordinal(), b.units))
    if room:
        # Chegou depois do prazo mas ainda há vaga: vale a locação.
        transition(db, b, ("PRE_RESERVADA", "EXPIRADA"), "PAGA", expires_at=None, payment_url=None, payment_id=payment_id)
        ledger.record_rental_charge(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
        cancellation.record_rebooking(db, b, now)
        db.commit()
        _notify_paid(b)
        return
    # Sem vaga (ou cancelada): devolve tudo.
    result = get_provider().refund(payment_id, b.subtotal_cents)
    if not result.ok:
        db.rollback()
        raise _fail(status.HTTP_502_BAD_GATEWAY, result.message)  # o gateway reenvia o evento depois
    if b.status == "PRE_RESERVADA":
        b.status = "EXPIRADA"
    b.payment_url, b.payment_refunded_at = None, now
    db.commit()
    mail.send(
        b.customer.email, f"Pagamento devolvido: locação #{b.id}",
        f"Olá, {b.customer.name}.\n\nSeu pagamento da locação de {b.equipment.name} chegou depois que a "
        "pré-reserva já não valia e a máquina não estava mais livre nessas datas. Devolvemos o valor inteiro "
        f"pelo mesmo meio de pagamento. Veja outras datas: {mail.link(f'/equipment/{b.equipment_id}')}",
    )


def on_stray_payment(db: Session, b: Booking, payment_id: str) -> None:
    """Pagamento de uma cobrança da locação que não é a dela (ex.: dois pedidos de pagamento ao mesmo
    tempo): o dinheiro volta ao cliente e a administração fica sabendo.

    O mesmo pagamento chega em mais de um evento (RECEIVED, CONFIRMED): a marca stray:{id} entra na mesma
    transação do estorno, então ele sai uma vez só; dois eventos ao mesmo tempo esperam um pelo outro na chave."""
    marker = f"stray:{payment_id}"[:80]
    if db.get(WebhookEvent, marker) is not None:
        return
    db.add(WebhookEvent(id=marker, event="STRAY_REFUND"))
    try:
        db.flush()
    except IntegrityError:  # outro evento do mesmo pagamento acabou de estornar
        db.rollback()
        return
    result = get_provider().refund(payment_id, b.subtotal_cents)
    if not result.ok:
        db.rollback()  # sem a marca: o gateway reenvia o evento e tentamos de novo
        raise _fail(status.HTTP_502_BAD_GATEWAY, result.message)
    db.commit()
    if settings.admin_email:
        mail.send(
            settings.admin_email, f"Pagamento avulso devolvido: locação #{b.id}",
            f"Chegou um pagamento ({payment_id}) para a locação #{b.id} que não é a cobrança dela. "
            "Pedimos o estorno ao meio de pagamento; confira no painel do Asaas.",
        )


def expire_holds(db: Session, now: datetime) -> int:
    """Pré-reservas vencidas viram EXPIRADA e a cobrança pendente no gateway é cancelada."""
    # Inclui as que já viraram EXPIRADA numa leitura (expire_stale): payment_url marca cobrança ainda aberta.
    stale = list(db.scalars(select(Booking).where(
        Booking.payment_url.is_not(None),
        or_(Booking.status == "EXPIRADA", (Booking.status == "PRE_RESERVADA") & (Booking.expires_at < now)),
    )))
    for b in stale:
        if b.payment_id:
            try:
                get_provider().cancel_charge(b.payment_id)
            except Exception:  # noqa: BLE001  gateway fora: vence assim mesmo; pagamento tardio é tratado no webhook
                log.warning("Não deu para cancelar a cobrança %s da reserva %s", b.payment_id, b.id, exc_info=True)
            b.payment_url = None
    db.flush()
    expired = availability.expire_stale(db, now)
    # Prorrogações vencidas: cancela o link no gateway (pagamento tardio é tratado em _on_extension_paid).
    for cr in db.scalars(select(ChargeRequest).where(
        ChargeRequest.kind == "PRORROGACAO", ChargeRequest.status == "EXPIRADA", ChargeRequest.payment_url.is_not(None)
    )).all():
        try:
            get_provider().cancel_charge(cr.payment_id or "")
        except Exception:  # noqa: BLE001
            log.warning("Não deu para cancelar a cobrança %s da prorrogação %s", cr.payment_id, cr.id, exc_info=True)
        cr.payment_url = None
    db.commit()
    return expired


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
    pending_charge = b.payment_id if b.status == "PRE_RESERVADA" and b.payment_url else None
    transition(db, b, (b.status,), "CANCELADA", cancelled_by=who, expires_at=None, payment_url=None)
    if pending_charge:
        get_provider().cancel_charge(pending_charge)  # se o pagamento chegar mesmo assim, o webhook devolve
    if was_paid:
        # Cliente desistindo perto da retirada: parte fica com o locador (ver services/cancellation.py).
        fee = cancellation.fee_for(b, today) if who == "CLIENTE" else 0
        if b.subtotal_cents > fee:
            _refund_or_fail(db, b.payment_id or "", b.subtotal_cents - fee)
        b.payment_refunded_at = now  # evento "pago" que chegue depois (cartão: liquidação) não devolve de novo
        if fee:
            cancellation.retain(db, b, fee)
        else:
            ledger.record_refund(db, b, b.subtotal_cents, b.fee_cents, b.payout_cents, b.equipment.owner_id)
        penalty = (b.subtotal_cents * settings.owner_cancel_penalty_bps + 5000) // 10000
        if who == "LOCADOR" and penalty:  # o cliente se programou: o locador que desiste paga multa a ele
            with user_lock(db, b.equipment.owner_id):  # dois cancelamentos ao mesmo tempo não usam o mesmo saldo
                _apply_owner_penalty(db, b, penalty, now)
                db.commit()
            payouts.dispatch_queued(db, now)
            db.refresh(b)
            return b
    db.commit()
    return b


def _apply_owner_penalty(db: Session, b: Booking, penalty: int, now: datetime) -> None:
    """Só repassa ao cliente o que sai do saldo do locador; o resto é dívida dele e crédito pendente
    do cliente, pago conforme os próximos repasses do locador (a plataforma não paga do próprio bolso)."""
    owner_id = b.equipment.owner_id
    collected = min(penalty, max(0, ledger.balance(db, owner_id)["available_cents"]))
    b.owner_penalty_cents = penalty
    ledger.record_owner_penalty(db, b, penalty, collected, owner_id)
    if collected:
        payouts.pay_compensation(db, b.customer_id, b.id, collected, now)


# ---------- Ciclo de vida ----------
from datetime import date  # noqa: E402

from ..timeutil import start_of_day_utc  # noqa: E402
from . import damage as damage_svc  # noqa: E402


_CHARGE_LABEL = {"DIARIAS_EXTRAS": "diárias extras", "HORAS_EXTRAS": "horas extras", "DANO": "dano", "PRORROGACAO": "prorrogação"}


def _request_charge(
    db: Session, b: Booking, kind: str, amount_cents: int, now: datetime, extend_to: date | None = None
) -> ChargeRequest:
    """Cobra do cliente depois da reserva. No simulado sai paga; com gateway, vai um link por e-mail.
    Se o meio de pagamento recusar, desfaz a transação e responde 402."""
    cr = ChargeRequest(booking_id=b.id, kind=kind, amount_cents=amount_cents, created_at=now, extend_to=extend_to)
    if extend_to is not None:
        cr.expires_at = now + timedelta(minutes=settings.pre_reservation_minutes)
    db.add(cr)
    db.flush()
    label = _CHARGE_LABEL[kind]
    charge = get_provider().create_charge(
        amount_cents=amount_cents, description=f"IronRent: {label} da locação #{b.id}", ref=f"charge:{cr.id}",
        customer=_customer(b.customer),
    )
    if charge.status == "RECUSADA":
        db.rollback()
        raise _fail(status.HTTP_402_PAYMENT_REQUIRED, charge.message)
    cr.payment_id = charge.id
    if charge.status == "PAGA":
        cr.status, cr.paid_at = "PAGA", now
    else:
        cr.payment_url = charge.url
        if extend_to is not None:
            mail.send(
                b.customer.email, f"Pague a prorrogação: locação #{b.id}",
                f"Olá, {b.customer.name}.\n\nPara ficar com {b.equipment.name} até {extend_to:%d/%m/%Y}, pague "
                f"{money(amount_cents)} em até {settings.pre_reservation_minutes} minutos:\n{charge.url}\n\n"
                "Depois desse prazo, os dias voltam a ficar livres para outros clientes.",
            )
            return cr
        mail.send(
            b.customer.email, f"Pagamento de {label}: locação #{b.id}",
            f"Olá, {b.customer.name}.\n\nFicou {money(amount_cents)} de {label} na locação de {b.equipment.name}. "
            f"Pague pelo link:\n{charge.url}\n\nDetalhes e prazo para contestar: {mail.link(f'/booking/{b.id}')}",
        )
    return cr


def on_charge_paid(db: Session, cr: ChargeRequest, now: datetime) -> None:
    """Webhook: cobrança posterior paga. Se tinha sido cancelada (cobrança revertida), devolve."""
    b = db.get(Booking, cr.booking_id)
    assert b is not None
    if cr.kind == "PRORROGACAO" and cr.status in ("PENDENTE", "EXPIRADA"):
        _on_extension_paid(db, b, cr, now)
        return
    if cr.status == "PENDENTE":
        cr.status, cr.paid_at, cr.payment_url = "PAGA", now, None
        db.flush()
        _release_if_settled(db, b, now)
        db.commit()
    elif cr.status == "CANCELADA" and cr.payment_id:
        result = get_provider().refund(cr.payment_id, cr.amount_cents)
        if not result.ok:
            db.rollback()
            raise _fail(status.HTTP_502_BAD_GATEWAY, result.message)
        cr.status = "ESTORNADA"
        db.commit()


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


def start(db: Session, b: Booking, user: User, now: datetime, meter_start: float | None = None) -> Booking:
    _require_owner(b, user)
    if b.status != "PAGA":
        raise _fail(status.HTTP_409_CONFLICT, "A retirada só pode ser registrada em locações pagas.")
    if today_br(now) < b.start_date:
        raise _fail(status.HTTP_409_CONFLICT, "A retirada só pode ser registrada a partir da data de início.")
    reading = hours.check_pickup(b, meter_start)
    transition(db, b, ("PAGA",), "EM_ANDAMENTO", started_at=now, meter_start_tenths=reading)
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
    if now >= cancellation.no_show_deadline(b):
        raise _fail(
            status.HTTP_409_CONFLICT,
            f"O prazo para registrar o não comparecimento acabou {settings.no_show_deadline_days} dias depois do fim "
            "da locação. Se houve problema, abra um chamado.",
        )
    transition(
        db, b, ("PAGA",), "CANCELADA", cancelled_by="NO_SHOW",
        charge_contest_until=now + timedelta(hours=settings.charge_contest_hours),
    )
    # O cliente perde a primeira diária; o repasse dela espera o prazo de contestação.
    first_sub, first_fee, first_payout = engine.quote(b.daily_rate_cents, 1, b.units, b.fee_bps)
    owner_id = b.equipment.owner_id
    _refund_or_fail(db, b.payment_id or "", b.subtotal_cents - first_sub)
    b.payment_refunded_at = now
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
        b.extra_payment_id = _request_charge(db, b, "DIARIAS_EXTRAS", sub, now).payment_id
        ledger.record_rental_charge(db, b, sub, fee, payout, b.equipment.owner_id)
        if contestable:
            b.charge_contest_until = now + timedelta(hours=settings.charge_contest_hours)
    unused = max(0, (b.end_date - returned).days)
    if unused and settings.refund_unused_days:
        _refund_unused(db, b, unused)
        b.unused_days += unused
        b.unused_refund_cents += engine.quote(b.daily_rate_cents, unused, b.units, b.fee_bps)[0]


def _apply_hours(db: Session, b: Booking, end_tenths: int, returned: date, now: datetime, contestable: bool = True) -> None:
    """Leitura da devolução: cobra as horas além da franquia. Lançada só pelo locador, o cliente pode contestar."""
    b.meter_end_tenths = end_tenths
    extra, cents = hours.excess(b, end_tenths, returned)
    b.extra_hours_tenths, b.extra_hours_cents = extra, cents
    if cents:
        _request_charge(db, b, "HORAS_EXTRAS", cents, now)
        ledger.record_rental_charge(db, b, *cancellation.split(b, cents), b.equipment.owner_id)
        if contestable:
            b.charge_contest_until = now + timedelta(hours=settings.charge_contest_hours)


def _lower_hours(db: Session, b: Booking, end_tenths: int, returned: date, now: datetime) -> None:
    """Contestação revertida: recalcula as horas extras com a leitura corrigida. Nunca cobra mais que antes."""
    extra, cents = hours.excess(b, end_tenths, returned)
    if cents >= b.extra_hours_cents:
        return
    diff = b.extra_hours_cents - cents
    cr = db.scalar(select(ChargeRequest).where(
        ChargeRequest.booking_id == b.id, ChargeRequest.kind == "HORAS_EXTRAS", ChargeRequest.status.in_(("PENDENTE", "PAGA"))
    ).order_by(ChargeRequest.id.desc()))
    owner_id = b.equipment.owner_id
    if cr is not None and cr.status == "PENDENTE":
        # Ainda não paga: cancela o link e, se sobrar hora extra, emite outro com o valor novo.
        get_provider().cancel_charge(cr.payment_id or "")
        cr.status, cr.payment_url = "CANCELADA", None
        ledger.record_refund(db, b, *cancellation.split(b, cr.amount_cents), owner_id)
        if cents:
            _request_charge(db, b, "HORAS_EXTRAS", cents, now)
            ledger.record_rental_charge(db, b, *cancellation.split(b, cents), owner_id)
    elif cr is not None:
        _refund_or_fail(db, cr.payment_id or "", diff)
        cr.refunded_cents += diff
        ledger.record_refund(db, b, *cancellation.split(b, diff), owner_id)
    b.meter_end_tenths, b.extra_hours_tenths, b.extra_hours_cents = end_tenths, extra, cents


def _refund_unused(db: Session, b: Booking, days: int) -> None:
    """Diárias não usadas voltam primeiro dos pagamentos de prorrogação (a mais recente antes) e só depois
    do pagamento original: cada estorno sai do pagamento que de fato cobriu aqueles dias."""
    per_day = b.daily_rate_cents * b.units
    owner_id = b.equipment.owner_id
    for cr in db.scalars(select(ChargeRequest).where(
        ChargeRequest.booking_id == b.id, ChargeRequest.kind == "PRORROGACAO", ChargeRequest.status == "PAGA"
    ).order_by(ChargeRequest.extend_to.desc(), ChargeRequest.id.desc())).all():
        take = min(days, (cr.amount_cents - cr.refunded_cents) // per_day)
        if take <= 0:
            continue
        sub, fee, payout = engine.quote(b.daily_rate_cents, take, b.units, b.fee_bps)
        _refund_or_fail(db, cr.payment_id or "", sub)
        cr.refunded_cents += sub
        ledger.record_refund(db, b, sub, fee, payout, owner_id)
        days -= take
    if days > 0:
        _refund_days(db, b, days)


def _refund_days(db: Session, b: Booking, days: int, payment_id: str | None = None) -> None:
    sub, fee, payout = engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)
    _refund_or_fail(db, payment_id or b.payment_id or "", sub)
    ledger.record_refund(db, b, sub, fee, payout, b.equipment.owner_id)


def _payouts_settled(db: Session, b: Booking, now: datetime) -> bool:
    """Repasse liberável: sem contestação aberta, sem prazo de contestação correndo e sem cobrança por pagar."""
    if b.charge_contest == "ABERTA":
        return False
    if db.scalar(select(func.count()).select_from(ChargeRequest).where(
        ChargeRequest.booking_id == b.id, ChargeRequest.status == "PENDENTE"
    )):
        return False
    if b.cancel_fee_until is not None and now < b.cancel_fee_until:
        return False  # retenção de cancelamento: as datas ainda podem ser alugadas de novo
    return not (b.charge_contest is None and b.charge_contest_until is not None and now <= b.charge_contest_until)


def _release_if_settled(db: Session, b: Booking, now: datetime) -> None:
    if b.status in ("CONCLUIDA", "CANCELADA") and _payouts_settled(db, b, now):
        ledger.release_payouts(db, b)
        # Repasse liberado reduz a dívida de multa do locador: o que ela cobre vai ao cliente. Sob a trava
        # do locador, duas liberações ao mesmo tempo não pagam a mesma multa; o PIX entra na fila e sai
        # depois de gravado (dispatch_queued), nunca numa leitura de página.
        with user_lock(db, b.equipment.owner_id):
            for customer_id, booking_id, amount in ledger.pay_pending_compensations(db, b.equipment.owner_id):
                payouts.pay_compensation(db, customer_id, booking_id, amount, now)


def settle_contest_windows(db: Session, now: datetime) -> None:
    """Prazos de contestação vencidos sem contestação: encerra e libera o repasse."""
    rows = db.scalars(
        select(Booking).where(
            Booking.charge_contest.is_(None), Booking.charge_contest_until.is_not(None), Booking.charge_contest_until < now
        )
    ).all()
    held = db.scalars(select(Booking).where(Booking.cancel_fee_until.is_not(None), Booking.cancel_fee_until <= now)).all()
    for b in held:
        # Período da locação cancelada acabou: devolve a parte realugada e o resto é do locador.
        # Atômico, acontece uma vez. Espera enquanto houver locação paga nas datas e ainda não retirada.
        if cancellation.waiting(db, b, now):
            continue
        result = db.execute(
            update(Booking).where(Booking.id == b.id, Booking.cancel_fee_until.is_not(None))
            .values(cancel_fee_until=None).execution_options(synchronize_session=False)
        )
        db.refresh(b)
        if result.rowcount != 1:
            continue
        try:
            cancellation.settle(db, b, now)
        except cancellation.RefundRefused as exc:
            # Não repete: a equipe confere no gateway e devolve à mão. O repasse do locador fica retido.
            db.commit()
            log.error("Devolução da retenção da locação %s não confirmada: %s", b.id, exc)
            if settings.admin_email:
                mail.send(settings.admin_email, f"Devolução de retenção não confirmada: locação #{b.id}",
                          f"O estorno da retenção do cancelamento da locação #{b.id} não foi confirmado ({exc}). "
                          "Confira no painel do Asaas se saiu; se não saiu, devolva à mão. O repasse dessa "
                          "retenção ao locador ficou retido.")
            continue
        _release_if_settled(db, b, now)
        db.commit()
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
    if rows or held:
        db.commit()


def _conclude(db: Session, b: Booking, damage_cents: int, damage_status: str, now: datetime) -> None:
    if damage_cents:
        cr = _request_charge(db, b, "DANO", damage_cents, now)
        ledger.record_damage(db, b, damage_cents, b.equipment.owner_id, available=cr.status == "PAGA")
    b.damage_amount_cents = damage_cents
    b.damage_status = damage_status
    _release_if_settled(db, b, now)


def waive_charge(db: Session, cr: ChargeRequest, admin: User, now: datetime) -> Booking:
    """Admin encerra uma cobrança que o cliente não paga: cancela o link, desfaz os lançamentos e solta o repasse
    do resto da locação. O valor perdoado não chega ao locador (a IronRent não o recebeu)."""
    b = db.get(Booking, cr.booking_id)
    assert b is not None
    require_neutral_admin(b, admin)
    if cr.kind == "PRORROGACAO":
        raise _fail(status.HTTP_409_CONFLICT, "Prorrogação não paga vence sozinha em minutos; não há o que encerrar.")
    if cr.status != "PENDENTE":
        raise _fail(status.HTTP_409_CONFLICT, "Esta cobrança já foi paga ou encerrada.")
    if b.charge_contest == "ABERTA":
        raise _fail(status.HTTP_409_CONFLICT, "Há uma contestação aberta nesta locação: decida a contestação primeiro.")
    if cr.kind == "DIARIAS_EXTRAS":
        sub, fee, payout = engine.quote(b.daily_rate_cents, b.extra_days, b.units, b.fee_bps)
        if sub != cr.amount_cents:
            raise _fail(status.HTTP_409_CONFLICT, "O valor da cobrança não bate com as diárias extras da locação.")
    # Atômico: perdão repetido, ou pagamento confirmado no mesmo instante, não desfaz duas vezes.
    result = db.execute(
        update(ChargeRequest)
        .where(ChargeRequest.id == cr.id, ChargeRequest.status == "PENDENTE")
        .values(status="CANCELADA", payment_url=None)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise _fail(status.HTTP_409_CONFLICT, "Esta cobrança já foi paga ou encerrada.")
    db.refresh(cr)
    get_provider().cancel_charge(cr.payment_id or "")  # se for paga depois, o webhook devolve (on_charge_paid)
    owner_id = b.equipment.owner_id
    if cr.kind == "DIARIAS_EXTRAS":
        ledger.record_refund(db, b, sub, fee, payout, owner_id)
        b.extra_subtotal_cents -= sub
        b.extra_days = 0
    elif cr.kind == "HORAS_EXTRAS":
        ledger.record_refund(db, b, *cancellation.split(b, cr.amount_cents), owner_id)
        b.extra_hours_cents, b.extra_hours_tenths = 0, 0
    elif cr.kind == "DANO":
        ledger.waive_damage(db, b, cr.amount_cents, owner_id)
    _release_if_settled(db, b, now)
    db.commit()
    _tell_both(
        b, f"Cobrança encerrada: locação #{b.id}",
        f"A IronRent encerrou a cobrança de {_CHARGE_LABEL[cr.kind]} de {money(cr.amount_cents)} na locação de "
        f"{b.equipment.name}, que não foi paga. O link de pagamento deixa de valer e o valor não será cobrado nem repassado.",
    )
    return b


def _tell_both(b: Booking, subject: str, text: str) -> None:
    """Avisa cliente e locador da mesma decisão, cada um pelo nome."""
    for person in (b.customer, b.equipment.owner):
        mail.send(person.email, subject, f"Olá, {person.name}.\n\n{text}\n\nDetalhes: {mail.link(f'/booking/{b.id}')}")


def register_return(
    db: Session, b: Booking, user: User, items: list, returned_date: date | None, now: datetime, meter_end: float | None = None
) -> Booking:
    _require_owner(b, user)
    if b.status != "EM_ANDAMENTO":
        raise _fail(status.HTTP_409_CONFLICT, "Só locações em andamento podem ter a devolução registrada.")
    damage_svc.validate_items(b, items)
    returned = returned_date or today_br(now)
    _check_return_date(b, returned, now)
    reading = hours.check_return(b, meter_end, returned)
    amount = damage_svc.amount_for(b, [it.pct_bps for it in items])
    transition(db, b, ("EM_ANDAMENTO",), "CONCLUIDA" if amount == 0 else "DEVOLVIDA")
    _drop_pending_extension(db, b)
    _apply_return(db, b, returned, now)
    if reading is not None:
        _apply_hours(db, b, reading, returned, now)
    damage_svc.replace_items(b, items)
    if amount == 0:
        _conclude(db, b, 0, "NENHUM", now)
    else:
        b.damage_status = "PENDENTE"
        b.damage_amount_cents = amount
    db.commit()
    if amount:
        mail.send(
            b.customer.email, f"Dano registrado na devolução: locação #{b.id}",
            f"Olá, {b.customer.name}.\n\n{b.equipment.owner.name} registrou dano de {money(amount)} na devolução de "
            f"{b.equipment.name}. Veja as fotos e a descrição, e aceite ou conteste pela página da locação:\n"
            f"{mail.link(f'/booking/{b.id}')}\n\nSe contestar, a IronRent decide com as fotos da retirada e da devolução.",
        )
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
    _drop_pending_extension(db, b)
    db.commit()
    return b


def require_neutral_admin(b: Booking, admin: User) -> None:
    if admin.id in (b.customer_id, b.equipment.owner_id):
        raise _fail(status.HTTP_403_FORBIDDEN, "Você participa desta locação; outra pessoa da administração precisa decidir.")


def resolve_dispute(
    db: Session, b: Booking, admin: User, items: list, returned_date: date | None, now: datetime, meter_end: float | None = None
) -> Booking:
    require_neutral_admin(b, admin)
    if b.status != "EM_DISPUTA":
        raise _fail(status.HTTP_409_CONFLICT, "Esta locação não está em disputa.")
    damage_svc.validate_items(b, items)
    needs_return = b.returned_date is None  # disputa aberta pelo cliente sem devolução registrada
    if needs_return:
        if returned_date is None:
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe a data em que o equipamento foi devolvido.")
        _check_return_date(b, returned_date, now)
        reading = hours.check_return(b, meter_end, returned_date)  # retirada com horímetro: a leitura é obrigatória
    amount = damage_svc.amount_for(b, [it.pct_bps for it in items])
    # A transição atômica vem antes de qualquer cobrança: decisão repetida ou concorrente não cobra de novo.
    transition(db, b, ("EM_DISPUTA",), "CONCLUIDA")
    if needs_return:
        _apply_return(db, b, returned_date, now, contestable=False)
        if reading is not None:
            _apply_hours(db, b, reading, returned_date, now, contestable=False)
    damage_svc.replace_items(b, items)
    _conclude(db, b, amount, "DECIDIDO" if amount or b.damage_status == "CONTESTADO" else "NENHUM", now)
    db.commit()
    _tell_both(
        b, f"Disputa decidida: locação #{b.id}",
        f"A IronRent decidiu a disputa da locação de {b.equipment.name}: "
        + (f"dano de {money(amount)}, cobrado do cliente e repassado ao locador." if amount else "sem cobrança de dano."),
    )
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


def resolve_charge(
    db: Session, b: Booking, admin: User, uphold: bool, returned_date: date | None, now: datetime, meter_end: float | None = None
) -> Booking:
    require_neutral_admin(b, admin)
    if b.charge_contest != "ABERTA":
        raise _fail(status.HTTP_409_CONFLICT, "Não há contestação de cobrança aberta nesta locação.")
    no_show = b.cancelled_by == "NO_SHOW"
    new_meter = hours.to_tenths(meter_end) if meter_end is not None else None
    if not uphold and not no_show:
        date_ok = returned_date is not None and b.start_date <= returned_date < (b.returned_date or b.start_date)
        meter_ok = (new_meter is not None and b.meter_end_tenths is not None
                    and (b.meter_start_tenths or 0) <= new_meter < b.meter_end_tenths)
        if (returned_date is not None and not date_ok) or (new_meter is not None and not meter_ok) or not (date_ok or meter_ok):
            raise _fail(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Para reverter, informe a data real da devolução (antes da registrada pelo locador) "
                "ou a leitura correta do horímetro (menor que a registrada).",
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
            if returned_date is not None:
                _correct_return_date(db, b, returned_date, now)
            if b.meter_end_tenths is not None and b.returned_date is not None:
                _lower_hours(db, b, new_meter if new_meter is not None else b.meter_end_tenths, b.returned_date, now)
    _release_if_settled(db, b, now)
    db.commit()
    what = "não comparecimento" if no_show else ("horas extras" if b.extra_hours_tenths or meter_end is not None else "diárias extras")
    _tell_both(
        b, f"Contestação decidida: locação #{b.id}",
        f"A IronRent decidiu a contestação da cobrança de {what} na locação de {b.equipment.name}: "
        + ("cobrança mantida." if uphold else "cobrança revertida; o valor volta ao cliente pelo mesmo meio de pagamento."),
    )
    return b


def _correct_return_date(db: Session, b: Booking, returned: date, now: datetime) -> None:
    """Data de devolução corrigida para antes: devolve as diárias extras e, se for o caso, as não usadas."""
    new_extra = max(0, (returned - b.end_date).days)
    if b.extra_days > new_extra:
        days = b.extra_days - new_extra
        extra_charge = db.scalar(select(ChargeRequest).where(
            ChargeRequest.booking_id == b.id, ChargeRequest.kind == "DIARIAS_EXTRAS", ChargeRequest.status == "PENDENTE"
        ))
        if extra_charge is not None:
            # ainda não paga: cancela a cobrança em vez de reembolsar; sobrando dias, emite outra com o valor novo
            get_provider().cancel_charge(extra_charge.payment_id or "")
            extra_charge.status, extra_charge.payment_url = "CANCELADA", None
            sub, fee, payout = engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)
            ledger.record_refund(db, b, sub, fee, payout, b.equipment.owner_id)
            if new_extra:
                rest = engine.quote(b.daily_rate_cents, new_extra, b.units, b.fee_bps)[0]
                b.extra_payment_id = _request_charge(db, b, "DIARIAS_EXTRAS", rest, now).payment_id
        else:
            _refund_days(db, b, days, payment_id=b.extra_payment_id)  # as extras foram outra cobrança
        b.extra_subtotal_cents -= engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)[0]
        b.extra_days = new_extra
    new_unused = max(0, (b.end_date - returned).days)
    if settings.refund_unused_days and new_unused > b.unused_days:
        days = new_unused - b.unused_days
        _refund_unused(db, b, days)
        b.unused_days = new_unused
        b.unused_refund_cents += engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)[0]
    b.returned_date = returned


# ---------- Prorrogação ----------


def _pending_extension(db: Session, b: Booking) -> ChargeRequest | None:
    return db.scalar(select(ChargeRequest).where(
        ChargeRequest.booking_id == b.id, ChargeRequest.kind == "PRORROGACAO", ChargeRequest.status == "PENDENTE"
    ))


def _drop_pending_extension(db: Session, b: Booking) -> None:
    """Máquina devolvida: a prorrogação que não foi paga perde o sentido. Se o pagamento chegar mesmo
    assim, on_charge_paid devolve (cobrança CANCELADA)."""
    cr = _pending_extension(db, b)
    if cr is not None:
        get_provider().cancel_charge(cr.payment_id or "")
        cr.status, cr.payment_url = "CANCELADA", None


def _extension_blocker(db: Session, eq: Equipment, b: Booking, new_end: date, now: datetime) -> str | None:
    """Motivo para não prorrogar até new_end, ou None. Diz até quando dá, se der para algum dia."""
    today = today_br(now)
    first = max(b.end_date, today) + timedelta(days=1)
    s, e = first.toordinal(), new_end.toordinal()
    if s > e:
        return None  # devolução atrasada: os dias já estão com o cliente
    windows = availability.windows_of(eq)
    spans = availability.occupying(db, eq.id, today, exclude_booking_id=b.id)
    free = engine.free_units(eq.units, windows, spans, s, e)
    blocked = next((i for i, f in enumerate(free) if f < b.units), None)
    if blocked is None:
        return None
    day = date.fromordinal(s + blocked)
    busy = engine.free_units(eq.units, windows, [], s + blocked, s + blocked)[0] >= b.units
    reason = (f"A máquina já está reservada por outro cliente a partir de {day:%d/%m/%Y}." if busy
              else f"O locador não liberou a máquina para {day:%d/%m/%Y}.")
    if blocked:
        reason += f" Dá para prorrogar até {day - timedelta(days=1):%d/%m/%Y}."
    return reason


def extend(db: Session, b: Booking, user: User, new_end: date, now: datetime) -> Booking:
    """Cliente pede mais dias com a máquina na obra. Vaga conferida sob a mesma trava da reserva; o prazo
    só muda com o pagamento, e enquanto ele não chega os dias ficam guardados por pre_reservation_minutes."""
    _require_customer(b, user)
    if b.status != "EM_ANDAMENTO":
        raise _fail(status.HTTP_409_CONFLICT, "Só dá para prorrogar uma locação em andamento, com a máquina já retirada.")
    if new_end <= b.end_date:
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"A nova data de devolução precisa ser depois de {b.end_date:%d/%m/%Y}.")
    if (new_end - b.start_date).days + 1 > MAX_RENTAL_DAYS:
        raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Locações de até {MAX_RENTAL_DAYS} dias.")
    availability.expire_stale(db, now)
    with _booking_lock:
        eq = db.scalar(select(Equipment).where(Equipment.id == b.equipment_id).with_for_update())
        assert eq is not None
        db.refresh(b)
        if b.status != "EM_ANDAMENTO":
            raise _fail(status.HTTP_409_CONFLICT, "Só dá para prorrogar uma locação em andamento, com a máquina já retirada.")
        if new_end <= b.end_date:  # outro pedido igual acabou de prorrogar até lá
            raise _fail(status.HTTP_409_CONFLICT, f"A locação já vai até {b.end_date:%d/%m/%Y}.")
        if _pending_extension(db, b) is not None:
            raise _fail(status.HTTP_409_CONFLICT,
                        "Já há uma prorrogação aguardando pagamento. Pague pelo link ou espere o prazo dela vencer.")
        if not engine.fits(eq.units, availability.windows_of(eq), [], b.start_date.toordinal(), new_end.toordinal(), b.units):
            raise _fail(status.HTTP_422_UNPROCESSABLE_CONTENT,
                        "A nova data está fora das datas que o locador liberou para esta máquina.")
        blocker = _extension_blocker(db, eq, b, new_end, now)
        if blocker:
            raise _fail(status.HTTP_409_CONFLICT, blocker)
        days = (new_end - b.end_date).days
        sub = engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps)[0]
        cr = _request_charge(db, b, "PRORROGACAO", sub, now, extend_to=new_end)
        if cr.status == "PAGA" and not _apply_extension(db, b, cr, now):
            db.rollback()
            raise _fail(status.HTTP_409_CONFLICT, "O status desta locação mudou. Atualize a página e tente de novo.")
        db.commit()
    db.refresh(b)
    if b.end_date == new_end:
        _tell_both(b, f"Locação prorrogada: #{b.id}",
                   f"A locação de {b.equipment.name} foi prorrogada até {new_end:%d/%m/%Y}.")
    return b


def _apply_extension(db: Session, b: Booking, cr: ChargeRequest, now: datetime) -> bool:
    """Prorrogação paga: muda a data final, uma vez só. Falso se a locação já não está em andamento."""
    days = cr.amount_cents // (b.daily_rate_cents * b.units)
    old_end = cr.extend_to - timedelta(days=days)  # type: ignore[operator]
    result = db.execute(
        update(Booking)
        .where(Booking.id == b.id, Booking.status == "EM_ANDAMENTO", Booking.end_date == old_end)
        .values(end_date=cr.extend_to, extended_days=Booking.extended_days + days)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        return False
    db.refresh(b)
    ledger.record_rental_charge(db, b, *engine.quote(b.daily_rate_cents, days, b.units, b.fee_bps), b.equipment.owner_id)
    cancellation.record_rebooking(db, b, now, old_end + timedelta(days=1), cr.extend_to)  # os dias a mais também ocupam
    return True


def _on_extension_paid(db: Session, b: Booking, cr: ChargeRequest, now: datetime) -> None:
    """Webhook: a prorrogação foi paga. Paga depois do prazo, só vale se os dias ainda estiverem livres;
    senão o dinheiro volta, como no pagamento atrasado da reserva."""
    availability.expire_stale(db, now)
    with _booking_lock:
        eq = db.scalar(select(Equipment).where(Equipment.id == b.equipment_id).with_for_update())
        assert eq is not None
        db.refresh(cr)
        if cr.status not in ("PENDENTE", "EXPIRADA"):
            return  # outro evento do mesmo pagamento chegou antes
        room = cr.status == "PENDENTE" or _extension_blocker(db, eq, b, cr.extend_to, now) is None  # type: ignore[arg-type]
        if room and _apply_extension(db, b, cr, now):
            cr.status, cr.paid_at, cr.payment_url = "PAGA", now, None
            db.commit()
            _tell_both(b, f"Locação prorrogada: #{b.id}",
                       f"A locação de {b.equipment.name} foi prorrogada até {cr.extend_to:%d/%m/%Y}.")
            return
        result = get_provider().refund(cr.payment_id or "", cr.amount_cents)
        if not result.ok:
            db.rollback()
            raise _fail(status.HTTP_502_BAD_GATEWAY, result.message)  # o gateway reenvia o evento depois
        cr.status, cr.payment_url = "ESTORNADA", None
        db.commit()
    mail.send(
        b.customer.email, f"Prorrogação devolvida: locação #{b.id}",
        f"Olá, {b.customer.name}.\n\nO pagamento da prorrogação de {b.equipment.name} chegou depois do prazo, "
        "e os dias já não estavam livres. Devolvemos o valor inteiro pelo mesmo meio de pagamento.",
    )
