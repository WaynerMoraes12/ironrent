"""Documentos e chaves do Brasil: CPF, CNPJ, telefone e chave PIX."""

from __future__ import annotations

import re
import uuid

PIX_KEY_TYPES = ("CPF", "CNPJ", "EMAIL", "PHONE", "EVP")
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def only_digits(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


def _check_digit(digits: str, weights: list[int]) -> int:
    total = sum(int(d) * w for d, w in zip(digits, weights))
    rest = total % 11
    return 0 if rest < 2 else 11 - rest


def valid_cpf(text: str) -> bool:
    if re.search(r"[^\d.\-\s]", text):
        return False
    d = only_digits(text)
    if len(d) != 11 or d == d[0] * 11:
        return False
    first = _check_digit(d[:9], list(range(10, 1, -1)))
    second = _check_digit(d[:10], list(range(11, 1, -1)))
    return d[9:] == f"{first}{second}"


def valid_cnpj(text: str) -> bool:
    if re.search(r"[^\d./\-\s]", text):
        return False
    d = only_digits(text)
    if len(d) != 14 or d == d[0] * 14:
        return False
    w1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    first = _check_digit(d[:12], w1)
    second = _check_digit(d[:13], [6] + w1)
    return d[12:] == f"{first}{second}"


def valid_cpf_cnpj(text: str) -> bool:
    return valid_cpf(text) or valid_cnpj(text)


def normalize_phone(text: str) -> str:
    """Telefone brasileiro com DDD → +55DDNNNNNNNN(N). ValueError se não for um."""
    raw = text.strip()
    d = only_digits(raw)
    if raw.startswith("+"):
        if not d.startswith("55"):
            raise ValueError("Use um telefone do Brasil, com DDD.")
        d = d[2:]
    elif len(d) in (12, 13) and d.startswith("55"):
        d = d[2:]
    if len(d) not in (10, 11) or d[0] == "0" or d[1] == "0":
        raise ValueError("Use um telefone do Brasil, com DDD.")
    if len(d) == 11 and d[2] != "9":
        raise ValueError("Use um telefone do Brasil, com DDD.")
    return f"+55{d}"


def normalize_pix(key: str, kind: str) -> str:
    """Chave PIX no formato que o banco espera. ValueError se não combinar com o tipo."""
    key = key.strip()
    if kind == "CPF":
        if not valid_cpf(key):
            raise ValueError("Chave PIX: CPF inválido.")
        return only_digits(key)
    if kind == "CNPJ":
        if not valid_cnpj(key):
            raise ValueError("Chave PIX: CNPJ inválido.")
        return only_digits(key)
    if kind == "EMAIL":
        if len(key) > 77 or not _EMAIL.match(key):
            raise ValueError("Chave PIX: e-mail inválido.")
        return key.lower()
    if kind == "PHONE":
        return normalize_phone(key)
    if kind == "EVP":
        try:
            return str(uuid.UUID(key))
        except ValueError as exc:
            raise ValueError("Chave PIX aleatória inválida.") from exc
    raise ValueError("Tipo de chave PIX desconhecido.")
