from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..deps import get_db, get_now, require_admin
from ..models import Equipment, User
from ..presenters import equipment_out
from ..schemas import ApproveIn, EquipmentOut, RejectIn
from ..services import leads, payouts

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
def approve(
    eq_id: int, data: ApproveIn | None = None, _: User = Depends(require_admin), db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    eq = _get(db, eq_id)
    if not any(m.kind == "VIDEO" for m in eq.media):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O anúncio precisa do vídeo de verificação para ser aprovado.")
    eq.status = "APROVADO"
    eq.rejection_reason = None
    seen = set(data.photo_ids) if data else set()
    for p in eq.photos:  # só as fotos que o admin viu; as que chegaram depois vão para a fila
        if p.review_status == "PENDENTE" and p.id in seen:
            p.review_status = "APROVADA"
    db.commit()
    leads.notify_alerts(db, eq, now)  # quem pediu esta máquina por perto recebe e-mail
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


# ---------- Fotos novas de anúncios aprovados ----------
from ..models import EquipmentPhoto  # noqa: E402
from ..presenters import photo_out  # noqa: E402
from ..schemas import AdminPhotoOut, PhotoOut  # noqa: E402


@router.get("/photos", response_model=list[AdminPhotoOut])
def pending_photos(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(EquipmentPhoto).join(Equipment)
        .where(EquipmentPhoto.review_status == "PENDENTE", Equipment.status == "APROVADO")
        .order_by(EquipmentPhoto.created_at, EquipmentPhoto.id)
    )
    return [
        AdminPhotoOut(equipment_id=p.equipment_id, equipment_name=p.equipment.name, owner_name=p.equipment.owner.name, photo=photo_out(p))
        for p in rows
    ]


def _photo(db: Session, photo_id: int) -> EquipmentPhoto:
    p = db.get(EquipmentPhoto, photo_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto não encontrada.")
    return p


@router.post("/photos/{photo_id}/approve", response_model=PhotoOut)
def approve_photo(photo_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    p = _photo(db, photo_id)
    p.review_status, p.review_reason = "APROVADA", None
    db.commit()
    return photo_out(p)


@router.post("/photos/{photo_id}/reject", response_model=PhotoOut)
def reject_photo(photo_id: int, data: RejectIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    p = _photo(db, photo_id)
    p.review_status, p.review_reason = "RECUSADA", data.reason.strip()
    db.commit()
    return photo_out(p)


# ---------- Disputas ----------
from datetime import datetime  # noqa: E402

from ..deps import get_now  # noqa: E402
from ..models import Booking  # noqa: E402
from ..presenters import booking_out  # noqa: E402
from ..schemas import BookingOut, ResolveChargeIn, ResolveIn  # noqa: E402
from ..services import booking as booking_svc  # noqa: E402


@router.get("/disputes", response_model=list[BookingOut])
def disputes(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Booking)
        .where(or_(Booking.status == "EM_DISPUTA", Booking.charge_contest == "ABERTA"))
        .order_by(Booking.returned_at, Booking.id)
    )
    return [booking_out(b) for b in rows]


@router.post("/bookings/{booking_id}/resolve", response_model=BookingOut)
def resolve(booking_id: int, data: ResolveIn, admin: User = Depends(require_admin), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    out = booking_out(booking_svc.resolve_dispute(db, _booking(db, booking_id), admin, data.items, data.returned_date, now, data.meter_end))
    payouts.dispatch_queued(db, now)  # multa liberada vai ao cliente
    return out


@router.post("/bookings/{booking_id}/resolve-charge", response_model=BookingOut)
def resolve_charge(
    booking_id: int, data: ResolveChargeIn, admin: User = Depends(require_admin), db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    b = _booking(db, booking_id)
    out = booking_out(booking_svc.resolve_charge(db, b, admin, data.uphold, data.returned_date, now, data.meter_end))
    payouts.dispatch_queued(db, now)  # multa liberada vai ao cliente
    return out


def _booking(db: Session, booking_id: int) -> Booking:
    b = db.get(Booking, booking_id)
    if b is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Locação não encontrada.")
    return b


# ---------- Dinheiro travado ----------
from ..models import ChargeRequest, Payout  # noqa: E402
from ..schemas import AdminChargeOut, AdminPayoutOut, PayoutOut, SettlePayoutIn  # noqa: E402


@router.get("/charges", response_model=list[AdminChargeOut])
def pending_charges(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Cobranças depois da locação (diárias extras, dano) que o cliente ainda não pagou: seguram o repasse."""
    return list(db.scalars(
        # prorrogação pendente não segura repasse: vence sozinha em minutos
        select(ChargeRequest).where(ChargeRequest.status == "PENDENTE", ChargeRequest.kind != "PRORROGACAO").order_by(ChargeRequest.created_at, ChargeRequest.id)
    ))


@router.post("/charges/{charge_id}/waive", response_model=BookingOut)
def waive_charge(charge_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    cr = db.get(ChargeRequest, charge_id)
    if cr is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cobrança não encontrada.")
    out = booking_out(booking_svc.waive_charge(db, cr, admin, now))
    payouts.dispatch_queued(db, now)  # repasse liberado pode pagar multa ao cliente
    return out


@router.get("/payouts", response_model=list[AdminPayoutOut])
def stuck_payouts(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Transferências na fila ou sem resposta, e multas ao cliente que não saíram."""
    rows = db.execute(
        select(Payout, User).join(User, User.id == Payout.user_id).where(or_(
            Payout.status.in_((payouts.QUEUED, "PENDENTE")), (Payout.status == "FALHOU") & (Payout.kind == "MULTA"),
        )).order_by(Payout.created_at, Payout.id)
    ).all()
    return [
        AdminPayoutOut.model_validate({**PayoutOut.model_validate(p).model_dump(), "user_email": u.email, "user_name": u.name})
        for p, u in rows
    ]


@router.post("/payouts/{payout_id}/settle", response_model=PayoutOut)
def settle_payout(
    payout_id: int, data: SettlePayoutIn, _: User = Depends(require_admin), db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    return payouts.settle(db, payout_id, data.done, data.reason, now)


from ..services import reconciliation  # noqa: E402


@router.get("/reconciliation")
def reconciliation_report(_: User = Depends(require_admin), db: Session = Depends(get_db)) -> dict:
    """Confere as regras do dinheiro no banco inteiro (partidas dobradas, saques, valores da locação)."""
    return reconciliation.run(db)
