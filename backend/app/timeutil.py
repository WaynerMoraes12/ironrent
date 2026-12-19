"""Datas de locação são dias civis no horário de Brasília (fuso America/Sao_Paulo, com regras da base tz)."""

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

BRT = ZoneInfo("America/Sao_Paulo")  # no Windows, a base vem do pacote tzdata


def today_br(now: datetime) -> date:
    return now.astimezone(BRT).date()


def start_of_day_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=BRT).astimezone(timezone.utc)
