from __future__ import annotations

import math
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import engine
from ..config import settings
from ..deps import get_db, get_now
from ..models import Equipment
from ..presenters import equipment_out
from ..schemas import SearchResult
from ..services import availability
from ..services.verification import classify
from ..text import normalize
from ..timeutil import today_br

router = APIRouter(tags=["busca"])

MAX_RESULTS = 50
MAX_CANDIDATES = 500  # teto de anúncios avaliados por busca


@router.get("/search", response_model=list[SearchResult])
def search(
    q: str = "",
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    radius_km: float = Query(default=settings.default_radius_km, gt=0, le=5000),
    start: date | None = None,
    end: date | None = None,
    size: str | None = Query(default=None, pattern="^(PEQUENO|MEDIO|GRANDE)$"),
    category: str | None = Query(default=None, max_length=80),
    max_rate_cents: int | None = Query(default=None, gt=0, le=10**10),
    sort: Literal["distancia", "preco", "avaliacao"] | None = None,
    db: Session = Depends(get_db),
    now: datetime = Depends(get_now),
):
    if (lat is None) != (lon is None):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Informe latitude e longitude juntas.")
    if (start is None) != (end is None) or (start and end and end < start):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Período inválido.")
    if start and end and (end - start).days >= settings.max_calendar_days:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Período de até {settings.max_calendar_days} dias por busca."
        )

    stmt = select(Equipment).where(Equipment.status == "APROVADO")
    for token in normalize(q).split():
        stmt = stmt.where(Equipment.search_text.contains(token, autoescape=True))
    wanted = normalize(category or "")
    if wanted:  # o texto de busca já tem a categoria sem acento: corta no banco, confere exato depois
        stmt = stmt.where(Equipment.search_text.contains(wanted, autoescape=True))
    if max_rate_cents is not None:
        stmt = stmt.where(Equipment.daily_rate_cents <= max_rate_cents)
    if lat is not None and lon is not None:
        # Pré-ordena no banco por distância aproximada, para o teto de candidatos cortar os mais longe.
        k = math.cos(math.radians(lat))
        dlat, dlon = Equipment.lat - lat, (Equipment.lon - lon) * k
        stmt = stmt.order_by(dlat * dlat + dlon * dlon, Equipment.id)
    elif sort == "preco":  # sem localização, o teto de candidatos corta pela ordem pedida
        stmt = stmt.order_by(Equipment.daily_rate_cents, Equipment.id)
    elif sort == "avaliacao":
        avg = Equipment.rating_sum * 1.0 / func.nullif(Equipment.rating_count, 0)
        stmt = stmt.order_by(func.coalesce(avg, 0).desc(), Equipment.rating_count.desc(), Equipment.id)
    else:
        stmt = stmt.order_by(Equipment.id)
    candidates = list(db.scalars(stmt.limit(MAX_CANDIDATES)))
    if size:
        candidates = [eq for eq in candidates if classify(eq.declared_value_cents)[0] == size]
    if wanted:
        candidates = [eq for eq in candidates if normalize(eq.category) == wanted]

    # Proximidade: motor C++ (ou fallback) calcula distâncias e ordena.
    if lat is not None and lon is not None:
        ranked = engine.nearest(lat, lon, [e.lat for e in candidates], [e.lon for e in candidates], radius_km, 0)
        ordered = [(candidates[i], d) for i, d in ranked]
    else:
        ordered = [(eq, None) for eq in sorted(candidates, key=lambda e: (normalize(e.name), e.id))]
    # Ordenação estável: empates ficam na ordem de distância (ou de nome, sem localização).
    if sort == "preco":
        ordered.sort(key=lambda pair: pair[0].daily_rate_cents)
    elif sort == "avaliacao":
        ordered.sort(key=lambda pair: (-(pair[0].rating_sum / pair[0].rating_count) if pair[0].rating_count else 1, -pair[0].rating_count))

    results: list[SearchResult] = []
    if start and end:
        availability.expire_stale(db, now)
    today = today_br(now)
    for eq, dist in ordered:
        free_in_range = None
        if start and end:
            free_in_range = min(availability.free_units(db, eq, start, end, today))
            if free_in_range < 1:
                continue
        base = equipment_out(eq, reveal_private=False)
        results.append(SearchResult(**base.model_dump(), distance_km=dist, free_units_in_range=free_in_range))
        if len(results) >= MAX_RESULTS:
            break
    return results


@router.get("/categories")
def categories(db: Session = Depends(get_db)):
    """Tipos de máquina com anúncio no ar, do mais comum para o menos."""
    rows = db.execute(
        select(Equipment.category, func.count(Equipment.id))
        .where(Equipment.status == "APROVADO")
        .group_by(Equipment.category)
        .order_by(func.count(Equipment.id).desc(), Equipment.category)
    ).all()
    return [{"name": name, "count": n} for name, n in rows]
