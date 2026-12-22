"""Converte modelos em respostas da API."""

from __future__ import annotations

from .models import Equipment, EquipmentPhoto
from .schemas import EquipmentOut, MediaOut, PhotoOut, WindowOut
from .services.media import media_url, private_media_url
from .services.verification import classify


def photo_out(p: EquipmentPhoto) -> PhotoOut:
    original, treated = media_url(p.original_path), media_url(p.treated_path)
    return PhotoOut(
        id=p.id,
        url=treated if p.use_treated else original,
        original_url=original,
        treated_url=treated,
        treatment=p.treatment,
        use_treated=p.use_treated,
        review_status=p.review_status,
        review_reason=p.review_reason,
        credit=p.credit,
        credit_url=p.credit_url,
    )


def equipment_out(eq: Equipment, reveal_private: bool) -> EquipmentOut:
    size, bps = classify(eq.declared_value_cents)
    return EquipmentOut(
        id=eq.id,
        owner_id=eq.owner_id,
        owner_name=eq.owner.name,
        name=eq.name,
        category=eq.category,
        description=eq.description,
        declared_value_cents=eq.declared_value_cents,
        daily_rate_cents=eq.daily_rate_cents,
        units=eq.units,
        lat=eq.lat,
        lon=eq.lon,
        city=eq.city,
        status=eq.status,
        rejection_reason=eq.rejection_reason if reveal_private else None,
        verification_code=eq.verification_code if reveal_private else None,
        size_class=size,
        fee_bps=bps,
        hours_per_day=eq.hours_per_day,
        extra_hour_cents=hours.equipment_hour_price(eq),
        media=[
            MediaOut(
                id=m.id,
                kind=m.kind,
                original_name=m.original_name,
                url=private_media_url(m.path) if m.kind == "DOCUMENTO" else media_url(m.path),
            )
            for m in eq.media
            # documentos: só dono e admin, por link assinado e temporário; o vídeo é público
            if reveal_private or m.kind != "DOCUMENTO"
        ],
        # cliente só vê foto moderada; dono e admin veem todas, com o status
        photos=[photo_out(p) for p in eq.photos if reveal_private or p.review_status == "APROVADA"],
        windows=[WindowOut.model_validate(w) for w in eq.windows],
        rating_avg=round(eq.rating_sum / eq.rating_count, 1) if eq.rating_count else None,
        rating_count=eq.rating_count,
    )


from sqlalchemy import func, select  # noqa: E402
from sqlalchemy.orm import object_session  # noqa: E402

from .models import Booking, ChargeRequest, LedgerEntry, Payout, Review  # noqa: E402
from .services import cancellation, hours  # noqa: E402
from .services.messages import contacts_open  # noqa: E402
from .services.reviews import public_name, review_until  # noqa: E402
from .schemas import BookingOut, ChargeRequestOut, DamageItemOut, ReviewOut, AdminReviewOut  # noqa: E402


def _money_view(b: Booking) -> dict:
    """Valores lidos do extrato: o que o locador recebe e quanto da multa já foi pago ao cliente."""
    db = object_session(b)
    entries = list(db.scalars(select(LedgerEntry).where(LedgerEntry.booking_id == b.id))) if db else []
    owner_id = b.equipment.owner_id
    net = sum(e.amount_cents for e in entries if e.user_id == owner_id and e.kind in ("PAYOUT", "DAMAGE_CREDIT", "OWNER_PENALTY"))
    paid = int(db.scalar(select(func.coalesce(func.sum(Payout.amount_cents), 0)).where(
        Payout.booking_id == b.id, Payout.kind == "MULTA", Payout.status == "CONCLUIDO"
    ))) if db else 0
    charges = list(db.scalars(select(ChargeRequest).where(ChargeRequest.booking_id == b.id).order_by(ChargeRequest.id))) if db else []
    return {
        "owner_net_cents": net if entries else b.payout_cents, "owner_penalty_paid_cents": paid,
        # taxa da plataforma depois de prorrogações, horas extras e devoluções (o que o extrato diz)
        "fee_total_cents": sum(e.amount_cents for e in entries if e.kind == "FEE") if entries else b.fee_cents,
        "charge_requests": [
            ChargeRequestOut(id=c.id, kind=c.kind, amount_cents=c.amount_cents, status=c.status, payment_url=c.payment_url,
                             extend_to=c.extend_to, expires_at=c.expires_at)
            for c in charges
        ],
    }


