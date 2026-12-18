"""Datas de locação são dias civis no horário de Brasília (UTC−3, sem horário de verão desde 2019)."""

from datetime import date, datetime, timedelta, timezone

BRT = timezone(timedelta(hours=-3), "BRT")


def today_br(now: datetime) -> date:
    return now.astimezone(BRT).date()


def start_of_day_utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=BRT).astimezone(timezone.utc)
