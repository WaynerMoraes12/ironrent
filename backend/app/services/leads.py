"""Contatos do site: gravação, aviso à administração e alertas de máquina disponível."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import engine, mail
from ..br import normalize_phone
from ..config import settings
from ..models import Equipment, Lead
from ..schemas import LeadIn
from ..text import normalize
from ..timeutil import BRT

KIND_LABEL = {"ALERTA": "Quer alugar (avise-me)", "LOCADOR": "Quer anunciar", "CONTATO": "Contato"}
STATUS_LABEL = {"NOVO": "Novo", "EM_CONTATO": "Em contato", "CONVERTIDO": "Convertido", "DESCARTADO": "Descartado"}


def create(db: Session, data: LeadIn, now: datetime) -> Lead | None:
    """Grava o contato. Devolve None quando é robô (campo-isca preenchido)."""
    if data.website:
        return None
    try:
        phone = normalize_phone(data.phone) if data.phone else None
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    lead = Lead(
        kind=data.kind, name=data.name.strip(), email=data.email.lower(), phone=phone,
        city=(data.city or "").strip() or None, lat=data.lat, lon=data.lon,
        machine=(data.machine or "").strip() or None, message=data.message.strip(), source=data.source.strip(),
        consent_at=now, created_at=now,
    )
    db.add(lead)
    db.commit()
    if lead.kind == "ALERTA":
        _send_confirmation(lead)
    if settings.admin_email:
        mail.send(
            settings.admin_email,
            f"Novo contato no site: {KIND_LABEL[lead.kind]}",
            "\n".join(
                f"{label}: {value}"
                for label, value in (
                    ("Nome", lead.name), ("E-mail", lead.email), ("Telefone", lead.phone), ("Cidade", lead.city),
                    ("Máquina", lead.machine), ("Mensagem", lead.message), ("Página", lead.source),
                )
                if value
            ) + f"\n\nVer todos: {mail.link('/admin')}",
        )
    return lead


def lead_token(lead: Lead) -> str:
    """Link do próprio e-mail: confirma o alerta ou cancela. Assinado, não dá para trocar de contato."""
    sig = hmac.new(settings.secret_key.encode(), f"lead:{lead.id}:{lead.email}".encode(), hashlib.sha256).hexdigest()[:32]
    return f"{lead.id}.{sig}"


def lead_from_token(db: Session, token: str) -> Lead:
    lead_id, _, _sig = token.partition(".")
    lead = db.get(Lead, int(lead_id)) if lead_id.isdigit() else None
    if lead is None or lead.kind != "ALERTA" or not hmac.compare_digest(lead_token(lead), token):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Link inválido. Peça o alerta de novo pelo site.")
    return lead


def _send_confirmation(lead: Lead) -> None:
    # O e-mail ainda não foi confirmado: nada do que foi digitado no formulário entra aqui.
    mail.send(
        lead.email,
        "Confirme seu alerta de máquina no IronRent",
        "Alguém pediu, com este e-mail, para ser avisado quando uma máquina aparecer no IronRent.\n\n"
        f"Se foi você, confirme aqui:\n{mail.link('/confirmar-alerta?token=' + lead_token(lead))}\n\n"
        "Se não foi você, ignore este e-mail: sem a confirmação, você não recebe nada.",
    )


def notify_alerts(db: Session, eq: Equipment, now: datetime) -> int:
    """Avisa quem pediu esta máquina perto daqui. Cada pessoa é avisada uma vez. Devolve quantos."""
    text = normalize(f"{eq.name} {eq.category}")
    pending = db.scalars(
        select(Lead).where(
            Lead.kind == "ALERTA", Lead.confirmed_at.is_not(None), Lead.notified_at.is_(None),
            Lead.status != "DESCARTADO", Lead.lat.is_not(None),
        )
    )
    sent = 0
    for lead in pending:
        tokens = normalize(lead.machine or "").split()
        if not tokens or not all(t in text for t in tokens):
            continue
        if engine.haversine_km(lead.lat, lead.lon, eq.lat, eq.lon) > settings.default_radius_km:
            continue
        lead.notified_at, lead.notified_equipment_id = now, eq.id
        mail.send(
            lead.email,
            f"Chegou: {eq.name} disponível perto de você",
            f"Olá, {lead.name}.\n\nVocê pediu para avisar quando aparecesse \"{lead.machine}\" perto de "
            f"{lead.city or 'você'}. Acabou de entrar no IronRent:\n\n{eq.name}, em {eq.city}.\n"
            f"{mail.link(f'/equipment/{eq.id}')}\n\nVeja a agenda e faça a pré-reserva pelo site.\n\n"
            f"Não quer mais avisos? {mail.link('/cancelar-alerta?token=' + lead_token(lead))}",
        )
        sent += 1
    db.commit()
    return sent


_FORMULA = ("=", "+", "-", "@", "\t", "\r")


def _cell(value: object) -> str:
    text = "" if value is None else str(value)
    # Planilhas executam célula que começa com estes sinais: o apóstrofo vira texto.
    return "'" + text if text.startswith(_FORMULA) else text


def to_csv(leads: list[Lead]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")  # ponto e vírgula: o Excel em português abre direto
    w.writerow(["Data", "Tipo", "Situação", "Nome", "E-mail", "Telefone", "Cidade", "Máquina", "Mensagem", "Página"])
    for x in leads:
        w.writerow([
            _cell(x.created_at.astimezone(BRT).strftime("%d/%m/%Y %H:%M")), _cell(KIND_LABEL[x.kind]), _cell(STATUS_LABEL[x.status]),
            _cell(x.name), _cell(x.email), _cell(x.phone), _cell(x.city), _cell(x.machine), _cell(x.message), _cell(x.source),
        ])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
