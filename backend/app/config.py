"""Configuração do IronRent. Valores de negócio ficam aqui para poderem ser ajustados."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Só para desenvolvimento local. Em produção, IRONRENT_SECRET é obrigatório (ver validate_settings).
DEV_SECRET = "dev-inseguro-troque-em-producao-ironrent-2026"


def database_url(raw: str) -> str:
    """Endereço do banco com o driver psycopg 3 (a Neon injeta DATABASE_URL como postgres://...)."""
    for prefix in ("postgres://", "postgresql://"):
        if raw.startswith(prefix):
            return "postgresql+psycopg://" + raw[len(prefix):]
    return raw


@dataclass(frozen=True)
class SizeTier:
    name: str
    max_value_cents: int | None  # None = sem teto
    fee_bps: int


@dataclass
class Settings:
    env: str = os.environ.get("IRONRENT_ENV", "development")
    database_url: str = database_url(
        os.environ.get("IRONRENT_DATABASE_URL") or os.environ.get("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'ironrent.db'}"
    )
    secret_key: str = os.environ.get("IRONRENT_SECRET", DEV_SECRET)
    token_ttl_hours: int = 24 * 7
    media_dir: Path = Path(os.environ.get("IRONRENT_MEDIA_DIR", BASE_DIR / "media"))  # público (/media)
    # Documentos de posse: fora do diretório público, servidos só por link assinado e temporário.
    private_media_dir: Path = Path(os.environ.get("IRONRENT_PRIVATE_MEDIA_DIR", BASE_DIR / "media_private"))
    private_link_ttl_s: int = 3600
    # Arquivos: "disk" (pastas acima) ou "blob" (Vercel Blob: uma loja pública e uma privada).
    storage: str = os.environ.get("IRONRENT_STORAGE", "disk")
    # A API sob um prefixo (na Vercel, "/api": o site e a API dividem o mesmo domínio).
    api_prefix: str = os.environ.get("IRONRENT_API_PREFIX", "").rstrip("/")
    # Segredo das tarefas periódicas (a Vercel manda "Authorization: Bearer $CRON_SECRET").
    cron_secret: str = os.environ.get("CRON_SECRET", "")
    # Site: faixa de demonstração, WhatsApp e dados da empresa (sem eles, o rodapé mostra só a marca).
    demo: bool = os.environ.get("IRONRENT_DEMO", "") == "1"
    whatsapp: str = os.environ.get("IRONRENT_WHATSAPP", "")
    company_name: str = os.environ.get("IRONRENT_COMPANY_NAME", "")
    company_cnpj: str = os.environ.get("IRONRENT_COMPANY_CNPJ", "")
    contact_email: str = os.environ.get("IRONRENT_CONTACT_EMAIL", "")
    dpo_email: str = os.environ.get("IRONRENT_DPO_EMAIL", "")  # encarregado de dados (LGPD)
    blob_public_token: str = os.environ.get("IRONRENT_BLOB_PUBLIC_TOKEN", "")
    blob_private_token: str = os.environ.get("IRONRENT_BLOB_PRIVATE_TOKEN", "")
    cors_origins: list[str] = field(default_factory=lambda: os.environ.get("IRONRENT_CORS", "*").split(","))
    # Endereço público do site (links nos e-mails).
    public_url: str = os.environ.get("IRONRENT_PUBLIC_URL", "http://localhost:8081")
    # E-mail: sem RESEND_API_KEY, os e-mails só vão para o log.
    resend_api_key: str = os.environ.get("RESEND_API_KEY", "")
    mail_from: str = os.environ.get("IRONRENT_MAIL_FROM", "IronRent <nao-responda@ironrent.com.br>")
    admin_email: str = os.environ.get("IRONRENT_ADMIN_EMAIL", "")  # recebe os contatos novos
    password_reset_minutes: int = 60
    # Pagamento: "simulated" (demonstração) ou "asaas" (gateway real; sandbox ou produção).
    payments: str = os.environ.get("IRONRENT_PAYMENTS", "simulated")
    asaas_api_key: str = os.environ.get("ASAAS_API_KEY", "")
    asaas_env: str = os.environ.get("ASAAS_ENV", "sandbox")
    asaas_webhook_token: str = os.environ.get("ASAAS_WEBHOOK_TOKEN", "")  # 32+ caracteres
    min_withdrawal_cents: int = 100  # R$ 1,00

    # Margem da plataforma por porte (valor declarado do equipamento): quanto mais cara a máquina, menor.
    # Cada locação guarda a taxa do dia da reserva; mudar aqui só vale para as novas.
    tiers: tuple[SizeTier, ...] = (
        SizeTier("PEQUENO", 15_000_000, 2100),   # até R$ 150.000
        SizeTier("MEDIO", 60_000_000, 1850),     # até R$ 600.000
        SizeTier("GRANDE", None, 1600),          # acima de R$ 600.000
    )

    pre_reservation_minutes: int = 30
    max_active_holds_per_customer: int = 3
    default_radius_km: float = 300.0
    no_show_grace_hours: int = 24
    # Depois do fim da locação, o locador tem este prazo para registrar o não comparecimento; passado o
    # prazo, a locação paga conta como acontecida (e devolve a retenção de quem cancelou aquelas datas).
    no_show_deadline_days: int = 7
    charge_contest_hours: int = 72  # prazo do cliente para contestar não comparecimento ou diárias extras
    owner_cancel_penalty_bps: int = 1000  # locador que cancela locação paga: 10% do valor, para o cliente
    refund_unused_days: bool = True  # devolução antecipada devolve as diárias não usadas
    # Cancelamento pelo cliente: com cancel_free_days dias ou mais até a retirada, devolve tudo; com
    # cancel_late_days ou mais, retém cancel_mid_bps; mais perto, retém tudo. Nunca mais que cancel_cap_days diárias.
    cancel_free_days: int = 7
    cancel_late_days: int = 2
    cancel_mid_bps: int = 5000
    cancel_cap_days: int = 7
    max_calendar_days: int = 180

    # Limites de requisição: nome → (tentativas, janela em segundos).
    rate_limits: dict = field(
        default_factory=lambda: {
            "login": (10, 60),  # por IP + e-mail
            "login_ip": (60, 60),  # por IP, todas as contas
            "register": (10, 3600),  # por IP
            "upload": (30, 60),  # por usuário: vídeos, documentos e fotos
            "booking": (20, 60),  # por usuário
            "review": (20, 3600),  # por usuário: avaliações e respostas
            "message": (40, 600),  # por usuário: mensagens das locações
            "forgot": (5, 3600),  # por IP: pedidos de nova senha
            "lead": (10, 3600),  # por IP: formulários de contato do site
            "pix_password": (5, 900),  # por usuário: senha pedida para trocar a chave PIX
        }
    )

    # Provas de posse por anúncio (cada vídeo pode ter até 200 MB).
    max_videos: int = 3
    max_documents: int = 10

    # Fotos do anúncio: limites e critérios de qualidade/recorte.
    max_photos: int = 8
    photo_min_side: int = 480  # px no lado menor
    photo_min_luma: float = 35.0  # luma média (0–255) abaixo disto = escura demais
    photo_max_luma: float = 235.0  # acima disto = estourada
    photo_min_sharpness: float = 12.0  # variância do Laplaciano a 800 px
    photo_min_coverage_bps: int = 300  # máquina ocupa ao menos 3% da foto...
    photo_max_coverage_bps: int = 9200  # ...e no máximo 92% (senão o recorte não achou o fundo)
    photo_max_uncertain_bps: int = 3500  # borda incerta acima de 35% = recorte duvidoso

    # Limites de upload (bytes) e extensões aceitas por tipo de mídia.
    upload_rules: dict = field(
        default_factory=lambda: {
            "VIDEO": (200 * 1024 * 1024, {".mp4", ".mov", ".webm", ".m4v"}),
            "DOCUMENTO": (20 * 1024 * 1024, {".pdf", ".jpg", ".jpeg", ".png"}),
            "FOTO": (10 * 1024 * 1024, {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}),
        }
    )

    def __post_init__(self) -> None:
        self.whatsapp = "".join(c for c in self.whatsapp if c.isdigit())

    @property
    def small_max(self) -> int:
        return self.tiers[0].max_value_cents  # type: ignore[return-value]

    @property
    def medium_max(self) -> int:
        return self.tiers[1].max_value_cents  # type: ignore[return-value]

    def fee_bps_for(self, size: str) -> int:
        return next(t.fee_bps for t in self.tiers if t.name == size)


def validate_settings(cfg: Settings) -> None:
    """Falha na inicialização se a configuração de produção for insegura."""
    if cfg.env == "production" and (cfg.secret_key == DEV_SECRET or len(cfg.secret_key) < 32):
        raise RuntimeError("Defina IRONRENT_SECRET com pelo menos 32 caracteres aleatórios em produção.")
    if cfg.env == "production" and "*" in cfg.cors_origins:
        raise RuntimeError("Em produção, defina IRONRENT_CORS com as origens do app (ex.: https://ironrent.app), sem '*'.")
    if cfg.env == "production" and len(cfg.cron_secret) < 16:
        raise RuntimeError("Defina CRON_SECRET com pelo menos 16 caracteres aleatórios em produção.")
    if cfg.storage not in ("disk", "blob"):
        raise RuntimeError("IRONRENT_STORAGE deve ser disk ou blob.")
    if cfg.storage == "blob" and not (cfg.blob_public_token.startswith("vercel_blob_rw_")
                                      and cfg.blob_private_token.startswith("vercel_blob_rw_")):
        raise RuntimeError("Com IRONRENT_STORAGE=blob, defina IRONRENT_BLOB_PUBLIC_TOKEN e IRONRENT_BLOB_PRIVATE_TOKEN "
                           "(tokens de leitura e escrita da loja pública e da privada).")
    if cfg.payments not in ("simulated", "asaas"):
        raise RuntimeError("IRONRENT_PAYMENTS deve ser simulated ou asaas.")
    if cfg.payments == "asaas":
        if not cfg.asaas_api_key:
            raise RuntimeError("Com IRONRENT_PAYMENTS=asaas, defina ASAAS_API_KEY.")
        if cfg.asaas_env not in ("sandbox", "production"):
            raise RuntimeError("ASAAS_ENV deve ser sandbox ou production.")
        if len(cfg.asaas_webhook_token) < 32:
            raise RuntimeError("Defina ASAAS_WEBHOOK_TOKEN com pelo menos 32 caracteres (o mesmo do painel do Asaas).")


settings = Settings()
validate_settings(settings)
