from __future__ import annotations

from datetime import datetime as _datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..deps import current_user, get_db, get_now, optional_user
from ..models import Equipment, EquipmentMedia, EquipmentPhoto, User
from ..presenters import equipment_out, photo_out
from ..schemas import EquipmentIn, EquipmentOut, EquipmentPatch, MediaOut, PhotoChoiceIn, PhotoOut
from ..ratelimit import by_user
from ..services import availability
from ..locks import user_lock
from ..services.media import delete_media, media_url, private_media_url, received, store_file, write_media
from ..services.photos import PhotoQueueBusy, PhotoRejected, treat_photo
from ..services.segment import Segmenter, get_segmenter
from ..services.video import VideoRejected, strip_metadata
from ..services.verification import new_verification_code
from ..text import normalize
from ..timeutil import today_br

router = APIRouter(prefix="/equipments", tags=["equipamentos"])

# Campos cuja mudança exige nova análise (afetam porte, valor de dano ou o que foi verificado).
REVIEW_FIELDS = {"declared_value_cents", "category"}
REVIEW_MEDIA = {"VIDEO", "DOCUMENTO"}
_MEDIA_NAMES = {"VIDEO": ("vídeo", "vídeos"), "DOCUMENTO": ("documento", "documentos")}


def _check_media_limit(db: Session, eq: Equipment, kind: str) -> None:
    limit = settings.max_videos if kind == "VIDEO" else settings.max_documents
    count = db.scalar(
        select(func.count(EquipmentMedia.id)).where(EquipmentMedia.equipment_id == eq.id, EquipmentMedia.kind == kind)
    )
    if count >= limit:
        one, many = _MEDIA_NAMES[kind]
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Limite de {limit} {one if limit == 1 else many} por anúncio."
        )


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
def update_equipment(
    eq_id: int, data: EquipmentPatch, user: User = Depends(current_user), db: Session = Depends(get_db),
    now: _datetime = Depends(get_now),
):
    eq = get_owned(db, eq_id, user)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "units" in changes and changes["units"] < eq.units:
        peak = availability.peak_booked(db, eq.id, today_br(now))
        if changes["units"] < peak:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Há locações com {peak} unidade(s) ao mesmo tempo. O anúncio precisa de pelo menos {peak} unidade(s).",
            )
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


@router.post("/{eq_id}/media", response_model=MediaOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(by_user("upload"))])
def upload_media(
    eq_id: int,
    kind: str = Form(...),
    file: UploadFile | None = File(None),
    blob_path: str | None = Form(None),  # envio feito direto ao Blob (site): incoming/{usuário}/...
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    eq = get_owned(db, eq_id, user)
    kind = kind.upper()
    if kind == "FOTO":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Fotos do anúncio vão pela área de fotos (/equipments/{id}/photos)."
        )
    if kind in _MEDIA_NAMES:
        _check_media_limit(db, eq, kind)  # antes de receber o arquivo (pode ter 200 MB)
    private = kind == "DOCUMENTO"
    with received(kind, user.id, file, blob_path) as (tmp, original):
        if kind == "VIDEO":  # o vídeo é público: sai sem GPS/aparelho; o bruto enviado não fica
            clean = tmp.with_name(f"{tmp.stem}-limpo{tmp.suffix}")
            try:
                strip_metadata(tmp, clean)
                name = store_file(clean, private=False)
            except VideoRejected as exc:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
            finally:
                clean.unlink(missing_ok=True)
        else:
            name = store_file(tmp, private=private)
    with user_lock(db, user.id):  # vale entre instâncias (trava consultiva no Postgres)
        try:
            if kind in _MEDIA_NAMES:
                _check_media_limit(db, eq, kind)  # de novo: outro envio pode ter terminado antes
        except HTTPException:
            delete_media(name, private=private)
            raise
        media = EquipmentMedia(equipment_id=eq.id, kind=kind, original_name=original[:255], path=name)
        db.add(media)
        # Nova prova (vídeo/documento) num anúncio aprovado ou reprovado volta para análise.
        # O código não muda: o vídeo enviado acabou de ser gravado com ele.
        if kind in REVIEW_MEDIA and eq.status != "EM_ANALISE":
            eq.status = "EM_ANALISE"
            eq.rejection_reason = None
        db.commit()
    url = private_media_url(media.path) if private else media_url(media.path)
    return MediaOut(id=media.id, kind=media.kind, original_name=media.original_name, url=url)


# ---------- Fotos do anúncio ----------




def _owned_photo(db: Session, eq: Equipment, photo_id: int) -> EquipmentPhoto:
    photo = db.get(EquipmentPhoto, photo_id)
    if photo is None or photo.equipment_id != eq.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Foto não encontrada.")
    return photo


