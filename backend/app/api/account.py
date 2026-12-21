"""Minha conta: perfil (telefone, CPF/CNPJ, chave PIX) e recuperação de senha."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import idempotency, mail
from ..br import normalize_phone, normalize_pix, only_digits, valid_cpf_cnpj
from ..config import settings
from ..deps import current_user, get_db, get_now
from ..models import PasswordReset, Payout, User
from ..ratelimit import by_ip, by_user, check
from ..schemas import ForgotIn, PayoutOut, ProfileIn, ResetIn, UserOut, WithdrawalIn
from ..security import hash_password, verify_password
from ..services import payouts

router = APIRouter(tags=["conta"])


def _unprocessable(msg: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, msg)


def _key_end(key: str) -> str:
    return "•••" + key[-4:]


def _tell_pix_change(user: User) -> None:
    if user.pix_key:
        what = f"Sua chave PIX agora é {user.pix_key_type} terminada em {_key_end(user.pix_key)}."
    else:
        what = "Sua chave PIX foi apagada. Saques e multas esperam até você cadastrar outra."
    mail.send(
        user.email,
        "Sua chave PIX mudou",
        f"Olá, {user.name}.\n\n{what}\n\nSe não foi você, troque sua senha agora em {mail.link('/esqueci-senha')} "
        "e fale com a gente respondendo este e-mail.",
    )


@router.get("/me", response_model=UserOut)
def get_profile(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_profile(
    data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now),
):
    sent = data.model_fields_set
    old_pix = (user.pix_key, user.pix_key_type)
    new_pix = old_pix
    if "pix_key" in sent or "pix_key_type" in sent:
        key = data.pix_key if "pix_key" in sent else user.pix_key
        kind = data.pix_key_type if "pix_key_type" in sent else user.pix_key_type
        if not key:
            new_pix = (None, None)
        else:
            if not kind:
                raise _unprocessable("Informe o tipo da chave PIX.")
            try:
                new_pix = (normalize_pix(key, kind), kind)
            except ValueError as exc:
                raise _unprocessable(str(exc)) from exc
        if new_pix != old_pix:
            # Para onde vai o dinheiro só muda com a senha: o token sozinho (sessão esquecida aberta) não basta.
            # Conferida antes de qualquer outra mudança: check() grava a tentativa com commit.
            check(db, "pix_password", str(user.id))
            if not data.current_password or not verify_password(data.current_password, user.password_hash):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Senha atual incorreta. Ela é pedida para trocar a chave PIX.")
    if "name" in sent and data.name is not None:
        user.name = data.name.strip()
    if "phone" in sent:
        try:
            user.phone = normalize_phone(data.phone) if data.phone else None
        except ValueError as exc:
            raise _unprocessable(str(exc)) from exc
    if "cpf_cnpj" in sent:
        if data.cpf_cnpj and not valid_cpf_cnpj(data.cpf_cnpj):
            raise _unprocessable("CPF ou CNPJ inválido. Confira os números.")
        user.cpf_cnpj = only_digits(data.cpf_cnpj) if data.cpf_cnpj else None
    user.pix_key, user.pix_key_type = new_pix
    db.commit()
    if (user.pix_key, user.pix_key_type) != old_pix:
        _tell_pix_change(user)
        if user.pix_key:
            payouts.retry_waiting(db, user, now)  # multa que esperava a chave PIX sai agora
    return user


@router.post("/uploads/authorize", dependencies=[Depends(by_user("upload"))])
def authorize_upload(user: User = Depends(current_user)):
    """Chamada pelo serviço de envio direto ao Blob antes de cada token: confere o login e conta no limite
    de envios do usuário (o mesmo das rotas de anexo)."""
    return {"id": user.id}


@router.get("/me/withdrawals", response_model=list[PayoutOut])
def list_payouts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Saques (locador) e multas recebidas (cliente), do mais novo ao mais antigo."""
    return list(db.scalars(select(Payout).where(Payout.user_id == user.id).order_by(Payout.id.desc()).limit(200)))


@router.post("/me/withdrawals", response_model=PayoutOut, status_code=status.HTTP_201_CREATED)
def withdraw(
    data: WithdrawalIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return idempotency.run(
        db, user, idempotency_key, "POST /me/withdrawals", data, now,
        lambda: PayoutOut.model_validate(payouts.request_withdrawal(db, user, data.amount_cents, now)),
        status_code=status.HTTP_201_CREATED,
    )


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/auth/forgot", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(by_ip("forgot"))])
def forgot_password(data: ForgotIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    # Sempre 204: a resposta não revela se o e-mail tem conta.
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if user is not None:
        # Um link novo invalida os anteriores.
        db.execute(
            update(PasswordReset)
            .where(PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None))
            .values(used_at=now)
        )
        token = secrets.token_urlsafe(32)
        db.add(PasswordReset(
            user_id=user.id, token_hash=_token_hash(token),
            expires_at=now + timedelta(minutes=settings.password_reset_minutes), created_at=now,
        ))
        db.commit()
        mail.send(
            user.email,
            "Crie uma nova senha no IronRent",
            f"Olá, {user.name}.\n\nRecebemos um pedido para criar uma nova senha. Use o link abaixo em até "
            f"{settings.password_reset_minutes} minutos:\n\n{mail.link('/redefinir-senha?token=' + token)}\n\n"
            "Se não foi você, ignore este e-mail: sua senha continua a mesma.",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/auth/reset", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(data: ResetIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    reset = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == _token_hash(data.token)))
    if reset is None or reset.expires_at <= now:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Link inválido ou expirado. Peça um novo.")
    # Marca como usado só se ainda não foi: dois envios simultâneos não trocam a senha duas vezes.
    claimed = db.execute(
        update(PasswordReset).where(PasswordReset.id == reset.id, PasswordReset.used_at.is_(None)).values(used_at=now)
    ).rowcount
    if claimed != 1:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Link inválido ou expirado. Peça um novo.")
    user = db.get(User, reset.user_id)
    assert user is not None
    user.password_hash = hash_password(data.password)
    user.token_version = (user.token_version or 0) + 1  # derruba as sessões abertas
    db.commit()
    mail.send(user.email, "Sua senha do IronRent foi trocada",
              f"Olá, {user.name}.\n\nSua senha acabou de ser trocada. Se não foi você, responda pelo formulário "
              f"de contato: {mail.link('/contato')}")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
