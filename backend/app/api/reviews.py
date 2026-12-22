from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..deps import current_user, get_db, get_now, require_admin
from ..models import Booking, Equipment, Review, User
from ..presenters import admin_review_out, equipment_out, review_out
from ..ratelimit import by_user
from ..schemas import AdminReviewOut, OwnerProfile, ReasonIn, ReplyIn, ReviewIn, ReviewOut
from ..services import reviews as svc
from ..services.booking import get_visible

router = APIRouter(tags=["avaliações"])


def _review(db: Session, review_id: int) -> Review:
    r = db.get(Review, review_id)
    if r is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Avaliação não encontrada.")
    return r


@router.post(
    "/bookings/{booking_id}/review", response_model=ReviewOut, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(by_user("review"))],
)
def create_review(booking_id: int, data: ReviewIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                  now: datetime = Depends(get_now)):
    b = get_visible(db, booking_id, user)
    return review_out(svc.create(db, b, user, data.rating, data.comment, now))


@router.post("/reviews/{review_id}/reply", response_model=ReviewOut, dependencies=[Depends(by_user("review"))])
def reply_review(review_id: int, data: ReplyIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                 now: datetime = Depends(get_now)):
    return review_out(svc.reply(db, _review(db, review_id), user, data.text, now))


@router.post("/reviews/{review_id}/report", response_model=ReviewOut, dependencies=[Depends(by_user("review"))])
def report_review(review_id: int, data: ReasonIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                  now: datetime = Depends(get_now)):
    return review_out(svc.report(db, _review(db, review_id), user, data.reason, now))


@router.get("/admin/reviews", response_model=list[AdminReviewOut])
def moderation_list(view: str = Query(default="denunciadas", pattern="^(" + "|".join(svc.MODERATION_VIEWS) + ")$"),
                    _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [admin_review_out(r) for r in svc.for_moderation(db, view)]


@router.post("/admin/reviews/{review_id}/keep", response_model=AdminReviewOut)
def keep_review(review_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db),
                now: datetime = Depends(get_now)):
    return admin_review_out(svc.keep(db, _review(db, review_id), now))


@router.post("/admin/reviews/{review_id}/show", response_model=AdminReviewOut)
def show_review(review_id: int, _admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return admin_review_out(svc.show(db, _review(db, review_id)))


@router.post("/admin/reviews/{review_id}/hide", response_model=ReviewOut)
def hide_review(review_id: int, data: ReasonIn, _admin: User = Depends(require_admin), db: Session = Depends(get_db),
                now: datetime = Depends(get_now)):
    return review_out(svc.hide(db, _review(db, review_id), data.reason, now))


@router.get("/equipments/{eq_id}/reviews", response_model=list[ReviewOut])
def equipment_reviews(eq_id: int, limit: int = Query(default=20, ge=1, le=50), db: Session = Depends(get_db)):
    eq = db.get(Equipment, eq_id)
    if eq is None or eq.status != "APROVADO":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipamento não encontrado.")
    return [review_out(r) for r in svc.visible(db, Review.equipment_id == eq_id, limit=limit)]


@router.get("/owners/{owner_id}", response_model=OwnerProfile)
def owner_profile(owner_id: int, db: Session = Depends(get_db)):
    owner = db.get(User, owner_id)
    listed = list(db.scalars(
        select(Equipment).where(Equipment.owner_id == owner_id, Equipment.status == "APROVADO").order_by(Equipment.id)
    )) if owner else []
    if not listed:  # só tem página pública quem anuncia
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Locador não encontrado.")
    avg, count = svc.owner_rating(db, owner_id)
    completed = db.scalar(
        select(func.count(Booking.id)).join(Equipment).where(Equipment.owner_id == owner_id, Booking.status == "CONCLUIDA")
    )
    return OwnerProfile(
        id=owner.id, name=owner.name, member_since=owner.created_at,
        cities=sorted({e.city for e in listed}), rating_avg=avg, rating_count=count, completed_rentals=completed,
        equipments=[equipment_out(e, reveal_private=False) for e in listed],
        reviews=[review_out(r) for r in svc.visible(db, Review.owner_id == owner_id, limit=20)],
    )
