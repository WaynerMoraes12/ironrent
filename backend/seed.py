"""Dados de demonstração do IronRent.

Uso: ``python seed.py`` (cria as tabelas se preciso). Idempotente: se o admin demo já
existir, não faz nada. Todas as contas usam a senha ``demo1234``.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import engine as calc
from app import models
from app.cities import CITIES
from app.services import ledger
from app.services.verification import classify, new_verification_code
from app.terms import TERM_VERSION
from app.text import normalize
from app.timeutil import today_br

DEMO_PASSWORD = "demo1234"

USERS = [
    ("admin@ironrent.dev", "Administração IronRent", True),
    ("locadora1@ironrent.dev", "Terra Vermelha Locações", False),
    ("locadora2@ironrent.dev", "Barro Forte Máquinas", False),
    ("locadora3@ironrent.dev", "Sítio Boa Vista (José Almeida)", False),
    ("cliente1@ironrent.dev", "Construtora Alicerce", False),
    ("cliente2@ironrent.dev", "Empreiteira Horizonte", False),
]

# (dono, nome, categoria, valor declarado R$, diária R$, unidades, cidade, descrição)
MACHINES = [
    (1, "Retroescavadeira CASE 580N", "Retroescavadeira", 420_000, 1_350, 2, "São Paulo", "4x4, cabine fechada com ar, 2.100 h de uso."),
    (1, "Escavadeira hidráulica 20 t", "Escavadeira", 780_000, 2_600, 1, "São Paulo", "Caçamba de 1,2 m³, esteira com 80% de vida útil."),
    (1, "Mini carregadeira Bobcat S450", "Mini carregadeira", 230_000, 650, 3, "Campinas", "Com vassoura recolhedora e garfo palete."),
    (1, "Rolo compactador liso 11 t", "Rolo compactador", 520_000, 1_500, 1, "Jundiaí", "Vibratório, ideal para base e sub-base."),
    (1, "Plataforma tesoura 10 m", "Plataforma elevatória", 120_000, 380, 4, "São Paulo", "Elétrica, uso interno e externo."),
    (1, "Mini escavadeira 3,5 t", "Mini escavadeira", 260_000, 780, 2, "Sorocaba", "Lâmina frontal, ótima para valas e fundações."),
    (2, "Retroescavadeira JCB 3CX", "Retroescavadeira", 450_000, 1_400, 1, "Belo Horizonte", "Tração 4x4, extensível."),
    (2, "Pá carregadeira 12 t", "Pá carregadeira", 690_000, 2_100, 1, "Belo Horizonte", "Caçamba 2,3 m³."),
    (2, "Motoniveladora 140K", "Motoniveladora", 1_250_000, 3_900, 1, "Uberlândia", "GPS pronto para nivelamento."),
    (2, "Caminhão basculante 14 m³", "Caminhão basculante", 560_000, 1_700, 2, "Juiz de Fora", "Traçado 6x4."),
    (2, "Compactador de solo (sapo)", "Compactador", 14_000, 120, 6, "Belo Horizonte", "Motor 4 tempos a gasolina."),
    (2, "Rolo compactador pé de carneiro", "Rolo compactador", 610_000, 1_650, 1, "Rio de Janeiro", "Para solos coesivos."),
    (3, "Trator agrícola 75 cv", "Trator", 280_000, 700, 1, "Ribeirão Preto", "Com grade aradora e roçadeira."),
    (3, "Trator de esteira D6", "Trator de esteira", 1_480_000, 4_200, 1, "Rio Verde", "Lâmina e escarificador."),
    (3, "Retroescavadeira usada 4x2", "Retroescavadeira", 190_000, 850, 1, "Piracicaba", "Revisada em 2026, boa para obras leves."),
    (3, "Escavadeira 14 t", "Escavadeira", 590_000, 1_900, 1, "Goiânia", "Engate rápido, martelo hidráulico opcional."),
    (1, "Mini carregadeira com rompedor", "Mini carregadeira", 245_000, 720, 1, "Santos", "Rompedor hidráulico incluso."),
    (2, "Manipulador telescópico 14 m", "Manipulador telescópico", 640_000, 1_800, 1, "Curitiba", "Garfo e cesto acoplável."),
    (3, "Betoneira 400 L", "Betoneira", 9_000, 90, 5, "Bauru", "Motor elétrico trifásico."),
    (1, "Gerador 100 kVA", "Gerador", 98_000, 420, 2, "Campinas", "Silenciado, carenado."),
]

PENDING = (2, "Escavadeira 30 t (em análise)", "Escavadeira", 1_100_000, 3_500, 1, "Curitiba", "Aguardando verificação do vídeo.")


def _city(name: str) -> dict:
    return next(c for c in CITIES if c["name"] == name)


def _equipment(owner: models.User, spec: tuple, status: str, today: date) -> models.Equipment:
    _, name, category, value, daily, units, city, desc = spec
    c = _city(city)
    eq = models.Equipment(
        owner_id=owner.id, name=name, category=category, description=desc,
        search_text=normalize(f"{name} {category}"), declared_value_cents=value * 100,
        daily_rate_cents=daily * 100, units=units, lat=c["lat"], lon=c["lon"],
        city=f"{c['name']}/{c['uf']}", status=status, verification_code=new_verification_code(),
    )
    eq.windows.append(models.AvailabilityWindow(start_date=today - timedelta(days=30), end_date=today + timedelta(days=120)))
    return eq


def _booking(db: Session, eq: models.Equipment, customer: models.User, start: date, days: int, status: str, now: datetime) -> models.Booking:
    size, bps = classify(eq.declared_value_cents)
    subtotal, fee, payout = calc.quote(eq.daily_rate_cents, days, 1, bps)
    b = models.Booking(
        equipment_id=eq.id, customer_id=customer.id, start_date=start, end_date=start + timedelta(days=days - 1),
        units=1, status=status, daily_rate_cents=eq.daily_rate_cents, declared_value_cents=eq.declared_value_cents,
        size_class=size, fee_bps=bps, subtotal_cents=subtotal, fee_cents=fee, payout_cents=payout,
        term_version=TERM_VERSION, term_accepted_at=now - timedelta(days=10), payment_id="sim_seed",
    )
    db.add(b)
    db.flush()
    ledger.record_rental_charge(db, b, subtotal, fee, payout, eq.owner_id)
    return b


def demo_password() -> str | None:
    """Senha das contas de exemplo, ou None se a carga não é permitida.

    Local: demo1234 (ou IRONRENT_DEMO_PASSWORD). Site público (produção): só com IRONRENT_DEMO=1
    e uma senha própria de 12+ caracteres em IRONRENT_DEMO_PASSWORD, porque o admin de exemplo vê
    os contatos que o site recebe.
    """
    import os

    from app.config import settings

    own = os.environ.get("IRONRENT_DEMO_PASSWORD", "")
    if settings.env != "production":
        return own or DEMO_PASSWORD
    if settings.demo and len(own) >= 12:
        return own
    return None


def seed_allowed() -> bool:
    return demo_password() is not None


def seed(db: Session, now: datetime | None = None, password: str = DEMO_PASSWORD) -> bool:
    """Popula o banco. Devolve False se já havia dados de demonstração."""
    from app.security import hash_password

    now = now or datetime.now(timezone.utc)
    if db.scalar(select(models.User).where(models.User.email == USERS[0][0])):
        return False
    today = today_br(now)
    pw = hash_password(password)
    users = [models.User(email=e, name=n, is_admin=a, password_hash=pw) for e, n, a in USERS]
    db.add_all(users)
    db.flush()
    owners = {1: users[1], 2: users[2], 3: users[3]}
    c1, c2 = users[4], users[5]

    eqs = [_equipment(owners[s[0]], s, "APROVADO", today) for s in MACHINES]
    eqs.append(_equipment(owners[PENDING[0]], PENDING, "EM_ANALISE", today))
    db.add_all(eqs)
    db.flush()

    # Locações em estados variados para a demonstração.
    _booking(db, eqs[0], c1, today + timedelta(days=5), 3, "PAGA", now)

    running = _booking(db, eqs[2], c1, today - timedelta(days=2), 5, "EM_ANDAMENTO", now)
    running.started_at = now - timedelta(days=2)

    returned = _booking(db, eqs[6], c2, today - timedelta(days=8), 4, "DEVOLVIDA", now)
    returned.started_at = now - timedelta(days=8)
    returned.returned_date = returned.end_date
    returned.returned_at = now - timedelta(days=4)
    returned.damage_items.append(models.DamageItem(unit_index=0, pct_bps=300, description="Farol traseiro quebrado e lataria riscada."))
    returned.damage_status = "PENDENTE"
    returned.damage_amount_cents = calc.damage_amount(returned.declared_value_cents, [300])

    disputed = _booking(db, eqs[3], c2, today - timedelta(days=12), 3, "EM_DISPUTA", now)
    disputed.started_at = now - timedelta(days=12)
    disputed.returned_date = disputed.end_date
    disputed.returned_at = now - timedelta(days=9)
    disputed.damage_items.append(models.DamageItem(unit_index=0, pct_bps=1500, description="Vazamento no cilindro hidráulico."))
    disputed.damage_status = "CONTESTADO"
    disputed.damage_amount_cents = calc.damage_amount(disputed.declared_value_cents, [1500])
    disputed.dispute_reason = "O vazamento já existia na retirada; está nas fotos que tirei no dia."

    done = _booking(db, eqs[12], c1, today - timedelta(days=20), 2, "CONCLUIDA", now)
    done.started_at = now - timedelta(days=20)
    done.returned_date = done.end_date
    done.returned_at = now - timedelta(days=18)
    ledger.release_payouts(db, done)

    db.commit()
    return True


if __name__ == "__main__":
    import sys

    from app.db import SessionLocal, engine

    password = demo_password()
    if password is None:
        sys.exit(
            "Recusado: em produção, os dados de exemplo só são criados com IRONRENT_DEMO=1 e uma senha própria"
            " de 12+ caracteres em IRONRENT_DEMO_PASSWORD."
        )

    from app import migrate

    migrate.upgrade(engine)
    with SessionLocal() as session:
        created = seed(session, password=password)
    print("Dados de demonstração criados." if created else "Dados de demonstração já existiam.")
    shown = password if password == DEMO_PASSWORD else "a de IRONRENT_DEMO_PASSWORD"
    print(f"Contas: {', '.join(e for e, _, _ in USERS)} — senha: {shown}")
