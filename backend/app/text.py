import unicodedata


def normalize(text: str) -> str:
    """Minúsculo e sem acentos, para busca ("Máquina" == "maquina")."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()


def money(cents: int) -> str:
    """12345 → "R$ 123,45" (formato brasileiro)."""
    sign = "-" if cents < 0 else ""
    reais, cents_part = divmod(abs(cents), 100)
    return f"{sign}R$ {reais:,}".replace(",", ".") + f",{cents_part:02d}"