@router.post("/{eq_id}/photos", response_model=PhotoOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(by_user("upload"))])
def upload_photo(
    eq_id: int,
    file: UploadFile | None = File(None),
    blob_path: str | None = Form(None),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
    segmenter: Segmenter | None = Depends(get_segmenter),
):
    """Guarda a original e gera a tratada. Fotos não devolvem o anúncio para análise."""
    eq = get_owned(db, eq_id, user)
    if len(eq.photos) >= settings.max_photos:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Limite de {settings.max_photos} fotos por anúncio. Remova uma para enviar outra."
        )
    with received("FOTO", user.id, file, blob_path) as (tmp, _):  # o bruto (com EXIF/GPS) não fica
        try:
            treated = treat_photo(tmp.read_bytes(), segmenter)
        except PhotoRejected as exc:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
        except PhotoQueueBusy as exc:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
    # O tratamento leva segundos: o limite é conferido de novo, sob trava, na hora de gravar.
    with user_lock(db, user.id):
        count = db.scalar(select(func.count(EquipmentPhoto.id)).where(EquipmentPhoto.equipment_id == eq.id))
        if count >= settings.max_photos:
            raise HTTPException(
                status.HTTP_409_CONFLICT, f"Limite de {settings.max_photos} fotos por anúncio. Remova uma para enviar outra."
            )
        written: list[str] = []
        try:
            written.append(write_media(treated.original_jpeg, ".jpg"))
            written.append(write_media(treated.jpeg, ".jpg"))
            photo = EquipmentPhoto(
                equipment_id=eq.id, original_path=written[0], treated_path=written[1], treatment=treated.treatment
            )
            db.add(photo)
            db.commit()
        except BaseException:
            db.rollback()
            for name in written:  # nada de arquivo sem registro no banco
                delete_media(name)
            raise
    return photo_out(photo)


@router.patch("/{eq_id}/photos/{photo_id}", response_model=PhotoOut)
def choose_photo_version(
    eq_id: int, photo_id: int, data: PhotoChoiceIn, user: User = Depends(current_user), db: Session = Depends(get_db)
):
    photo = _owned_photo(db, get_owned(db, eq_id, user), photo_id)
    photo.use_treated = data.use_treated
    db.commit()
    return photo_out(photo)


@router.delete("/{eq_id}/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(eq_id: int, photo_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    photo = _owned_photo(db, get_owned(db, eq_id, user), photo_id)
    paths = (photo.original_path, photo.treated_path)
    db.delete(photo)
    db.commit()
    for name in paths:
        delete_media(name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Disponibilidade ----------
from datetime import date as _date  # noqa: E402

from fastapi import Query  # noqa: E402

from ..models import AvailabilityWindow, Booking  # noqa: E402
from ..schemas import CalendarDay, WindowIn  # noqa: E402


@router.post("/{eq_id}/windows", response_model=EquipmentOut, status_code=status.HTTP_201_CREATED)
def add_window(
    eq_id: int, data: WindowIn, user: User = Depends(current_user), db: Session = Depends(get_db), now: _datetime = Depends(get_now)
):
    eq = get_owned(db, eq_id, user)
    if data.end_date < data.start_date:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A data final deve ser igual ou posterior à inicial.")
    if data.end_date < today_br(now):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "O período já passou.")
    if (data.end_date - data.start_date).days > 730:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cadastre períodos de até 2 anos.")
    db.add(AvailabilityWindow(equipment_id=eq.id, start_date=data.start_date, end_date=data.end_date))
    db.commit()
    db.refresh(eq)
    return equipment_out(eq, reveal_private=True)


@router.delete("/{eq_id}/windows/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_window(eq_id: int, window_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    eq = get_owned(db, eq_id, user)
    window = db.get(AvailabilityWindow, window_id)
    if window is None or window.equipment_id != eq.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Período não encontrado.")
    clash = db.scalar(
        select(Booking.id).where(
            Booking.equipment_id == eq.id,
            Booking.status.in_(availability.ACTIVE_STATUSES),
            Booking.start_date <= window.end_date,
            Booking.end_date >= window.start_date,
        )
    )
    if clash is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Há locações ativas neste período. Cancele-as antes de removê-lo.")
    db.delete(window)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{eq_id}/calendar", response_model=list[CalendarDay])
def calendar(
    eq_id: int,
    start: _date = Query(alias="from"),
    end: _date = Query(alias="to"),
    user: User | None = Depends(optional_user),
    db: Session = Depends(get_db),
    now: _datetime = Depends(get_now),
):
    eq = get_equipment(eq_id, user, db)  # mesma regra de visibilidade
    eq = db.get(Equipment, eq.id)
    if end < start or (end - start).days >= settings.max_calendar_days:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Intervalo inválido (máximo {settings.max_calendar_days} dias).")
    availability.expire_stale(db, now)
    free = availability.free_units(db, eq, start, end, today_br(now))
    return [CalendarDay(date=_date.fromordinal(start.toordinal() + i), free_units=n) for i, n in enumerate(free)]
