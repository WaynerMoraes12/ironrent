from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base, UTCDateTime, utcnow


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    cpf_cnpj: Mapped[str | None] = mapped_column(String(14), nullable=True)
    pix_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pix_key_type: Mapped[str | None] = mapped_column(String(8), nullable=True)  # CPF|CNPJ|EMAIL|PHONE|EVP
    # Sobe a cada troca de senha: tokens antigos deixam de valer.
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    provider_customer_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # cadastro no gateway


class Lead(Base):
    """Contato captado no site: quem quer alugar e não achou, quem quer anunciar, ou contato geral."""

    __tablename__ = "leads"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), index=True)  # ALERTA | LOCADOR | CONTATO
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    machine: Mapped[str | None] = mapped_column(String(160), nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(40), default="")  # página de origem
    consent_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[str] = mapped_column(String(12), default="NOVO", index=True)  # NOVO|EM_CONTATO|CONVERTIDO|DESCARTADO
    # Alerta só vale depois que a pessoa confirma pelo link enviado ao e-mail dela.
    confirmed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    notified_equipment_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)


class PasswordReset(Base):
    __tablename__ = "password_resets"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)  # sha256 do token do link
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class Equipment(Base):
    __tablename__ = "equipments"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    search_text: Mapped[str] = mapped_column(Text, default="")  # nome+categoria sem acento, minúsculo
    declared_value_cents: Mapped[int] = mapped_column(BigInteger)
    daily_rate_cents: Mapped[int] = mapped_column(BigInteger)
    units: Mapped[int] = mapped_column(Integer, default=1)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    city: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="EM_ANALISE", index=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_code: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    # Soma e quantidade das avaliações visíveis: a média sai daqui, sem consulta extra na busca.
    rating_sum: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    rating_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Horímetro: cada diária inclui hours_per_day horas de uso; a hora a mais custa extra_hour_cents
    # (sem valor, a diária dividida pelas horas incluídas, arredondada para cima).
    hours_per_day: Mapped[int] = mapped_column(Integer, default=8, server_default="8")
    extra_hour_cents: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    owner: Mapped[User] = relationship()
    media: Mapped[list[EquipmentMedia]] = relationship(back_populates="equipment", cascade="all, delete-orphan")
    photos: Mapped[list[EquipmentPhoto]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan", order_by="EquipmentPhoto.id"
    )
    windows: Mapped[list[AvailabilityWindow]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan", order_by="AvailabilityWindow.start_date"
    )


class EquipmentMedia(Base):
    __tablename__ = "equipment_media"
    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipments.id"), index=True)
    kind: Mapped[str] = mapped_column(String(12))  # VIDEO | DOCUMENTO | FOTO
    original_name: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    equipment: Mapped[Equipment] = relationship(back_populates="media")


class EquipmentPhoto(Base):
    """Foto do anúncio: original guardada e versão tratada (fundo branco ou só ajustada)."""

    __tablename__ = "equipment_photos"
    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipments.id"), index=True)
    original_path: Mapped[str] = mapped_column(String(255))
    treated_path: Mapped[str] = mapped_column(String(255))
    treatment: Mapped[str] = mapped_column(String(16))  # FUNDO_BRANCO | AJUSTADA
    use_treated: Mapped[bool] = mapped_column(Boolean, default=True)
    # Moderação: foto nova só aparece para clientes quando APROVADA (junto com o anúncio ou sozinha).
    review_status: Mapped[str] = mapped_column(String(12), default="PENDENTE")  # PENDENTE | APROVADA | RECUSADA
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Crédito de foto de terceiros (só as de demonstração, do Wikimedia Commons): autor e licença.
    credit: Mapped[str | None] = mapped_column(String(300), nullable=True)
    credit_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    equipment: Mapped[Equipment] = relationship(back_populates="photos")


class AvailabilityWindow(Base):
    __tablename__ = "availability_windows"
    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipments.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    equipment: Mapped[Equipment] = relationship(back_populates="windows")


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[int] = mapped_column(primary_key=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipments.id"), index=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    units: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), index=True)
    # Cópia das condições no momento da reserva.
    daily_rate_cents: Mapped[int] = mapped_column(BigInteger)
    declared_value_cents: Mapped[int] = mapped_column(BigInteger)
    size_class: Mapped[str] = mapped_column(String(10))
    fee_bps: Mapped[int] = mapped_column(Integer)
    subtotal_cents: Mapped[int] = mapped_column(BigInteger)
    fee_cents: Mapped[int] = mapped_column(BigInteger)
    payout_cents: Mapped[int] = mapped_column(BigInteger)
    term_version: Mapped[str] = mapped_column(String(20))
    term_accepted_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Link de pagamento do gateway enquanto a cobrança está pendente.
    payment_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Pagamento que chegou sem vaga (ou depois de cancelada) e foi devolvido.
    payment_refunded_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    returned_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    extra_days: Mapped[int] = mapped_column(Integer, default=0)
    extra_subtotal_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    cancelled_by: Mapped[str | None] = mapped_column(String(12), nullable=True)  # CLIENTE | LOCADOR | SISTEMA
    damage_status: Mapped[str] = mapped_column(String(12), default="NENHUM")
    damage_amount_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    dispute_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Cobrança lançada só pelo locador (não comparecimento, diárias extras): o cliente pode contestar
    # até charge_contest_until; o repasse dessa locação espera o prazo ou a decisão.
    charge_contest_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    charge_contest: Mapped[str | None] = mapped_column(String(12), nullable=True)  # ABERTA|MANTIDA|REVERTIDA|ENCERRADA
    charge_contest_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    unused_days: Mapped[int] = mapped_column(Integer, default=0)  # devolução antecipada
    unused_refund_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    owner_penalty_cents: Mapped[int] = mapped_column(BigInteger, default=0)  # locador cancelou locação paga
    extra_payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # cobrança das diárias extras
    # Cancelamento pelo cliente perto da retirada: parte fica com o locador. Se as datas forem alugadas de
    # novo, volta ao cliente na proporção; o repasse do que sobrou espera cancel_fee_until (fim do período).
    cancel_fee_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    cancel_fee_refunded_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    cancel_fee_until: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # Frota do anúncio no cancelamento: aumentar as unidades depois não pode diminuir a devolução.
    cancel_fleet_units: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Horímetro (cópia das condições na reserva; leituras em décimos de hora).
    hours_per_day: Mapped[int] = mapped_column(Integer, default=8, server_default="8")
    extra_hour_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    meter_start_tenths: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    meter_end_tenths: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    extra_hours_tenths: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    extra_hours_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    # Prorrogações pagas (dias somados ao fim da locação).
    extended_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    equipment: Mapped[Equipment] = relationship()
    customer: Mapped[User] = relationship()
    damage_items: Mapped[list[DamageItem]] = relationship(
        back_populates="booking", cascade="all, delete-orphan", order_by="DamageItem.unit_index"
    )


class DamageItem(Base):
    __tablename__ = "damage_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    unit_index: Mapped[int] = mapped_column(Integer)
    pct_bps: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text, default="")
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    booking: Mapped[Booking] = relationship(back_populates="damage_items")


