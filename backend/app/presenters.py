"""Converte modelos em respostas da API."""

from __future__ import annotations

from .models import Equipment
from .schemas import EquipmentOut, MediaOut, WindowOut
from .services.media import media_url
from .services.verification import classify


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
        media=[
            MediaOut(id=m.id, kind=m.kind, original_name=m.original_name, url=media_url(m.path))
            for m in eq.media
            # documentos são privados (dono e admin); vídeo e fotos são públicos
            if reveal_private or m.kind != "DOCUMENTO"
        ],
        windows=[WindowOut.model_validate(w) for w in eq.windows],
    )
