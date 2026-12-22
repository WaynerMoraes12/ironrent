"""Acha telefone, e-mail, perfil e link de contato em texto livre, para esconder antes do pagamento
(e sempre no texto público das avaliações).

Pega os dribles comuns: número com separadores ("11.98765.4321"), por extenso ("onze nove oito..."),
misturado ("11 nove oito 7 6..."), e-mail com "arroba"/"ponto", @ de rede social e, em messages.py,
o número dividido em duas mensagens. Continua sendo um freio, não uma barreira: quem quer muito
sair do site acha um jeito; o objetivo é tirar todos os atalhos fáceis."""

from __future__ import annotations

import re

HIDDEN = "[contato liberado depois do pagamento]"

_LINK = re.compile(
    r"(?:https?://)?(?:www\.)?(?:wa\.me|api\.whatsapp\.com|chat\.whatsapp\.com|instagram\.com|t\.me|telegram\.me"
    r"|facebook\.com|fb\.me|m\.me|linktr\.ee)/\S*",
    re.IGNORECASE,
)
_HANDLE = re.compile(r"(?<![\w.@])@[A-Za-z0-9_][A-Za-z0-9_.]{2,}")  # @perfil (o e-mail já saiu antes)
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
# Número por extenso, ditado de um em um ou de dois em dois ("noventa e oito"). Só esconde a sequência
# com 8 dígitos ou mais e pelo menos uma palavra: "duas e meia" ou "três unidades" ficam.
_UNIT = r"zero|uma?|dois|duas|tr[eê]s|quatro|cinco|seis|meia|sete|oito|nove"
_TEEN = r"dez|onze|doze|treze|quatorze|catorze|quinze|dezesseis|dezessete|dezoito|dezenove"
_TENS = r"vinte|trinta|quarenta|cinquenta|cinqüenta|sessenta|setenta|oitenta|noventa"
_WORD = rf"(?:(?:{_TENS})(?:\s+e\s+(?:{_UNIT}))?|{_TEEN}|{_UNIT})"
_SPOKEN_TOKEN = rf"(?:\b{_WORD}\b|\d+)"
_SPOKEN = re.compile(rf"{_SPOKEN_TOKEN}(?:[\s,.;:/()\-]+{_SPOKEN_TOKEN})+", re.IGNORECASE)
_SPOKEN_WORD = re.compile(rf"\b{_WORD}\b", re.IGNORECASE)


def _spoken_digits(span: str) -> tuple[int, bool]:
    """(quantos dígitos a sequência dita, se tem alguma palavra)."""
    digits, has_word = 0, False
    for tok in re.finditer(rf"{_SPOKEN_TOKEN}", span, re.IGNORECASE):
        t = tok.group()
        if t.isdigit():
            digits += len(t)
        else:
            has_word = True
            digits += 1 if re.fullmatch(_UNIT, t, re.IGNORECASE) else 2
    return digits, has_word


def _mask_spoken(m: re.Match) -> str:
    digits, has_word = _spoken_digits(m.group())
    return HIDDEN if has_word and digits >= _MIN_DIGITS else m.group()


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
    out = _HANDLE.sub(HIDDEN, out)
    out = _SPOKEN.sub(_mask_spoken, out)
    current = out
    out = _RUN.sub(lambda m: m.group() if _keep(m, current) else HIDDEN, out)
    return out, out != text


# --- número dividido em duas mensagens ---
_SPLIT_MIN_PART = 4  # cada metade com 4 dígitos ou mais ("98765" + "4321")


def _suspect_runs(text: str) -> list[re.Match]:
    """Corridas de dígitos que podem ser pedaço de telefone (não são data, CEP nem valor)."""
    return [
        m for m in _RUN.finditer(text)
        if sum(c.isdigit() for c in m.group()) >= _SPLIT_MIN_PART and not _SAFE.fullmatch(m.group())
        and not (_MONEY.fullmatch(m.group()) and _CURRENCY_BEFORE.search(text[: m.start()]))
    ]


def mask_split(previous: str, text: str) -> tuple[str, bool]:
    """Esconde em ``text`` o pedaço que, junto do fim da mensagem anterior, forma um telefone."""
    tail = _suspect_runs(previous)
    if not tail:
        return text, False
    before = sum(c.isdigit() for c in tail[-1].group())
    changed = False

    def sub(m: re.Match) -> str:
        nonlocal changed
        if m.span() in spans and before + sum(c.isdigit() for c in m.group()) >= _MIN_DIGITS:
            changed = True
            return HIDDEN
        return m.group()

    spans = {r.span() for r in _suspect_runs(text)}
    out = _RUN.sub(sub, text)
    return out, changed
