from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    name: str
    is_admin: bool
    phone: str | None = None
    cpf_cnpj: str | None = None
    pix_key: str | None = None
    pix_key_type: str | None = None


class ProfileIn(BaseModel):
    """Só os campos enviados mudam; null apaga (menos o nome)."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=30)
    cpf_cnpj: str | None = Field(default=None, max_length=20)
    pix_key: str | None = Field(default=None, max_length=80)
    pix_key_type: Literal["CPF", "CNPJ", "EMAIL", "PHONE", "EVP"] | None = None
    current_password: str | None = Field(default=None, max_length=200)  # obrigatória para trocar a chave PIX


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=20, max_length=100)
    password: str = Field(min_length=8, max_length=128)


class RegisterIn(BaseModel):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    token: str
    user: UserOut


# ---------- Equipamentos ----------
from datetime import date  # noqa: E402


class EquipmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=4000)
    declared_value_cents: int = Field(gt=0, le=10**12)
    daily_rate_cents: int = Field(gt=0, le=10**10)
    units: int = Field(ge=1, le=100)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    city: str = Field(min_length=2, max_length=120)
    hours_per_day: int = Field(default=8, ge=1, le=24)  # horas de uso incluídas em cada diária
    extra_hour_cents: int | None = Field(default=None, gt=0, le=10**9)  # sem valor: diária ÷ horas incluídas


class EquipmentPatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=4000)
    declared_value_cents: int | None = Field(default=None, gt=0, le=10**12)
    daily_rate_cents: int | None = Field(default=None, gt=0, le=10**10)
    units: int | None = Field(default=None, ge=1, le=100)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    city: str | None = Field(default=None, min_length=2, max_length=120)
    hours_per_day: int | None = Field(default=None, ge=1, le=24)
    extra_hour_cents: int | None = Field(default=None, gt=0, le=10**9)


class MediaOut(BaseModel):
    id: int
    kind: str
    original_name: str
    url: str


class PhotoOut(BaseModel):
    id: int
    url: str  # a versão escolhida pelo locador
    original_url: str
    treated_url: str
    treatment: str  # FUNDO_BRANCO | AJUSTADA
    use_treated: bool
    review_status: str = "APROVADA"  # PENDENTE | APROVADA | RECUSADA
    review_reason: str | None = None
    credit: str | None = None  # "Autor (licença), via Wikimedia Commons" nas fotos de demonstração
    credit_url: str | None = None


class ApproveIn(BaseModel):
    """Fotos que o admin viu ao aprovar o anúncio; as demais seguem para a fila de fotos."""

    photo_ids: list[int] = Field(default_factory=list, max_length=100)


class AdminPhotoOut(BaseModel):
    """Foto nova de anúncio já aprovado, aguardando moderação."""

    equipment_id: int
    equipment_name: str
    owner_name: str
    photo: PhotoOut


class PhotoChoiceIn(BaseModel):
    use_treated: bool


class WindowIn(BaseModel):
    start_date: date
    end_date: date


class WindowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    start_date: date
    end_date: date


class EquipmentOut(BaseModel):
    id: int
    owner_id: int
    owner_name: str
    name: str
    category: str
    description: str
    declared_value_cents: int
    daily_rate_cents: int
    units: int
    lat: float
    lon: float
    city: str
    status: str
    rejection_reason: str | None
    verification_code: str | None
    size_class: str
    fee_bps: int
    media: list[MediaOut]
    photos: list[PhotoOut]
    windows: list[WindowOut]
    rating_avg: float | None = None  # média das avaliações visíveis (uma casa decimal)
    rating_count: int = 0
    hours_per_day: int = 8
    extra_hour_cents: int = 0  # preço da hora além da franquia


class RejectIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class CalendarDay(BaseModel):
    date: date
    free_units: int


class SearchResult(EquipmentOut):
    distance_km: float | None
    free_units_in_range: int | None


# ---------- Locações ----------
from datetime import datetime  # noqa: E402


class BookingIn(BaseModel):
    equipment_id: int
    start_date: date
    end_date: date
    units: int = Field(ge=1, le=100)
    accept_terms: bool
    term_version: str


class ExtendIn(BaseModel):
    end_date: date  # nova data de devolução


class PayIn(BaseModel):
    method: Literal["PIX", "CARTAO"]
    card_number: str | None = Field(default=None, max_length=25)


class DamageItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    unit_index: int
    pct_bps: int
    description: str
    photo_url: str | None = None


class BookingOut(BaseModel):
    id: int
    equipment_id: int
    equipment_name: str
    equipment_city: str
    owner_id: int
    owner_name: str
    customer_id: int
    customer_name: str
    start_date: date
    end_date: date
    days: int
    units: int
    status: str
    daily_rate_cents: int
    declared_value_cents: int
    size_class: str
    fee_bps: int
    subtotal_cents: int
    fee_cents: int
    payout_cents: int
    term_version: str
    term_accepted_at: datetime
    expires_at: datetime | None
    started_at: datetime | None
    returned_date: date | None
    extra_days: int
    extra_subtotal_cents: int
    cancelled_by: str | None
    damage_status: str
    damage_amount_cents: int
    dispute_reason: str | None
    charge_contest_until: datetime | None = None
    charge_contest: str | None = None
    charge_contest_reason: str | None = None
    unused_days: int = 0
    unused_refund_cents: int = 0
    owner_penalty_cents: int = 0
    # Política de cancelamento: até cancel_free_until, de graça; até cancel_half_until, metade; depois, tudo
    # (no máximo uma semana de diárias). cancel_fee_* = quanto ficou retido e quanto já voltou por realocação.
    cancel_free_until: date | None = None
    cancel_half_until: date | None = None
    cancel_fee_cents: int = 0
    cancel_fee_refunded_cents: int = 0
    # Horímetro: franquia por diária, preço da hora excedente, leituras e o que passou da franquia.
    hours_per_day: int = 8
    extra_hour_cents: int = 0
    meter_start: float | None = None
    meter_end: float | None = None
    extra_hours: float = 0
    extra_hours_cents: int = 0
    extended_days: int = 0  # dias somados por prorrogações pagas
    owner_penalty_paid_cents: int = 0  # quanto da multa já chegou ao cliente (o resto espera o saldo do locador)
    owner_net_cents: int = 0  # o que o locador recebe de fato, depois de reembolsos e multa
    fee_total_cents: int = 0  # taxa da plataforma somada no extrato (reserva, prorrogações, horas extras, devoluções)
    payment_url: str | None = None  # página de pagamento do gateway, enquanto a pré-reserva espera
    charge_requests: list["ChargeRequestOut"] = []  # cobranças depois da reserva (diárias extras, dano)
    damage_items: list[DamageItemOut]
    # telefones das duas partes, só depois do pagamento (para combinar entrega e retirada)
    owner_phone: str | None = None
    customer_phone: str | None = None
    review: "ReviewOut | None" = None  # a avaliação do cliente, se já fez
    review_until: datetime | None = None  # até quando o cliente pode avaliar (60 dias depois da devolução)
    created_at: datetime


class BalanceOut(BaseModel):
    pending_cents: int
    available_cents: int


class DamageItemIn(BaseModel):
    unit_index: int = Field(ge=0)
    pct_bps: int = Field(ge=0, le=10_000)
    description: str = Field(default="", max_length=1000)


class StartIn(BaseModel):
    meter_start: float | None = Field(default=None, ge=0, le=1_000_000)  # horímetro na retirada, em horas (1234,5)


class ReturnIn(BaseModel):
    items: list[DamageItemIn] = Field(default_factory=list, max_length=100)
    returned_date: date | None = None  # padrão: hoje
    meter_end: float | None = Field(default=None, ge=0, le=1_000_000)  # obrigatório se a retirada teve leitura


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)


class ResolveItemIn(BaseModel):
    unit_index: int = Field(ge=0)
    pct_bps: int = Field(ge=0, le=10_000)


class ResolveChargeIn(BaseModel):
    uphold: bool  # True = mantém a cobrança do locador; False = reverte
    returned_date: date | None = None  # diárias extras revertidas: a data em que a máquina voltou
    meter_end: float | None = Field(default=None, ge=0, le=1_000_000)  # horas extras revertidas: a leitura correta da devolução


class ResolveIn(BaseModel):
    items: list[ResolveItemIn] = Field(default_factory=list, max_length=100)
    returned_date: date | None = None
    meter_end: float | None = Field(default=None, ge=0, le=1_000_000)  # obrigatório se a retirada teve horímetro


# ---------- Contatos (leads) ----------
from pydantic import model_validator  # noqa: E402

LeadKind = Literal["ALERTA", "LOCADOR", "CONTATO"]
LeadStatus = Literal["NOVO", "EM_CONTATO", "CONVERTIDO", "DESCARTADO"]


class LeadIn(BaseModel):
    kind: LeadKind
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=30)
    city: str | None = Field(default=None, max_length=120)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    machine: str | None = Field(default=None, max_length=160)
    message: str = Field(default="", max_length=2000)
    source: str = Field(default="", max_length=40)
    consent: bool
    website: str | None = Field(default=None, max_length=200)  # campo-isca: pessoa não vê, robô preenche

    @model_validator(mode="after")
    def _rules(self) -> "LeadIn":
        if not self.consent:
            raise ValueError("Para enviar, é preciso autorizar o contato.")
        if (self.lat is None) != (self.lon is None):
            raise ValueError("Informe latitude e longitude juntas.")
        if self.kind == "ALERTA":
            if not (self.machine or "").strip():
                raise ValueError("Diga qual máquina você procura.")
            if self.lat is None:
                raise ValueError("Diga em que cidade você precisa da máquina.")
        if self.kind == "CONTATO" and not self.message.strip():
            raise ValueError("Escreva sua mensagem.")
        return self


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    name: str
    email: str
    phone: str | None
    city: str | None
    machine: str | None
    message: str
    source: str
    status: str
    created_at: datetime
    notified_at: datetime | None


class LeadStatusIn(BaseModel):
    status: LeadStatus


# ---------- Pagamentos ----------
class ChargeRequestOut(BaseModel):
    id: int
    kind: str  # DIARIAS_EXTRAS | HORAS_EXTRAS | DANO | PRORROGACAO
    amount_cents: int
    status: str  # PENDENTE | PAGA | CANCELADA | EXPIRADA | ESTORNADA
    payment_url: str | None
    extend_to: date | None = None  # prorrogação: a nova data de devolução
    expires_at: datetime | None = None  # prorrogação: prazo para pagar antes de os dias serem liberados


class PayoutOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str  # SAQUE | MULTA
    amount_cents: int
    status: str  # AGUARDANDO_CHAVE | PENDENTE | CONCLUIDO | FALHOU
    pix_key: str | None
    fail_reason: str | None
    booking_id: int | None
    created_at: datetime
    done_at: datetime | None


class AdminPayoutOut(PayoutOut):
    user_email: str
    user_name: str


class AdminChargeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    booking_id: int
    kind: str  # DIARIAS_EXTRAS | DANO
    amount_cents: int
    status: str
    created_at: datetime


class SettlePayoutIn(BaseModel):
    done: bool  # true: saiu (confirmado no painel do meio de pagamento); false: não saiu
    reason: str | None = Field(default=None, max_length=255)


class WithdrawalIn(BaseModel):
    amount_cents: int = Field(ge=0, le=10**12)




class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=1000)


class ReplyIn(BaseModel):
    text: str = Field(min_length=2, max_length=1000)


class ReviewOut(BaseModel):
    id: int
    booking_id: int
    equipment_id: int
    equipment_name: str
    rating: int
    comment: str
    author_name: str  # primeiro nome e inicial do sobrenome
    owner_reply: str | None
    owner_reply_at: datetime | None
    hidden: bool = False  # escondida pela moderação: só as partes ainda a veem, na locação
    created_at: datetime


class AdminReviewOut(ReviewOut):
    """O que a moderação vê: quem foi avaliado, a denúncia e por que foi escondida."""

    owner_id: int
    owner_name: str
    hidden_reason: str | None
    reported_at: datetime | None
    report_reason: str | None
    report_closed_at: datetime | None


class OwnerProfile(BaseModel):
    id: int
    name: str
    member_since: datetime
    cities: list[str]
    rating_avg: float | None
    rating_count: int
    completed_rentals: int
    equipments: list[EquipmentOut]
    reviews: list[ReviewOut]



class MessageIn(BaseModel):
    body: str = Field(min_length=1, max_length=2000)

    @model_validator(mode="after")
    def _not_blank(self):
        if not self.body.strip():
            raise ValueError("Escreva a mensagem.")
        return self


class MessageOut(BaseModel):
    id: int
    mine: bool
    sender_name: str
    body: str
    masked: bool
    read_at: datetime | None
    created_at: datetime


class UnreadBooking(BaseModel):
    booking_id: int
    count: int


class UnreadOut(BaseModel):
    total: int
    bookings: list[UnreadBooking]


BookingOut.model_rebuild()