class ChargeRequest(Base):
    """Cobrança feita depois da reserva (diárias extras, dano). Com gateway, o cliente paga por um link;
    enquanto ela estiver pendente, o repasse daquela locação espera."""

    __tablename__ = "charge_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # DIARIAS_EXTRAS | HORAS_EXTRAS | DANO | PRORROGACAO
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    payment_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    payment_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # PENDENTE | PAGA | CANCELADA | EXPIRADA (prorrogação não paga no prazo) | ESTORNADA
    status: Mapped[str] = mapped_column(String(10), default="PENDENTE")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    # Prorrogação: nova data final e prazo do pagamento (enquanto pendente, os dias ficam guardados).
    extend_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    refunded_cents: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")


class Payout(Base):
    """Dinheiro que sai da plataforma por PIX: saque do locador ou multa paga ao cliente."""

    __tablename__ = "payouts"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id"), nullable=True, index=True)
    kind: Mapped[str] = mapped_column(String(8))  # SAQUE | MULTA
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    pix_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pix_key_type: Mapped[str | None] = mapped_column(String(8), nullable=True)
    transfer_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # AGUARDANDO_CHAVE (sem chave PIX) | PENDENTE | CONCLUIDO | FALHOU
    status: Mapped[str] = mapped_column(String(16), default="PENDENTE", index=True)
    fail_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    done_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)


class WebhookEvent(Base):
    """Eventos do gateway já processados: a entrega é "pelo menos uma vez"."""

    __tablename__ = "webhook_events"
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    event: Mapped[str] = mapped_column(String(60))
    received_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)  # None = plataforma
    kind: Mapped[str] = mapped_column(String(16))  # CHARGE|FEE|PAYOUT|REFUND|DAMAGE_CHARGE|DAMAGE_CREDIT
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class RateHit(Base):
    """Uma tentativa contada pelo limite de requisições (no banco, para valer entre instâncias).

    A chave é um hash: nem IP nem e-mail ficam guardados.
    """

    __tablename__ = "rate_hits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(32), index=True)
    at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)


class Review(Base):
    """Avaliação do cliente sobre uma locação que terminou (uma por locação); o locador responde uma vez."""

    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), unique=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipments.id"), index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str] = mapped_column(Text, default="")
    owner_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_reply_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    hidden_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    hidden_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # denúncia do locador: aberta até a moderação manter ou esconder (report_closed_at)
    reported_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    report_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    report_closed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    equipment: Mapped[Equipment] = relationship()
    author: Mapped[User] = relationship(foreign_keys=[author_id])
    owner: Mapped[User] = relationship(foreign_keys=[owner_id])


class BookingMessage(Base):
    """Mensagem entre cliente e locador dentro de uma locação."""

    __tablename__ = "booking_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    masked: Mapped[bool] = mapped_column(Boolean, default=False)  # telefone/e-mail escondidos (antes do pagamento)
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    sender: Mapped[User] = relationship()


class RebookingCredit(Base):
    """Um dia em que uma locação nova paga (ou prorrogada) ocupou vaga aberta por um cancelamento com
    retenção, e com quantas unidades.

    Registrado no pagamento, quando a ordem dos acontecimentos ainda é conhecida; só vira devolução no fim
    do período cancelado, e só para os dias em que a locação nova de fato ficou com a máquina."""

    __tablename__ = "rebooking_credit_days"
    __table_args__ = (UniqueConstraint("cancelled_booking_id", "new_booking_id", "day", name="uq_rebooking_credit_day"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    cancelled_booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    new_booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    units: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class IdempotencyKey(Base):
    """Resposta guardada de um pedido com cabeçalho Idempotency-Key (reserva, pagamento, saque).

    O mesmo usuário repetindo a mesma chave recebe a resposta da primeira vez, sem executar de novo.
    Sem resposta (response_status nulo) = o primeiro pedido ainda está rodando.
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    key: Mapped[str] = mapped_column(String(80))
    scope: Mapped[str] = mapped_column(String(120))  # "POST /bookings/12/pay"
    request_hash: Mapped[str] = mapped_column(String(64))
    response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
