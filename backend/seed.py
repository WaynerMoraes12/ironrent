"""Dados de demonstração do IronRent.

Uso: ``python seed.py`` (cria as tabelas se preciso). Idempotente: se o admin demo já
existir, não faz nada. Todas as contas usam a senha ``demo1234``.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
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
    ("cliente3@ironrent.dev", "Marques Engenharia", False),
    ("cliente4@ironrent.dev", "Pavimenta Sul", False),
    ("cliente5@ironrent.dev", "Construtora Vale Verde", False),
]

# Locações antigas já encerradas, com a avaliação do cliente (e às vezes a resposta do locador):
# (máquina em MACHINES, cliente 1–5, começou há N dias, diárias, nota, comentário, resposta)
PAST_REVIEWS = [
    (0, 3, 70, 5, 5, "Máquina bem conservada, chegou no canteiro no horário combinado.", None),
    (0, 4, 45, 3, 4, "Boa retro, ar-condicionado funcionando. Só a retirada no fim demorou um pouco.",
     "Obrigado! Agora deixamos o caminhão da retirada agendado já na entrega."),
    (1, 1, 60, 7, 5, "Escavadeira forte, esteira em bom estado. Rendeu muito na terraplenagem.", None),
    (2, 5, 25, 2, 3, "Funcionou, mas a vassoura recolhedora veio com as cerdas gastas.",
     "Trocamos a vassoura depois da sua locação. Obrigado pelo aviso."),
    (6, 1, 65, 4, 5, "Retro muito bem cuidada, manual e chave reserva junto. Voltaremos a alugar.", None),
    (7, 4, 40, 4, 5, "Pá carregadeira sem nenhum vazamento, pneus bons. Recomendo.", None),
    (9, 3, 35, 5, 4, "Caminhão em dia e com a documentação certinha.", None),
    (10, 5, 20, 2, 5, "Sapo pequeno, mas resolveu as valas da calçada em dois dias.", None),
    (12, 2, 55, 3, 5, "Trator simples e confiável, veio com a grade como prometido.", None),
    (13, 5, 50, 10, 5, "D6T impecável. Fechamos a abertura da estrada antes do prazo.", None),
    (13, 2, 30, 6, 4, "Ótima máquina. O frete até a fazenda é à parte, combine antes.",
     "Isso mesmo, o transporte é combinado à parte. Deixamos isso escrito no anúncio."),
]

# (dono, nome, categoria, valor declarado R$, diária R$, unidades, cidade, descrição, foto em fotos_demo/)
# Os nomes seguem o modelo que aparece na foto, para o anúncio não prometer outra máquina.
MACHINES = [
    (1, "Retroescavadeira Case 580N", "Retroescavadeira", 420_000, 1_350, 2, "São Paulo", "4x4, cabine fechada com ar, 2.100 h de uso.", "retro-case-580n"),
    (1, "Escavadeira hidráulica CAT 320", "Escavadeira", 780_000, 2_600, 1, "São Paulo", "20 t, caçamba de 1,2 m³, esteira com 80% de vida útil.", "escavadeira-cat-320"),
    (1, "Mini carregadeira Bobcat S630", "Mini carregadeira", 230_000, 650, 3, "Campinas", "Com vassoura recolhedora e garfo palete.", "bobcat-s630"),
    (1, "Rolo compactador liso CAT CS663E", "Rolo compactador", 520_000, 1_500, 1, "Jundiaí", "Vibratório, ideal para base e sub-base.", "rolo-liso-cat-cs663e"),
    (1, "Plataforma tesoura elétrica", "Plataforma elevatória", 120_000, 380, 4, "São Paulo", "Elétrica, uso interno e externo.", "plataforma-tesoura"),
    (1, "Mini escavadeira Kubota KX71-3", "Mini escavadeira", 260_000, 780, 2, "Sorocaba", "Lâmina frontal, ótima para valas e fundações.", "mini-escavadeira-kubota"),
    (2, "Retroescavadeira JCB 3CX", "Retroescavadeira", 450_000, 1_400, 1, "Belo Horizonte", "Tração 4x4, extensível.", "retro-jcb-3cx"),
    (2, "Pá carregadeira CAT 950K", "Pá carregadeira", 690_000, 2_100, 1, "Belo Horizonte", "Caçamba de 3 m³.", "pa-carregadeira-cat-950k"),
    (2, "Motoniveladora CAT 120H", "Motoniveladora", 1_250_000, 3_900, 1, "Uberlândia", "Pronta para nivelamento com GPS.", "motoniveladora-cat-120h"),
    (2, "Caminhão basculante Mercedes-Benz Arocs", "Caminhão basculante", 560_000, 1_700, 2, "Juiz de Fora", "Traçado 8x4, caçamba de 14 m³.", "basculante-arocs"),
    (2, "Compactador de solo (sapo) Wacker Neuson", "Compactador", 14_000, 120, 6, "Belo Horizonte", "Motor a gasolina, ideal para valas e calçadas.", "compactador-sapo"),
    (2, "Rolo compactador pé de carneiro", "Rolo compactador", 610_000, 1_650, 1, "Rio de Janeiro", "Para solos coesivos.", "rolo-pe-de-carneiro"),
    (3, "Trator Massey Ferguson 290", "Trator", 280_000, 700, 1, "Ribeirão Preto", "Acompanha grade aradora e roçadeira.", "trator-mf-290"),
    (3, "Trator de esteira CAT D6T", "Trator de esteira", 1_480_000, 4_200, 1, "Rio Verde", "Lâmina e escarificador.", "trator-esteira-d6t"),
    (3, "Retroescavadeira Case 580M usada", "Retroescavadeira", 190_000, 850, 1, "Piracicaba", "Revisada em 2026, boa para obras leves.", "retro-case-580m"),
    (3, "Escavadeira CAT 315", "Escavadeira", 590_000, 1_900, 1, "Goiânia", "15 t, engate rápido, martelo hidráulico opcional.", "escavadeira-cat-315"),
    (1, "Mini carregadeira Bobcat S570", "Mini carregadeira", 245_000, 720, 1, "Santos", "Acompanha rompedor hidráulico acoplável.", "bobcat-s570"),
    (2, "Manipulador telescópico 3 t", "Manipulador telescópico", 640_000, 1_800, 1, "Curitiba", "Com estabilizadores, garfo e cesto acoplável.", "manipulador-telescopico"),
    (3, "Betoneira 400 L", "Betoneira", 9_000, 90, 5, "Bauru", "Com motor e rodas para mudar de lugar na obra.", "betoneira"),
    (1, "Gerador 100 kVA em reboque", "Gerador", 98_000, 420, 2, "Campinas", "Silenciado, carenado.", "gerador-100kva"),
]

PENDING = (2, "Escavadeira CAT 320 (em análise)", "Escavadeira", 1_100_000, 3_500, 1, "Curitiba", "Aguardando verificação do vídeo.", "escavadeira-cat-320-analise")

PHOTOS_DIR = Path(__file__).resolve().parent / "fotos_demo"


def _city(name: str) -> dict:
    return next(c for c in CITIES if c["name"] == name)


def _equipment(owner: models.User, spec: tuple, status: str, today: date) -> models.Equipment:
    _, name, category, value, daily, units, city, desc, _photo = spec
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


def _past_review(db: Session, eq: models.Equipment, customer: models.User, start: date, days: int, rating: int,
                 comment: str, reply: str | None, now: datetime) -> None:
    b = _booking(db, eq, customer, start, days, "CONCLUIDA", now)
    begun = datetime(start.year, start.month, start.day, 11, tzinfo=timezone.utc)
    b.created_at = begun - timedelta(days=6)
    b.term_accepted_at = b.created_at
    b.started_at = begun
    b.returned_date = b.end_date
    b.returned_at = begun + timedelta(days=days - 1, hours=8)
    ledger.release_payouts(db, b)
    written = b.returned_at + timedelta(days=1)
    db.add(models.Review(
        booking_id=b.id, equipment_id=eq.id, owner_id=eq.owner_id, author_id=customer.id, rating=rating,
        comment=comment, owner_reply=reply, owner_reply_at=written + timedelta(hours=5) if reply else None, created_at=written,
    ))
    eq.rating_sum += rating
    eq.rating_count += 1


def _photo_sources() -> dict[str, dict]:
    path = PHOTOS_DIR / "fontes.json"
    if not path.exists():
        return {}
    return {item["slug"]: item for item in json.loads(path.read_text(encoding="utf-8")) if item.get("tratamento")}


def _license_pt(license_: str) -> str:
    return "domínio público" if license_.lower() == "public domain" else license_


def attach_demo_photos(db: Session) -> int:
    """Põe a foto real em cada máquina de demonstração que está sem foto. Devolve quantas ganharam.

    Roda também num banco de demonstração antigo (anterior às fotos) sem duplicar nada, e não mexe
    em máquina que já tem foto. Fotos do Wikimedia Commons, com autor e licença no crédito.
    """
    from app.services.media import write_media

    sources = _photo_sources()
    owners = {i + 1: email for i, (email, _, _) in enumerate(USERS[1:4])}
    added = 0
    for spec, review in [(m, "APROVADA") for m in MACHINES] + [(PENDING, "PENDENTE")]:
        source = sources.get(spec[8])
        if source is None:
            continue
        eq = db.scalar(
            select(models.Equipment).join(models.User, models.Equipment.owner_id == models.User.id)
            .where(models.User.email == owners[spec[0]], models.Equipment.name == spec[1])
        )
        has_photo = eq is not None and db.scalar(
            select(func.count(models.EquipmentPhoto.id)).where(models.EquipmentPhoto.equipment_id == eq.id)
        )
        if eq is None or has_photo:  # conta no banco: a lista em memória pode estar velha
            continue
        original = write_media((PHOTOS_DIR / f"{source['slug']}-original.jpg").read_bytes(), ".jpg")
        treated = write_media((PHOTOS_DIR / f"{source['slug']}-tratada.jpg").read_bytes(), ".jpg")
        eq.photos.append(models.EquipmentPhoto(
            original_path=original, treated_path=treated, treatment=source["tratamento"],
            use_treated=source.get("usar_tratada", True),
            review_status=review, credit=f"{source['autor']} ({_license_pt(source['licenca'])}), via Wikimedia Commons",
            credit_url=source["pagina"],
        ))
        added += 1
    db.commit()
    return added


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
    customers = {i + 1: u for i, u in enumerate(users[4:9])}

    eqs = [_equipment(owners[s[0]], s, "APROVADO", today) for s in MACHINES]
    eqs.append(_equipment(owners[PENDING[0]], PENDING, "EM_ANALISE", today))
    db.add_all(eqs)
    db.flush()

    # Locações em estados variados para a demonstração.
    paid = _booking(db, eqs[0], c1, today + timedelta(days=5), 3, "PAGA", now)
    for hours_ago, sender, body in (
        (26, c1, "Bom dia! A obra fica na Av. Industrial, 1.450, em Guarulhos. Dá para entregar às 7h do primeiro dia?"),
        (25, owners[1], "Bom dia! Às 7h dá, sim. Levamos na prancha; precisa ter espaço para ela manobrar na entrada."),
        (3, c1, "Perfeito, o portão tem 6 m. Nosso encarregado, o Paulo, recebe a máquina."),
    ):
        db.add(models.BookingMessage(
            booking_id=paid.id, sender_id=sender.id, body=body, created_at=now - timedelta(hours=hours_ago),
            read_at=now - timedelta(hours=hours_ago - 1) if hours_ago > 3 else None,
        ))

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

    for idx, who, ago, days, rating, comment, reply in PAST_REVIEWS:
        _past_review(db, eqs[idx], customers[who], today - timedelta(days=ago), days, rating, comment, reply, now)

    db.commit()
    attach_demo_photos(db)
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
        photos = attach_demo_photos(session)
    print("Dados de demonstração criados." if created else "Dados de demonstração já existiam.")
    if photos:
        print(f"Fotos reais postas em {photos} máquinas.")
    shown = password if password == DEMO_PASSWORD else "a de IRONRENT_DEMO_PASSWORD"
    print(f"Contas: {', '.join(e for e, _, _ in USERS)} — senha: {shown}")
