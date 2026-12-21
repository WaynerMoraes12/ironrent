"""Acha telefone, e-mail e link de WhatsApp em texto livre, para esconder antes do pagamento
(e sempre no texto público das avaliações). É um freio, não uma barreira: quem soletra o número
por extenso ou divide em várias mensagens passa; o objetivo é tirar o atalho óbvio."""

from __future__ import annotations

import re

HIDDEN = "[contato liberado depois do pagamento]"

_LINK = re.compile(r"(?:https?://)?(?:wa\.me|api\.whatsapp\.com|chat\.whatsapp\.com)/\S*", re.IGNORECASE)
_EMAIL = re.compile(
    r"[\w.+-]+\s*(?:@|\(\s*at\s*\)|\[\s*at\s*\]|\barroba\b)\s*[\w-]+"
    r"(?:\s*(?:\.|\bponto\b|\(\s*dot\s*\))\s*[\w-]+)+",
    re.IGNORECASE,
)
# Números que não são contato e não podem virar "telefone" ao se juntarem a outros dígitos:
# datas (2027-03-10, 10/03/2027, 10.03.2027), CEP (13010-050, 13.010-050) e valores (15.000.000,00).
_NOT_CONTACT = re.compile(
    r"(?<![\d.\-/])(?:\d{4}-\d{2}-\d{2}|\d{1,2}[-./]\d{1,2}[-./]\d{2,4}|\d{5}-\d{3}|\d{2}\.\d{3}-\d{3}"
    r"|\d{1,3}(?:\.\d{3})+(?:,\d{2})?)(?!\d)"
)
# Corrida de dígitos com separadores que alguém usaria para disfarçar um telefone. Vírgula seguida de
# espaço quebra a corrida, para listas ("1, 2, 3") não somarem dígitos.
_RUN = re.compile(r"\+?\d(?:(?:[\s().\-/_|]|,(?!\s)){0,3}\d)+")
_MIN_DIGITS = 8  # o menor telefone brasileiro sem DDD


def mask_contacts(text: str) -> tuple[str, bool]:
    out = _LINK.sub(HIDDEN, text)
    out = _EMAIL.sub(HIDDEN, out)
    kept: list[str] = []

    def protect(m: re.Match) -> str:
        kept.append(m.group())
        return f"\x00{len(kept) - 1}\x00"

    out = _NOT_CONTACT.sub(protect, out)
    out = _RUN.sub(lambda m: HIDDEN if sum(c.isdigit() for c in m.group()) >= _MIN_DIGITS else m.group(), out)
    out = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], out)
    return out, out != text
