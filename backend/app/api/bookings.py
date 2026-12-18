from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import current_user, get_db, get_now
from ..models import Booking, Equipment, User
from ..presenters import booking_out
from ..schemas import BalanceOut, BookingIn, BookingOut, PayIn
from ..services import availability, ledger
from ..services import booking as svc
from ..terms import TERM_TEXT, TERM_VERSION

router = APIRouter(tags=["locações"])


@router.get("/terms")
def terms():
    return {"version": TERM_VERSION, "text": TERM_TEXT}


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED)
def create_booking(data: BookingIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    return booking_out(svc.create(db, data, user, now))


@router.get("/bookings/mine", response_model=list[BookingOut])
def my_bookings(user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    rows = db.scalars(select(Booking).where(Booking.customer_id == user.id).order_by(Booking.created_at.desc()))
    return [booking_out(b) for b in rows]


@router.get("/bookings/received", response_model=list[BookingOut])
def received_bookings(user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    rows = db.scalars(
        select(Booking).join(Equipment).where(Equipment.owner_id == user.id).order_by(Booking.start_date, Booking.id)
    )
    return [booking_out(b) for b in rows]


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    return booking_out(svc.get_visible(db, booking_id, user))


@router.post("/bookings/{booking_id}/pay", response_model=BookingOut)
def pay_booking(booking_id: int, data: PayIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    b = svc.get_visible(db, booking_id, user)
    return booking_out(svc.pay(db, b, user, data.method, data.card_number, now))


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    b = svc.get_visible(db, booking_id, user)
    return booking_out(svc.cancel(db, b, user, now))


@router.get("/me/balance", response_model=BalanceOut)
def my_balance(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return ledger.balance(db, user.id)
