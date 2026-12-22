"""Acha telefone, e-mail, perfil e link de contato em texto livre, para esconder antes do pagamento
(e sempre no texto público das avaliações).

Pega os dribles comuns: número com separadores ("11.98765.4321"), por extenso ("onze nove oito..."),
misturado ("11 nove oito 7 6..."), e-mail com "arroba"/"ponto", @ de rede social e, em messages.py,
o número dividido em duas mensagens. Continua sendo um freio, não uma barreira: quem quer muito
sair do site acha um jeito; o objetivo é tirar todos os atalhos fáceis."""

from __future__ import annotations

import re

from ..br import valid_cnpj, valid_cpf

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
_RUN = re.compile(r"\+?\d(?:(?:[\s().\-/_|]|,(?!\s)){0,5}\d)+")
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
# Pedaços que não são contato dentro de uma corrida maior: "10/03 - 15/03", "10/03/2027 14h",
# "Av. Brasil 1500 01310-100". Tira os pedaços; se o que sobra ainda tem um telefone, esconde.
# CPF e CNPJ só contam com dígito verificador certo (um telefone no formato de CPF quase nunca bate).
_SAFE_PIECE = re.compile(
    r"(?<!\d)(?:"
    r"(?P<doc>\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{3}\.\d{3}\.\d{3}-\d{2})"  # CNPJ, CPF
    rf"|(?:19|20)\d{{2}}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])"
    rf"|{_DAY}(?P<sep>[-./]){_MONTH}(?P=sep){_YEAR}"
    r"|\d{1,3}(?:\.\d{3})+,\d{2}"
    r"|\d{5}-\d{3}|\d{2}\.\d{3}-\d{3}"
    rf"|{_DAY}/{_MONTH}"  # 10/03
    r")(?!\d)"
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
    if _digits(value) < _MIN_DIGITS or _SAFE.fullmatch(value) or _is_money(value, text[: run.start()]):
        return True
    rest, last = [], 0
    for piece in _SAFE_PIECE.finditer(value):
        if piece.group("doc") and not (valid_cpf(piece.group()) or valid_cnpj(piece.group())):
            continue
        rest.append(value[last:piece.start()])
        last = piece.end()
    rest.append(value[last:])
    return all(_digits(part) < _MIN_DIGITS for part in rest)


def _digits(text: str) -> int:
    return sum(c.isdigit() for c in text)


def _is_money(value: str, before: str) -> bool:
    """Valor logo depois de "R$". Valor grande sem centavos precisa ser redondo ("R$ 15.000.000"):
    senão "R$ 11.987.654.321" passaria um telefone."""
    if not (_MONEY.fullmatch(value) and _CURRENCY_BEFORE.search(before)):
        return False
    return "," in value or _digits(value) < _MIN_DIGITS or value.endswith(".000")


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
_SPLIT_MIN_LONGEST = 5  # e uma delas com 5 ou mais: "Horímetro em 1500" + "3200 horas" fica


def _suspect(run: re.Match, text: str) -> bool:
    """Pode ser pedaço de telefone: 4 dígitos ou mais e não é data, CEP nem valor."""
    value = run.group()
    return _digits(value) >= _SPLIT_MIN_PART and not _SAFE.fullmatch(value) and not _is_money(value, text[: run.start()])


def mask_split(previous: str, text: str) -> tuple[str, bool]:
    """Esconde o começo de ``text`` quando ele completa um telefone deixado no fim da mensagem anterior.

    Só junta o número que fecha a mensagem anterior com o que abre esta ("Meu zap é 11 98765" e
    depois "4321"); números no meio do texto, como "Rua Sete de Setembro, 1500" e depois "a partir
    de 2027", ficam."""
    tail = [m for m in _RUN.finditer(previous) if not previous[m.end():].strip(" .!?;:")]
    head = next((m for m in _RUN.finditer(text) if not text[: m.start()].strip()), None)
    if not tail or head is None or not _suspect(tail[-1], previous) or not _suspect(head, text):
        return text, False
    a, b = _digits(tail[-1].group()), _digits(head.group())
    if a + b < _MIN_DIGITS or max(a, b) < _SPLIT_MIN_LONGEST:
        return text, False
    return text[: head.start()] + HIDDEN + text[head.end():], True
