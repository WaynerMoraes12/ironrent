from datetime import date, datetime, timezone

from app.timeutil import start_of_day_utc, today_br


def test_today_follows_brasilia_rules_including_daylight_saving():
    # Jan/2018 tinha horário de verão (UTC−2): 02:30 UTC já é dia 15 em Brasília.
    assert today_br(datetime(2018, 1, 15, 2, 30, tzinfo=timezone.utc)) == date(2018, 1, 15)
    assert today_br(datetime(2027, 3, 1, 2, 30, tzinfo=timezone.utc)) == date(2027, 2, 28)  # UTC−3


def test_start_of_day_in_utc():
    assert start_of_day_utc(date(2027, 3, 10)) == datetime(2027, 3, 10, 3, 0, tzinfo=timezone.utc)
