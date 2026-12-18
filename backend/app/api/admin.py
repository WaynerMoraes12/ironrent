from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, require_admin
from ..models import Equipment, User
from ..presenters import equipment_out
from ..schemas import EquipmentOut, RejectIn

router = APIRouter(prefix="/admin", tags=["admin"])


def _get(db: Session, eq_id: int) -> Equipment:
    eq = db.get(Equipment, eq_id)
    if eq is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipamento não encontrado.")
    return eq


@router.get("/equipments", response_model=list[EquipmentOut])
def list_equipments(status_: str = Query("EM_ANALISE", alias="status"), _: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Equipment).where(Equipment.status == status_.upper()).order_by(Equipment.created_at))
    return [equipment_out(eq, reveal_private=True) for eq in rows]


@router.post("/equipments/{eq_id}/approve", response_model=EquipmentOut)
def approve(eq_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    eq = _get(db, eq_id)
    if not any(m.kind == "VIDEO" for m in eq.media):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O anúncio precisa do vídeo de verificação para ser aprovado.")
    eq.status = "APROVADO"
    eq.rejection_reason = None
    db.commit()
    db.refresh(eq)
    return equipment_out(eq, reveal_private=True)


@router.post("/equipments/{eq_id}/reject", response_model=EquipmentOut)
def reject(eq_id: int, data: RejectIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    eq = _get(db, eq_id)
    eq.status = "REPROVADO"
    eq.rejection_reason = data.reason.strip()
    db.commit()
    db.refresh(eq)
    return equipment_out(eq, reveal_private=True)


# ---------- Disputas ----------
from datetime import datetime  # noqa: E402

from ..deps import get_now  # noqa: E402
from ..models import Booking  # noqa: E402
from ..presenters import booking_out  # noqa: E402
from ..schemas import BookingOut, ResolveIn  # noqa: E402
from ..services import booking as booking_svc  # noqa: E402


@router.get("/disputes", response_model=list[BookingOut])
def disputes(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(select(Booking).where(Booking.status == "EM_DISPUTA").order_by(Booking.returned_at, Booking.id))
    return [booking_out(b) for b in rows]


@router.post("/bookings/{booking_id}/resolve", response_model=BookingOut)
def resolve(booking_id: int, data: ResolveIn, _: User = Depends(require_admin), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    b = db.get(Booking, booking_id)
    if b is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Locação não encontrada.")
    return booking_out(booking_svc.resolve_dispute(db, b, data.items, data.returned_date, now))
