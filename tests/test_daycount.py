"""The Calendar view's counting and month layout, without a display."""

from datetime import date

from MiAZ.backend.daycount import (count_in_month, count_in_year, day_key,
                                   documents_by_day, is_today, month_weeks,
                                   ids_in_period, newest_month, shift_month,
                                   weekday_order)


def test_documents_are_grouped_by_their_day():
    days, undated = documents_by_day([
        ('a', '20260505'), ('b', '20260505'), ('c', '20240101')])
    assert days == {'20260505': ['a', 'b'], '20240101': ['c']}
    assert undated == 0


def test_the_unknown_date_and_broken_dates_count_as_undated():
    days, undated = documents_by_day([
        ('a', '99991231'), ('b', '2026'), ('c', ''), ('d', None),
        ('e', '20261340'), ('f', '20260101')])
    assert days == {'20260101': ['f']}
    assert undated == 5


def test_newest_month_is_the_latest_day_with_documents():
    days, _undated = documents_by_day([('a', '20240101'), ('b', '20260612')])
    assert newest_month(days) == (2026, 6)
    assert newest_month({}) is None


def test_weeks_start_on_monday():
    # 1 May 2026 is a Friday.
    weeks = month_weeks(2026, 5)
    assert weeks[0] == [0, 0, 0, 0, 1, 2, 3]
    assert all(len(week) == 7 for week in weeks)
    assert max(max(week) for week in weeks) == 31
    assert weekday_order() == [0, 1, 2, 3, 4, 5, 6]


def test_shift_month_crosses_years():
    assert shift_month(2026, 12, 1) == (2027, 1)
    assert shift_month(2026, 1, -1) == (2025, 12)
    assert shift_month(2026, 5, -17) == (2024, 12)


def test_counts_per_month_and_year():
    days, _undated = documents_by_day([
        ('a', '20260505'), ('b', '20260512'), ('c', '20260612'), ('d', '20250505')])
    assert count_in_month(days, 2026, 5) == 2
    assert count_in_month(days, 2026, 7) == 0
    assert count_in_year(days, 2026) == 3
    assert day_key(2026, 5, 5) == '20260505'


def test_is_today():
    today = date(2026, 11, 24)
    assert is_today(2026, 11, 24, today) is True
    assert is_today(2026, 11, 23, today) is False


def test_ids_in_a_month_or_a_year():
    days, _undated = documents_by_day([
        ('a', '20260512'), ('b', '20260505'), ('c', '20260612'), ('d', '20250505')])
    assert ids_in_period(days, 2026, 5) == ['b', 'a']
    assert ids_in_period(days, 2026) == ['b', 'a', 'c']
    assert ids_in_period(days, 2024) == []
