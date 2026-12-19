"""Formulários do site (público) e lista de contatos (administração)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..deps import get_db, get_now, require_admin
from ..models import Lead, User
from ..ratelimit import by_ip
from ..schemas import LeadIn, LeadKind, LeadOut, LeadStatus, LeadStatusIn
from ..services import leads as svc

router = APIRouter(tags=["contatos"])


@router.post("/leads", status_code=status.HTTP_201_CREATED, dependencies=[Depends(by_ip("lead"))])
def create_lead(data: LeadIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    svc.create(db, data, now)
    return {"ok": True}  # mesmo para robô: ele não descobre que foi barrado


class _TokenIn(BaseModel):
    token: str = Field(min_length=3, max_length=80)


@router.post("/leads/confirm", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(by_ip("lead"))])
def confirm_alert(data: _TokenIn, db: Session = Depends(get_db), now: datetime = Depends(get_now)):
    lead = svc.lead_from_token(db, data.token)
    if lead.confirmed_at is None:
        lead.confirmed_at = now
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/leads/unsubscribe", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(by_ip("lead"))])
def unsubscribe_alert(data: _TokenIn, db: Session = Depends(get_db)):
    lead = svc.lead_from_token(db, data.token)
    lead.status = "DESCARTADO"
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _query(kind: LeadKind | None, lead_status: LeadStatus | None):
    stmt = select(Lead).order_by(Lead.created_at.desc(), Lead.id.desc())
    if kind:
        stmt = stmt.where(Lead.kind == kind)
    if lead_status:
        stmt = stmt.where(Lead.status == lead_status)
    return stmt


@router.get("/admin/leads", response_model=list[LeadOut])
def list_leads(
    kind: LeadKind | None = None, status: LeadStatus | None = None,  # noqa: A002 - nome do filtro na URL
    _: User = Depends(require_admin), db: Session = Depends(get_db),
):
    return list(db.scalars(_query(kind, status).limit(500)))


@router.get("/admin/leads.csv")
def export_leads(
    kind: LeadKind | None = None, status: LeadStatus | None = None,  # noqa: A002
    _: User = Depends(require_admin), db: Session = Depends(get_db), now: datetime = Depends(get_now),
):
    body = svc.to_csv(list(db.scalars(_query(kind, status))))
    name = f"contatos-ironrent-{now:%Y-%m-%d}.csv"
    return Response(body, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.patch("/admin/leads/{lead_id}", response_model=LeadOut)
def update_lead(lead_id: int, data: LeadStatusIn, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    lead = db.get(Lead, lead_id)
    if lead is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contato não encontrado.")
    lead.status = data.status
    db.commit()
    return lead
