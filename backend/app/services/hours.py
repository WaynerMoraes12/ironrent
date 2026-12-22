"""Horímetro: franquia de horas por diária e cobrança da hora excedente.

Máquina pesada se gasta por hora de motor, não por dia no canteiro: uma retroescavadeira que trabalha
24 h por dia em três turnos desgasta três vezes mais que a do aluguel combinado. Por isso a diária inclui
`hours_per_day` horas (8, o comum no setor) e a hora a mais é cobrada. As leituras ficam em décimos de
hora (o horímetro mostra 1234,5), em inteiros, como o dinheiro em centavos.
"""

from __future__ import annotations

from datetime import date

from fastapi import HTTPException, status

from ..models import Booking, Equipment


def hour_price(daily_rate_cents: int, hours_per_day: int, explicit_cents: int | None) -> int:
    """Preço da hora excedente: o informado pelo locador ou a diária dividida pelas horas, para cima."""
    if explicit_cents:
        return explicit_cents
    return -(-daily_rate_cents // hours_per_day)


def equipment_hour_price(eq: Equipment) -> int:
    return hour_price(eq.daily_rate_cents, eq.hours_per_day, eq.extra_hour_cents)


def to_tenths(hours: float) -> int:
    return round(hours * 10)


def days_kept(b: Booking, returned: date) -> int:
    return (returned - b.start_date).days + 1


def check_pickup(b: Booking, meter_start: float | None) -> int | None:
    if meter_start is None:
        return None
    if b.units != 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "O horímetro é anotado por máquina: registre a leitura em locações de uma unidade.",
        )
    return to_tenths(meter_start)


def check_return(b: Booking, meter_end: float | None, returned: date) -> int | None:
    """Valida a leitura da devolução contra a da retirada e o tempo que a máquina ficou com o cliente."""
    if b.meter_start_tenths is None:
        return None
    if meter_end is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A retirada teve leitura do horímetro: informe o horímetro na devolução.",
        )
    end = to_tenths(meter_end)
    if end < b.meter_start_tenths:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "O horímetro da devolução não pode ser menor que o da retirada.",
        )
    days = days_kept(b, returned)
    if end - b.meter_start_tenths > days * 24 * 10:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"São mais horas do que {days} dia(s) têm. Confira a leitura do horímetro.",
        )
    return end


def excess(b: Booking, end_tenths: int, returned: date) -> tuple[int, int]:
    """(décimos de hora além da franquia, valor em centavos, arredondado para cima)."""
    used = end_tenths - (b.meter_start_tenths or 0)
    allowance = days_kept(b, returned) * b.hours_per_day * 10
    extra = max(0, used - allowance)
    return extra, -(-extra * b.extra_hour_cents // 10)
