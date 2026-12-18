from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import current_user, get_db, optional_user
from ..models import Equipment, EquipmentMedia, User
from ..presenters import equipment_out
from ..schemas import EquipmentIn, EquipmentOut, EquipmentPatch, MediaOut
from ..services.media import media_url, save_upload
from ..services.verification import new_verification_code
from ..text import normalize

router = APIRouter(prefix="/equipments", tags=["equipamentos"])

# Campos cuja mudança exige nova análise (afetam porte, valor de dano ou o que foi verificado).
REVIEW_FIELDS = {"declared_value_cents", "category"}
REVIEW_MEDIA = {"VIDEO", "DOCUMENTO"}


def get_owned(db: Session, eq_id: int, user: User) -> Equipment:
    eq = db.get(Equipment, eq_id)
    if eq is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipamento não encontrado.")
    if eq.owner_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Apenas o locador deste equipamento pode alterá-lo.")
    return eq


def _search_text(eq: Equipment) -> str:
    return normalize(f"{eq.name} {eq.category}")


@router.post("", response_model=EquipmentOut, status_code=status.HTTP_201_CREATED)
def create_equipment(data: EquipmentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    eq = Equipment(owner_id=user.id, verification_code=new_verification_code(), status="EM_ANALISE", **data.model_dump())
    eq.search_text = _search_text(eq)
    db.add(eq)
    db.commit()
    db.refresh(eq)
    return equipment_out(eq, reveal_private=True)


@router.get("/mine", response_model=list[EquipmentOut])
def my_equipments(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Equipment).where(Equipment.owner_id == user.id).order_by(Equipment.created_at.desc()))
    return [equipment_out(eq, reveal_private=True) for eq in rows]


@router.get("/{eq_id}", response_model=EquipmentOut)
def get_equipment(eq_id: int, user: User | None = Depends(optional_user), db: Session = Depends(get_db)):
    eq = db.get(Equipment, eq_id)
    private = eq is not None and user is not None and (user.is_admin or eq.owner_id == user.id)
    if eq is None or (eq.status != "APROVADO" and not private):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Equipamento não encontrado.")
    return equipment_out(eq, reveal_private=private)


@router.patch("/{eq_id}", response_model=EquipmentOut)
def update_equipment(eq_id: int, data: EquipmentPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    eq = get_owned(db, eq_id, user)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    needs_review = any(k in REVIEW_FIELDS and getattr(eq, k) != v for k, v in changes.items())
    for key, value in changes.items():
        setattr(eq, key, value)
    eq.search_text = _search_text(eq)
    if needs_review:
        eq.status = "EM_ANALISE"
        eq.rejection_reason = None
        eq.verification_code = new_verification_code()
    db.commit()
    db.refresh(eq)
    return equipment_out(eq, reveal_private=True)


@router.post("/{eq_id}/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED)
def upload_media(
    eq_id: int,
    kind: str = Form(...),
    file: UploadFile = File(...),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    eq = get_owned(db, eq_id, user)
    kind = kind.upper()
    name = save_upload(file, kind)
    media = EquipmentMedia(equipment_id=eq.id, kind=kind, original_name=file.filename or name, path=name)
    db.add(media)
    # Nova prova (vídeo/documento) num anúncio aprovado ou reprovado volta para análise.
    # O código não muda: o vídeo enviado acabou de ser gravado com ele.
    if kind in REVIEW_MEDIA and eq.status != "EM_ANALISE":
        eq.status = "EM_ANALISE"
        eq.rejection_reason = None
    db.commit()
    return MediaOut(id=media.id, kind=media.kind, original_name=media.original_name, url=media_url(media.path))
