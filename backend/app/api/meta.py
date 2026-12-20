import os

from fastapi import APIRouter

from ..cities import CITIES
from ..config import settings

router = APIRouter(tags=["meta"])


@router.get("/cities")
def cities():
    return CITIES


@router.get("/config")
def site_config():
    """O que o site e o app precisam saber da operação (público, sem segredos)."""
    return {
        "tiers": [{"name": t.name, "max_value_cents": t.max_value_cents, "fee_bps": t.fee_bps} for t in settings.tiers],
        "demo": settings.demo,
        # Dica de login das contas de exemplo: só fora de produção, onde a senha é a padrão (ou a local).
        "demo_login": (
            {"password": os.environ.get("IRONRENT_DEMO_PASSWORD") or "demo1234"}
            if settings.demo and settings.env != "production" else None
        ),
        "payments": settings.payments,
        "test_payments": settings.payments != "asaas" or settings.asaas_env != "production",
        "upload_mode": "blob" if settings.storage == "blob" else "multipart",
        "whatsapp": settings.whatsapp or None,
        "company": {
            "name": settings.company_name or None,
            "cnpj": settings.company_cnpj or None,
            "contact_email": settings.contact_email or None,
            "dpo_email": settings.dpo_email or None,
        },
    }
