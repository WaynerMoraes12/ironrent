import unicodedata


def normalize(text: str) -> str:
    """Minúsculo e sem acentos, para busca ("Máquina" == "maquina")."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower().strip()
