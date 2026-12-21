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
# Corrida de dígitos com separadores que alguém usaria para disfarçar um telefone. Vírgula seguida de
# espaço quebra a corrida, para listas ("1, 2, 3") não somarem dígitos.
_RUN = re.compile(r"\+?\d(?:(?:[\s().\-/_|]|,(?!\s)){0,3}\d)+")
_MIN_DIGITS = 8  # o menor telefone brasileiro sem DDD

# Corridas inteiras que não são contato, mesmo com 8 dígitos ou mais. A corrida toda precisa ter
# a forma: um telefone colado a uma data vira uma corrida só e é escondido.
_DAY, _MONTH, _YEAR = r"(?:0?[1-9]|[12]\d|3[01])", r"(?:0?[1-9]|1[0-2])", r"(?:(?:19|20)\d{2}|\d{2})"
_SAFE = re.compile(
    rf"(?:19|20)\d{{2}}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"  # 2027-03-10
    rf"|{_DAY}([-./]){_MONTH}\1{_YEAR}"  # 10/03/2027, 10-03-2027, 10.03.2027
    r"|\d{5}-\d{3}|\d{2}\.\d{3}-\d{3}"  # CEP
    r"|\d{1,3}(?:\.\d{3})+,\d{2}"  # valor com centavos: 15.000.000,00
)
_MONEY = re.compile(r"\d{1,3}(?:\.\d{3})*(?:,\d{2})?")  # valor sem centavos, só logo depois de "R$"
_CURRENCY_BEFORE = re.compile(r"R\$\s*$")


def _keep(run: re.Match, text: str) -> bool:
    value = run.group()
    if sum(c.isdigit() for c in value) < _MIN_DIGITS or _SAFE.fullmatch(value):
        return True
    return bool(_MONEY.fullmatch(value) and _CURRENCY_BEFORE.search(text[: run.start()]))


def mask_contacts(text: str) -> tuple[str, bool]:
    out = _LINK.sub(HIDDEN, text)
    out = _EMAIL.sub(HIDDEN, out)
    current = out
    out = _RUN.sub(lambda m: m.group() if _keep(m, current) else HIDDEN, out)
    return out, out != text
