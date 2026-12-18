from __future__ import annotations

import secrets

from .. import engine
from ..config import settings

# Sem caracteres ambíguos (0/O, 1/I/L) para ser fácil de escrever num papel e ler no vídeo.
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def new_verification_code(length: int = 6) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def classify(declared_value_cents: int) -> tuple[str, int]:
    """(porte, taxa em bps) para o valor declarado, usando o motor de cálculo."""
    size = engine.size_class(declared_value_cents, settings.small_max, settings.medium_max)
    return size, settings.fee_bps_for(size)
