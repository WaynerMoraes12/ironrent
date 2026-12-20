"""Dinheiro que sai da plataforma por PIX: saque do locador e multa paga ao cliente.

Ordem que protege o dinheiro: o PIX nasce como linha FILA (gravada junto com a decisão, sob a trava
de quem paga); depois é reservado como PENDENTE e gravado; só então o Asaas é chamado. Assim a
validação do Asaas encontra a linha, e uma queda depois do pedido não deixa PIX sem registro.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import mail
from ..config import settings
from ..locks import user_lock
from ..models import Payout, User
from ..payments import get_provider
from ..text import money

WAITING_KEY = "AGUARDANDO_CHAVE"
QUEUED = "FILA"


def withdrawn_cents(db: Session, user_id: int) -> int:
    """Saques que saíram ou estão saindo (os que falharam voltam ao saldo)."""
    return int(db.scalar(
        select(func.coalesce(func.sum(Payout.amount_cents), 0))
        .where(Payout.user_id == user_id, Payout.kind == "SAQUE", Payout.status != "FALHOU")
    ))


def _queue(db: Session, p: Payout) -> None:
    """Põe o PIX na fila com a chave atual da pessoa. Sem chave PIX, fica aguardando uma."""
    user = db.get(User, p.user_id)
    assert user is not None
    if not user.pix_key or not user.pix_key_type:
        p.status = WAITING_KEY
        return
    p.pix_key, p.pix_key_type, p.status = user.pix_key, user.pix_key_type, QUEUED


def dispatch(db: Session, payout_id: int, now: datetime) -> Payout | None:
    """Manda um PIX da fila: reserva (FILA → PENDENTE, gravado) e só então pede ao Asaas.
    Devolve None se outra requisição já o reservou."""
    claimed = db.execute(
        update(Payout).where(Payout.id == payout_id, Payout.status == QUEUED).values(status="PENDENTE")
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    if not claimed:
        return None
    p = db.get(Payout, payout_id, populate_existing=True)
    assert p is not None
    t = get_provider().transfer(
        amount_cents=p.amount_cents, pix_key=p.pix_key or "", pix_key_type=p.pix_key_type or "", ref=f"payout:{p.id}",
        description="Saque IronRent" if p.kind == "SAQUE" else "Multa por cancelamento (IronRent)",
    )
    # Só mexe se ninguém resolveu antes (o webhook do Asaas pode chegar antes desta resposta).
    db.execute(
        update(Payout).where(Payout.id == p.id, Payout.status == "PENDENTE").values(
            status=t.status, transfer_id=func.coalesce(Payout.transfer_id, t.id or None),
            fail_reason=(t.message or None) if t.status == "FALHOU" else None,
            done_at=now if t.status == "CONCLUIDO" else None,
        ).execution_options(synchronize_session=False)
    )
    db.commit()
    p = db.get(Payout, payout_id, populate_existing=True)
    assert p is not None
    if p.status == "FALHOU":
        user = db.get(User, p.user_id)
        assert user is not None
        _notify_failed(p, user)
    return p


def dispatch_queued(db: Session, now: datetime) -> int:
    """Manda o que está na fila (multas liberadas e o que uma queda deixou para trás)."""
    ids = list(db.scalars(select(Payout.id).where(Payout.status == QUEUED).order_by(Payout.id)))
    return sum(1 for pid in ids if dispatch(db, pid, now) is not None)


def request_withdrawal(db: Session, user: User, amount_cents: int, now: datetime) -> Payout:
    from . import ledger  # import local: ledger usa withdrawn_cents

    if amount_cents < settings.min_withdrawal_cents:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"O saque mínimo é {money(settings.min_withdrawal_cents)}.")
    if not user.pix_key:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cadastre sua chave PIX em Minha conta para sacar.")
    with user_lock(db, user.id):  # dois pedidos ao mesmo tempo não sacam o mesmo saldo
        available = ledger.balance(db, user.id)["available_cents"]
        if amount_cents > available:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Saldo disponível para saque: {money(max(0, available))}.")
        p = Payout(user_id=user.id, kind="SAQUE", amount_cents=amount_cents, created_at=now)
        db.add(p)
        _queue(db, p)
        db.commit()  # registrado (e fora do saldo) antes de o PIX ser pedido
    return dispatch(db, p.id, now) or p


def pay_compensation(db: Session, customer_id: int, booking_id: int, amount_cents: int, now: datetime) -> Payout:
    """Multa do locador que chega ao cliente: entra na fila junto com a decisão (quem grava manda depois,
    com dispatch_queued). Sem chave PIX, espera e avisa o cliente."""
    p = Payout(user_id=customer_id, booking_id=booking_id, kind="MULTA", amount_cents=amount_cents, created_at=now)
    db.add(p)
    _queue(db, p)
    if p.status == WAITING_KEY:
        user = db.get(User, customer_id)
        assert user is not None
        mail.send(
            user.email, "Você tem um valor a receber no IronRent",
            f"Olá, {user.name}.\n\nO locador cancelou sua locação paga e você tem {money(amount_cents)} de multa a "
            f"receber. Para receber por PIX, cadastre sua chave PIX em Minha conta:\n{mail.link('/conta')}",
        )
    return p


def retry_waiting(db: Session, user: User, now: datetime) -> None:
    """Chave PIX nova ou corrigida: manda o que estava esperando (multas sem chave ou que falharam)."""
    retry = (WAITING_KEY, "FALHOU")
    with user_lock(db, user.id):
        ids = list(db.scalars(select(Payout.id).where(
            Payout.user_id == user.id, Payout.kind == "MULTA", Payout.status.in_(retry)
        )))
        queued = []
        for pid in ids:
            # Reserva a linha (vai para a fila com a chave nova): outra requisição que chegue agora não pega.
            claimed = db.execute(
                update(Payout).where(Payout.id == pid, Payout.status.in_(retry))
                .values(status=QUEUED, pix_key=user.pix_key, pix_key_type=user.pix_key_type, fail_reason=None)
                .execution_options(synchronize_session=False)
            ).rowcount
            if claimed:
                queued.append(pid)
        db.commit()
    for pid in queued:
        dispatch(db, pid, now)


def _notify_failed(p: Payout, user: User) -> None:
    what = "Seu saque" if p.kind == "SAQUE" else "O pagamento da multa"
    mail.send(
        user.email, f"{what} não foi concluído",
        f"Olá, {user.name}.\n\n{what} de {money(p.amount_cents)} não foi concluído"
        f"{': ' + p.fail_reason if p.fail_reason else '.'}\n\nConfira sua chave PIX em Minha conta e tente de novo:\n"
        f"{mail.link('/conta')}" + ("\n\nO valor voltou para o seu saldo." if p.kind == "SAQUE" else ""),
    )


def settle(db: Session, payout_id: int, done: bool, reason: str | None, now: datetime) -> Payout:
    """Admin resolve uma transferência que ficou sem resposta, conforme o painel do meio de pagamento."""
    values = {"status": "CONCLUIDO", "done_at": now} if done else {"status": "FALHOU", "fail_reason": reason}
    result = db.execute(
        update(Payout).where(Payout.id == payout_id, Payout.status == "PENDENTE").values(**values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Só transferências em andamento podem ser resolvidas aqui.")
    db.commit()
    p = db.get(Payout, payout_id)
    assert p is not None
    db.refresh(p)
    if p.status == "FALHOU":
        user = db.get(User, p.user_id)
        assert user is not None
        _notify_failed(p, user)
    return p


def _find(db: Session, transfer: dict) -> Payout | None:
    ref = str(transfer.get("externalReference") or "")
    if ref.startswith("payout:") and ref[7:].isdigit():
        p = db.get(Payout, int(ref[7:]))
        if p is not None and (p.transfer_id is None or p.transfer_id == transfer.get("id")):
            return p
    return None


def on_transfer_event(db: Session, event: str, transfer: dict, now: datetime) -> None:
    p = _find(db, transfer)
    if p is None or p.status == "CONCLUIDO" or (p.status == "FALHOU" and event != "TRANSFER_DONE"):
        return  # desconhecida ou já resolvida (eventos podem chegar fora de ordem); se saiu, saiu
    p.transfer_id = p.transfer_id or transfer.get("id")
    if event == "TRANSFER_DONE":
        p.status, p.done_at = "CONCLUIDO", now
    elif event in ("TRANSFER_FAILED", "TRANSFER_CANCELLED"):
        p.status, p.fail_reason = "FALHOU", (transfer.get("failReason") or None)
    else:
        return
    db.commit()
    if p.status == "FALHOU":
        user = db.get(User, p.user_id)
        assert user is not None
        _notify_failed(p, user)


def validate_transfer(db: Session, transfer: dict) -> bool:
    """Webhook de validação de saque: só aprova transferência que nós pedimos, no valor pedido."""
    p = _find(db, transfer)
    if p is None or p.status != "PENDENTE":
        return False
    try:
        value_cents = round(float(transfer.get("value")) * 100)
    except (TypeError, ValueError):
        return False
    if value_cents != p.amount_cents:
        return False
    key = transfer.get("pixAddressKey")
    if key is not None and _same_key(str(key), p.pix_key or "") is False:
        return False  # chave de destino diferente da que a pessoa cadastrou
    if p.transfer_id is None:  # pedido sem resposta: guarda o id que o Asaas deu
        p.transfer_id = transfer.get("id")
        db.commit()
    return True


def _same_key(a: str, b: str) -> bool:
    """Mesma chave PIX, ignorando formatação (pontos, traços, +55, maiúsculas)."""
    def norm(k: str) -> str:
        k = k.strip().lower()
        if "@" in k or any(c.isalpha() for c in k):
            return k  # e-mail ou chave aleatória
        digits = "".join(c for c in k if c.isdigit())
        return digits[2:] if len(digits) in (12, 13) and digits.startswith("55") else digits
    return norm(a) == norm(b)
