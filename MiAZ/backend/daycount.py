# File: daycount.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Documents per day, and the shape of a month, for the Calendar view

"""What the Calendar view draws, without drawing it.

No toolkit here: the view asks these functions which documents fall on which
day and how a month is laid out in weeks, and only paints the answer.
"""

import calendar
from datetime import date

from MiAZ.backend.util import date_is_valid, UNKNOWN_DATE

# Weeks start on Monday, as ISO 8601 has it.
FIRST_WEEKDAY = calendar.MONDAY


def documents_by_day(pairs):
    """Group documents by the day they carry.

    pairs yields (document id, YYYYMMDD date). Returns ({date: [ids]}, the
    number of documents without a usable date). The unknown date, 99991231,
    counts as without one: it is a real date only so that sorting and
    validation need no special case, and no calendar has a place for it.
    """
    days = {}
    undated = 0
    for doc_id, sdate in pairs:
        if sdate == UNKNOWN_DATE or not date_is_valid(sdate or ''):
            undated += 1
            continue
        days.setdefault(sdate, []).append(doc_id)
    return days, undated


def newest_month(days):
    """(year, month) of the latest day with documents, or None."""
    if not days:
        return None
    newest = max(days)
    return int(newest[:4]), int(newest[4:6])


def month_weeks(year, month):
    """The weeks of a month as lists of seven day numbers, 0 outside it."""
    return calendar.Calendar(FIRST_WEEKDAY).monthdayscalendar(year, month)


def weekday_order():
    """Weekday numbers (0 is Monday) in the order the columns show them."""
    return [(FIRST_WEEKDAY + offset) % 7 for offset in range(7)]


def day_key(year, month, day):
    """The YYYYMMDD a filename carries for this day."""
    return f'{year:04d}{month:02d}{day:02d}'


def shift_month(year, month, delta):
    """The month delta months away from (year, month)."""
    index = year * 12 + (month - 1) + delta
    return index // 12, index % 12 + 1


def count_in_month(days, year, month):
    """How many documents fall in one month."""
    prefix = f'{year:04d}{month:02d}'
    return sum(len(ids) for key, ids in days.items() if key.startswith(prefix))


def ids_in_period(days, year, month=None):
    """The documents of one month, or of a whole year without month, by date."""
    prefix = f'{year:04d}' if month is None else f'{year:04d}{month:02d}'
    return [doc_id for key in sorted(days) if key.startswith(prefix)
            for doc_id in days[key]]


def count_in_year(days, year):
    """How many documents fall in one year."""
    prefix = f'{year:04d}'
    return sum(len(ids) for key, ids in days.items() if key.startswith(prefix))


def is_today(year, month, day, today=None):
    today = today or date.today()
    return (year, month, day) == (today.year, today.month, today.day)
