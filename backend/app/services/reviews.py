"""Avaliações: o cliente avalia a locação que terminou; o locador responde; o admin esconde o que for abusivo."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import mail
from ..config import settings
from .contacts import mask_contacts
from ..models import Booking, Equipment, Review, User

log = logging.getLogger("app.reviews")

REVIEW_DAYS = 60
# A máquina voltou: devolvida (com ou sem laudo de dano), em disputa do laudo ou encerrada.
REVIEWABLE = ("DEVOLVIDA", "EM_DISPUTA", "CONCLUIDA")


def review_until(b: Booking) -> datetime | None:
    if b.status not in REVIEWABLE or b.started_at is None or b.returned_at is None:
        return None
    return b.returned_at + timedelta(days=REVIEW_DAYS)


def public_name(name: str) -> str:
    """Primeiro nome e inicial do último: "Construtora Cliente" vira "Construtora C."."""
    parts = name.split()
    if len(parts) < 2:
        return name.strip()
    return f"{parts[0]} {parts[-1][0].upper()}."


def create(db: Session, b: Booking, user: User, rating: int, comment: str, now: datetime) -> Review:
    if b.customer_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só quem alugou avalia a locação.")
    until = review_until(b)
    if until is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Dá para avaliar depois que a máquina for devolvida.")
    if now > until:
        raise HTTPException(status.HTTP_409_CONFLICT, f"O prazo para avaliar ({REVIEW_DAYS} dias depois da devolução) acabou.")
    eq = b.equipment
    review = Review(
        booking_id=b.id, equipment_id=eq.id, owner_id=eq.owner_id, author_id=user.id,
        rating=rating, comment=mask_contacts(comment.strip())[0], created_at=now,
    )
    db.add(review)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já avaliou esta locação.") from None
    db.execute(
        update(Equipment).where(Equipment.id == eq.id)
        .values(rating_sum=Equipment.rating_sum + rating, rating_count=Equipment.rating_count + 1)
    )
    db.commit()
    db.refresh(eq)
    stars = "★" * rating + "☆" * (5 - rating)
    text = f"{public_name(user.name)} avaliou a locação de {eq.name}: {stars}"
    if review.comment:
        text += f"\n\n“{review.comment}”"
    text += f"\n\nVocê pode responder uma vez, e a resposta aparece junto da avaliação: {mail.link(f'/booking/{b.id}')}"
    mail.send(eq.owner.email, "Sua locação recebeu uma avaliação", f"Olá, {eq.owner.name}.\n\n{text}")
    return review


def reply(db: Session, review: Review, user: User, text: str, now: datetime) -> Review:
    if review.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o locador responde a avaliação.")
    if review.hidden_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação foi escondida pela moderação.")
    done = db.execute(
        update(Review).where(Review.id == review.id, Review.owner_reply.is_(None), Review.hidden_at.is_(None))
        .values(owner_reply=mask_contacts(text.strip())[0], owner_reply_at=now)
    ).rowcount
    if not done:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação já tem resposta.")
    db.commit()
    db.refresh(review)
    return review


def hide(db: Session, review: Review, reason: str, now: datetime) -> Review:
    done = db.execute(
        update(Review).where(Review.id == review.id, Review.hidden_at.is_(None))
        .values(hidden_at=now, hidden_reason=reason.strip(),
                report_closed_at=case((Review.reported_at.is_not(None), func.coalesce(Review.report_closed_at, now)),
                                      else_=None))
    ).rowcount
    if not done:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação já está escondida.")
    db.execute(
        update(Equipment).where(Equipment.id == review.equipment_id)
        .values(rating_sum=Equipment.rating_sum - review.rating, rating_count=Equipment.rating_count - 1)
    )
    db.commit()
    db.refresh(review)
    return review


def show(db: Session, review: Review) -> Review:
    """Desfaz o esconder (moderação errou): a nota volta a contar na média."""
    done = db.execute(
        update(Review).where(Review.id == review.id, Review.hidden_at.is_not(None)).values(hidden_at=None, hidden_reason=None)
    ).rowcount
    if not done:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação não está escondida.")
    db.execute(
        update(Equipment).where(Equipment.id == review.equipment_id)
        .values(rating_sum=Equipment.rating_sum + review.rating, rating_count=Equipment.rating_count + 1)
    )
    db.commit()
    db.refresh(review)
    return review


def report(db: Session, review: Review, user: User, reason: str, now: datetime) -> Review:
    """O locador não apaga avaliação: denuncia, e a moderação decide. Uma denúncia por avaliação."""
    if review.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Só o locador da máquina pode denunciar esta avaliação.")
    if review.hidden_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação já está escondida.")
    done = db.execute(
        update(Review).where(Review.id == review.id, Review.reported_at.is_(None), Review.hidden_at.is_(None))
        .values(reported_at=now, report_reason=reason.strip())
    ).rowcount
    if not done:  # outra denúncia, ou a moderação escondeu nesse meio-tempo
        db.rollback()
        db.refresh(review)
        if review.hidden_at is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação já está escondida.")
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta avaliação já foi denunciada. A moderação analisa e decide.")
    db.commit()
    db.refresh(review)
    log.info("avaliação %s denunciada pelo locador %s", review.id, user.id)
    if settings.admin_email:
        mail.send(
            settings.admin_email, f"Denúncia de avaliação: {review.equipment.name}",
            f"O locador {user.name} denunciou a avaliação #{review.id} ({review.rating} de 5).\n\n"
            f"Avaliação: {review.comment}\n\nMotivo da denúncia: {review.report_reason}\n\n"
            f"Decida em {mail.link('/admin')}",
        )
    return review


def keep(db: Session, review: Review, now: datetime) -> Review:
    """A moderação leu a denúncia e mantém a avaliação no ar."""
    done = db.execute(
        update(Review).where(Review.id == review.id, Review.reported_at.is_not(None), Review.report_closed_at.is_(None))
        .values(report_closed_at=now)
    ).rowcount
    if not done:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Não há denúncia aberta nesta avaliação.")
    db.commit()
    db.refresh(review)
    return review


MODERATION_VIEWS = ("denunciadas", "recentes", "escondidas")


def for_moderation(db: Session, view: str, limit: int = 100) -> list[Review]:
    stmt = select(Review)
    if view == "denunciadas":  # a mais antiga primeiro: quem denunciou antes espera menos
        stmt = stmt.where(Review.reported_at.is_not(None), Review.report_closed_at.is_(None), Review.hidden_at.is_(None))
        stmt = stmt.order_by(Review.reported_at, Review.id)
    elif view == "escondidas":
        stmt = stmt.where(Review.hidden_at.is_not(None)).order_by(Review.hidden_at.desc(), Review.id.desc())
    else:
        stmt = stmt.order_by(Review.created_at.desc(), Review.id.desc())
    return list(db.scalars(stmt.limit(limit)))


def visible(db: Session, *where, limit: int = 50) -> list[Review]:
    """Avaliações publicadas de anúncios no ar (anúncio reprovado ou retirado leva as avaliações junto)."""
    stmt = select(Review).join(Equipment, Equipment.id == Review.equipment_id).where(
        Review.hidden_at.is_(None), Equipment.status == "APROVADO", *where
    ).order_by(Review.created_at.desc(), Review.id.desc())
    return list(db.scalars(stmt.limit(limit)))


def owner_rating(db: Session, owner_id: int) -> tuple[float | None, int]:
    total, count = db.execute(
        select(func.coalesce(func.sum(Review.rating), 0), func.count(Review.id))
        .join(Equipment, Equipment.id == Review.equipment_id)
        .where(Review.owner_id == owner_id, Review.hidden_at.is_(None), Equipment.status == "APROVADO")
    ).one()
    return (round(total / count, 1) if count else None), count
