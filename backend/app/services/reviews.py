"""Avaliações: o cliente avalia a locação que terminou; o locador responde; o admin esconde o que for abusivo."""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import mail
from .contacts import mask_contacts
from ..models import Booking, Equipment, Review, User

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
        .values(hidden_at=now, hidden_reason=reason.strip())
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
