"""Laudo de danos por unidade: percentual × valor declarado (cópia da reserva)."""

from __future__ import annotations

from collections.abc import Sequence

from fastapi import HTTPException, status

from .. import engine
from ..models import Booking, DamageItem


def validate_items(b: Booking, items: Sequence) -> None:
    seen: set[int] = set()
    for it in items:
        if it.unit_index >= b.units:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                f"Unidade {it.unit_index + 1} não existe nesta locação ({b.units} unidade(s)).",
            )
        if it.unit_index in seen:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Cada unidade pode aparecer uma vez no laudo.")
        seen.add(it.unit_index)


def amount_for(b: Booking, pcts_bps: list[int]) -> int:
    return int(engine.damage_amount(b.declared_value_cents, [p for p in pcts_bps if p > 0]))


def replace_items(b: Booking, items: Sequence) -> None:
    """Substitui o laudo. Fotos já enviadas para uma unidade são mantidas."""
    photos = {d.unit_index: d.photo_path for d in b.damage_items}
    descriptions = {d.unit_index: d.description for d in b.damage_items}
    b.damage_items.clear()
    for it in items:
        b.damage_items.append(
            DamageItem(
                unit_index=it.unit_index,
                pct_bps=it.pct_bps,
                description=getattr(it, "description", None) or descriptions.get(it.unit_index, ""),
                photo_path=photos.get(it.unit_index),
            )
        )
