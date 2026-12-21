from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from ..deps import current_user, get_db, get_now
from ..models import BookingMessage, User
from ..ratelimit import by_user
from ..schemas import MessageIn, MessageOut, UnreadBooking, UnreadOut
from ..services import messages as svc
from ..services.booking import get_visible

router = APIRouter(tags=["mensagens"])


def _out(m: BookingMessage, viewer: User) -> MessageOut:
    return MessageOut(
        id=m.id, mine=m.sender_id == viewer.id, sender_name=m.sender.name,  # as partes já se veem pelo nome na locação
        body=m.body, masked=m.masked, read_at=m.read_at, created_at=m.created_at,
    )


@router.get("/bookings/{booking_id}/messages", response_model=list[MessageOut])
def list_messages(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    b = get_visible(db, booking_id, user)
    return [_out(m, user) for m in svc.thread(db, b, user, now)]


@router.post(
    "/bookings/{booking_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(by_user("message"))],
)
def send_message(booking_id: int, data: MessageIn, user: User = Depends(current_user), db: Session = Depends(get_db),
                 now: datetime = Depends(get_now)):
    b = get_visible(db, booking_id, user)
    return _out(svc.send(db, b, user, data.body, now), user)


@router.get("/messages/unread", response_model=UnreadOut)
def unread(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = svc.unread(db, user)
    return UnreadOut(total=sum(n for _, n in rows), bookings=[UnreadBooking(booking_id=b, count=n) for b, n in rows])