def booking_out(b: Booking) -> BookingOut:
    eq = b.equipment
    return BookingOut(
        id=b.id,
        equipment_id=eq.id,
        equipment_name=eq.name,
        equipment_city=eq.city,
        owner_id=eq.owner_id,
        owner_name=eq.owner.name,
        customer_id=b.customer_id,
        customer_name=b.customer.name,
        start_date=b.start_date,
        end_date=b.end_date,
        days=(b.end_date - b.start_date).days + 1,
        units=b.units,
        status=b.status,
        daily_rate_cents=b.daily_rate_cents,
        declared_value_cents=b.declared_value_cents,
        size_class=b.size_class,
        fee_bps=b.fee_bps,
        subtotal_cents=b.subtotal_cents,
        fee_cents=b.fee_cents,
        payout_cents=b.payout_cents,
        term_version=b.term_version,
        term_accepted_at=b.term_accepted_at,
        expires_at=b.expires_at,
        started_at=b.started_at,
        returned_date=b.returned_date,
        extra_days=b.extra_days,
        extra_subtotal_cents=b.extra_subtotal_cents,
        cancelled_by=b.cancelled_by,
        damage_status=b.damage_status,
        damage_amount_cents=b.damage_amount_cents,
        dispute_reason=b.dispute_reason,
        charge_contest_until=b.charge_contest_until,
        charge_contest=b.charge_contest,
        charge_contest_reason=b.charge_contest_reason,
        unused_days=b.unused_days,
        unused_refund_cents=b.unused_refund_cents,
        owner_penalty_cents=b.owner_penalty_cents,
        cancel_free_until=cancellation.free_until(b.start_date),
        cancel_half_until=cancellation.half_until(b.start_date),
        cancel_fee_cents=b.cancel_fee_cents,
        cancel_fee_refunded_cents=b.cancel_fee_refunded_cents,
        hours_per_day=b.hours_per_day,
        extra_hour_cents=b.extra_hour_cents,
        meter_start=b.meter_start_tenths / 10 if b.meter_start_tenths is not None else None,
        meter_end=b.meter_end_tenths / 10 if b.meter_end_tenths is not None else None,
        extra_hours=b.extra_hours_tenths / 10,
        extra_hours_cents=b.extra_hours_cents,
        extended_days=b.extended_days,
        payment_url=b.payment_url if b.status == "PRE_RESERVADA" else None,
        **_money_view(b),
        damage_items=[
            DamageItemOut(
                unit_index=d.unit_index, pct_bps=d.pct_bps, description=d.description,
                photo_url=media_url(d.photo_path) if d.photo_path else None,
            )
            for d in b.damage_items
        ],
        owner_phone=eq.owner.phone if contacts_open(b) else None,
        customer_phone=b.customer.phone if contacts_open(b) else None,
        review=_my_review(b),
        review_until=review_until(b),
        created_at=b.created_at,
    )


def _my_review(b: Booking) -> ReviewOut | None:
    db = object_session(b)
    r = db.scalar(select(Review).where(Review.booking_id == b.id)) if db else None
    return review_out(r) if r is not None else None


def review_out(r: Review) -> ReviewOut:
    return ReviewOut(
        id=r.id, booking_id=r.booking_id, equipment_id=r.equipment_id, equipment_name=r.equipment.name,
        rating=r.rating, comment=r.comment, author_name=public_name(r.author.name),
        owner_reply=r.owner_reply, owner_reply_at=r.owner_reply_at, hidden=r.hidden_at is not None, created_at=r.created_at,
    )


def admin_review_out(r: Review) -> AdminReviewOut:
    return AdminReviewOut(
        **review_out(r).model_dump(), owner_id=r.owner_id, owner_name=r.owner.name, hidden_reason=r.hidden_reason,
        reported_at=r.reported_at, report_reason=r.report_reason, report_closed_at=r.report_closed_at,
    )
