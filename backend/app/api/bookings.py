from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import idempotency
from ..deps import current_user, get_db, get_now
from ..models import Booking, Equipment, User
from ..presenters import booking_out
from ..ratelimit import by_user
from ..schemas import BalanceOut, BookingIn, BookingOut, ExtendIn, PayIn
from ..services import availability, ledger, payouts
from ..services import booking as svc
from ..config import settings
from ..terms import TERM_TEXT, TERM_VERSION, TEST_NOTE

router = APIRouter(tags=["locações"])


@router.get("/terms")
def terms():
    test = settings.payments != "asaas" or settings.asaas_env != "production"
    return {"version": TERM_VERSION, "text": TERM_TEXT + (TEST_NOTE if test else "")}


@router.post("/bookings", response_model=BookingOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(by_user("booking"))])
def create_booking(
    data: BookingIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    return idempotency.run(
        db, user, idempotency_key, "POST /bookings", data, now,
        lambda: booking_out(svc.create(db, data, user, now)), status_code=status.HTTP_201_CREATED,
    )


@router.get("/bookings/mine", response_model=list[BookingOut])
def my_bookings(user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    svc.settle_contest_windows(db, now)
    rows = db.scalars(select(Booking).where(Booking.customer_id == user.id).order_by(Booking.created_at.desc()))
    return [booking_out(b) for b in rows]


@router.get("/bookings/received", response_model=list[BookingOut])
def received_bookings(user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    svc.settle_contest_windows(db, now)
    rows = db.scalars(
        select(Booking).join(Equipment).where(Equipment.owner_id == user.id).order_by(Booking.start_date, Booking.id)
    )
    return [booking_out(b) for b in rows]


@router.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    availability.expire_stale(db, now)
    svc.settle_contest_windows(db, now)
    return booking_out(svc.get_visible(db, booking_id, user))


@router.post("/bookings/{booking_id}/pay", response_model=BookingOut)
def pay_booking(
    booking_id: int, data: PayIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    def action():
        b = svc.get_visible(db, booking_id, user)
        return booking_out(svc.pay(db, b, user, data.method, data.card_number, now))

    return idempotency.run(db, user, idempotency_key, f"POST /bookings/{booking_id}/pay", data, now, action)


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut)
def cancel_booking(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    b = svc.get_visible(db, booking_id, user)
    return booking_out(svc.cancel(db, b, user, now))


@router.post("/bookings/{booking_id}/extend", response_model=BookingOut, dependencies=[Depends(by_user("booking"))])
def extend_booking(
    booking_id: int, data: ExtendIn, user: User = Depends(current_user), db: Session = Depends(get_db),
    now: datetime = Depends(get_now), idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Cliente pede mais dias com a máquina na obra; o prazo muda quando a prorrogação é paga."""
    def action():
        b = svc.get_visible(db, booking_id, user)
        return booking_out(svc.extend(db, b, user, data.end_date, now))

    return idempotency.run(db, user, idempotency_key, f"POST /bookings/{booking_id}/extend", data, now, action)


@router.get("/me/balance", response_model=BalanceOut)
def my_balance(user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    svc.settle_contest_windows(db, now)
    return ledger.balance(db, user.id)


# ---------- Ciclo de vida ----------
from fastapi import File, Form, HTTPException, UploadFile  # noqa: E402

from ..schemas import ReasonIn, ReturnIn, StartIn  # noqa: E402
from ..services.media import received, write_media  # noqa: E402
from ..services.photos import PhotoQueueBusy, PhotoRejected, clean_photo  # noqa: E402


@router.post("/bookings/{booking_id}/start", response_model=BookingOut)
def start_booking(
    booking_id: int, data: StartIn | None = None, user: User = Depends(current_user), db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    meter = data.meter_start if data else None
    return booking_out(svc.start(db, svc.get_visible(db, booking_id, user), user, now, meter))


@router.post("/bookings/{booking_id}/no-show", response_model=BookingOut)
def no_show(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    return booking_out(svc.no_show(db, svc.get_visible(db, booking_id, user), user, now))


@router.post("/bookings/{booking_id}/return", response_model=BookingOut)
def register_return(
    booking_id: int, data: ReturnIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)
):
    b = svc.get_visible(db, booking_id, user)
    out = booking_out(svc.register_return(db, b, user, data.items, data.returned_date, now, data.meter_end))
    payouts.dispatch_queued(db, now)  # multa liberada vai ao cliente
    return out


@router.post(
    "/bookings/{booking_id}/damage-photos", status_code=status.HTTP_201_CREATED, response_model=BookingOut,
    dependencies=[Depends(by_user("upload"))],
)
def damage_photo(
    booking_id: int,
    unit_index: int = Form(...),
    file: UploadFile | None = File(None),
    blob_path: str | None = Form(None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    b = svc.get_visible(db, booking_id, user)
    svc._require_owner(b, user)
    # Evidência: só enquanto o laudo aguarda o cliente, e sem sobrescrever foto já enviada.
    if b.status != "DEVOLVIDA" or b.damage_status != "PENDENTE":
        raise HTTPException(status.HTTP_409_CONFLICT, "Fotos do laudo só podem ser enviadas antes da resposta do cliente.")
    item = next((d for d in b.damage_items if d.unit_index == unit_index), None)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Não há item de dano para esta unidade.")
    if item.photo_path:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta unidade já tem foto no laudo; ela não pode ser substituída.")
    with received("FOTO", user.id, file, blob_path) as (tmp, _):  # o bruto (com EXIF/GPS) não fica
        try:
            cleaned = clean_photo(tmp.read_bytes())
        except PhotoRejected as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        except PhotoQueueBusy as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    item.photo_path = write_media(cleaned, ".jpg")
    db.commit()
    db.refresh(b)
    return booking_out(b)


@router.post("/bookings/{booking_id}/damage/accept", response_model=BookingOut)
def accept_damage(booking_id: int, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    out = booking_out(svc.accept_damage(db, svc.get_visible(db, booking_id, user), user, now))
    payouts.dispatch_queued(db, now)  # multa liberada vai ao cliente
    return out


@router.post("/bookings/{booking_id}/damage/contest", response_model=BookingOut)
def contest_damage(booking_id: int, data: ReasonIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return booking_out(svc.contest_damage(db, svc.get_visible(db, booking_id, user), user, data.reason))


@router.post("/bookings/{booking_id}/report-return", response_model=BookingOut)
def report_return(
    booking_id: int, data: ReasonIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)
):
    return booking_out(svc.report_return(db, svc.get_visible(db, booking_id, user), user, data.reason, now))


@router.post("/bookings/{booking_id}/contest-charge", response_model=BookingOut)
def contest_charge(
    booking_id: int, data: ReasonIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: datetime = Depends(get_now)
):
    """Cliente contesta não comparecimento ou diárias extras lançados pelo locador (dentro do prazo)."""
    return booking_out(svc.contest_charge(db, svc.get_visible(db, booking_id, user), user, data.reason, now))
