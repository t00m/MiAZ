
"""
# File: query.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The workspace filter, as a value instead of widget state
"""

import functools
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from gettext import gettext as _
from typing import Optional

# Dropdown sentinels. They travel from the dropdown item ids straight into the
# query, so there is no second vocabulary to keep in sync.
ANY = 'Any'
NONE = 'None'

# Date filter modes. 'all' accepts every document, 'none' only the ones whose
# date cannot be parsed, 'range' the ones inside [date_since, date_until].
DATE_ALL = 'all'
DATE_NONE = 'none'
DATE_RANGE = 'range'

# Which sidebar date entry produced the range, as a stable token. The entries
# are relative to today ("this month") and their titles are translated, so
# neither the resolved dates nor the visible label can identify one later. A
# saved search stores the token, and the range is resolved again when it is
# applied: "this month" then means the month it is opened in.
DATE_PRESET_THIS_MONTH = 'this-month'
DATE_PRESET_PAST_MONTH = 'past-month'
DATE_PRESET_LAST_3_MONTHS = 'last-3-months'
DATE_PRESET_LAST_6_MONTHS = 'last-6-months'
DATE_PRESET_LAST_12_MONTHS = 'last-12-months'
DATE_PRESET_2_YEARS = '2-years'
DATE_PRESET_3_YEARS = '3-years'
DATE_PRESET_5_YEARS = '5-years'
DATE_PRESET_10_YEARS = '10-years'
DATE_PRESET_FUTURE = 'future'
DATE_PRESET_ALL = 'all-documents'

DATE_PRESETS = (
    DATE_PRESET_THIS_MONTH,
    DATE_PRESET_PAST_MONTH,
    DATE_PRESET_LAST_3_MONTHS,
    DATE_PRESET_LAST_6_MONTHS,
    DATE_PRESET_LAST_12_MONTHS,
    DATE_PRESET_2_YEARS,
    DATE_PRESET_3_YEARS,
    DATE_PRESET_5_YEARS,
    DATE_PRESET_10_YEARS,
    DATE_PRESET_FUTURE,
    DATE_PRESET_ALL,
)


# A calendar year: 'year:2025'. Not in DATE_PRESETS, since which years exist
# depends on the repository.
DATE_PRESET_YEAR_PREFIX = 'year:'


# What a repository can open on: every period but the future. No calendar years
# either, since a year chosen once is the wrong one by next January.
OPENING_PRESETS = tuple(t for t in DATE_PRESETS if t != DATE_PRESET_FUTURE)
DEFAULT_OPENING_PRESET = DATE_PRESET_LAST_12_MONTHS


def preset_titles() -> dict:
    """What each preset is called, in the language in use now."""
    return {
        DATE_PRESET_THIS_MONTH: _('This month'),
        DATE_PRESET_PAST_MONTH: _('Since past month'),
        DATE_PRESET_LAST_3_MONTHS: _('Since last 3 months'),
        DATE_PRESET_LAST_6_MONTHS: _('Since last 6 months'),
        DATE_PRESET_LAST_12_MONTHS: _('Since last year'),
        DATE_PRESET_2_YEARS: _('Since two years ago'),
        DATE_PRESET_3_YEARS: _('Since three years ago'),
        DATE_PRESET_5_YEARS: _('Since five years ago'),
        DATE_PRESET_10_YEARS: _('Since ten years ago'),
        DATE_PRESET_FUTURE: _('Future'),
        DATE_PRESET_ALL: _('All documents'),
    }


def year_preset(year: int) -> str:
    return f'{DATE_PRESET_YEAR_PREFIX}{year:04d}'


def preset_year(token: str):
    """The year a year preset names, or None for any other token."""
    if not token or not token.startswith(DATE_PRESET_YEAR_PREFIX):
        return None
    value = token[len(DATE_PRESET_YEAR_PREFIX):]
    return int(value) if value.isdigit() and len(value) == 4 else None


def years_present(dates, today=None):
    """The calendar years of these YYYYMMDD dates, newest first. The unknown
    date and anything past this year are not years anyone files by."""
    today = today or datetime.now().date()
    years = set()
    for value in dates:
        parsed = parse_date(value) if value else None
        if parsed is not None and parsed.year <= today.year:
            years.add(parsed.year)
    return sorted(years, reverse=True)


@functools.lru_cache(maxsize=4096)
def parse_date(value: str):
    """Parse a filename date field. None when it is not a date."""
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        return None


# How many months or years back each preset reaches. Kept as data so a new
# preset is one entry here and one token above, not a new branch.
_PRESET_MONTHS = {
    DATE_PRESET_PAST_MONTH: 1,
    DATE_PRESET_LAST_3_MONTHS: 3,
    DATE_PRESET_LAST_6_MONTHS: 6,
    DATE_PRESET_LAST_12_MONTHS: 12,
}
_PRESET_YEARS = {
    DATE_PRESET_2_YEARS: 2,
    DATE_PRESET_3_YEARS: 3,
    DATE_PRESET_5_YEARS: 5,
    DATE_PRESET_10_YEARS: 10,
}


def _as_date(value):
    """Bounds are compared against parse_date(), which returns date objects.

    The util helpers return datetime, and datetime cannot be compared with
    date, so everything leaving here is normalised.
    """
    return value.date() if isinstance(value, datetime) else value


def resolve_preset(token: str, now: datetime, util):
    """The date range a preset token means, resolved against `now`.

    This used to live in MiAZWorkspace, inside the loop that builds the sidebar
    entries, so anything else wanting the same answer had to copy the table.
    The labels stay in the widget, where they belong; the arithmetic lives here,
    next to the tokens it explains.

    Returns (since, until), or (None, None) for 'all documents' and for a token
    with no meaning. `util` is the MiAZUtil service, which owns the date
    helpers.
    """
    if token == DATE_PRESET_THIS_MONTH:
        since = util.since_date_this_month(now)
    elif token in _PRESET_MONTHS:
        since = util.since_date_last_n_months(now, _PRESET_MONTHS[token])
    elif token in _PRESET_YEARS:
        since = util.since_date_past_n_years_ago(now, _PRESET_YEARS[token])
    elif token == DATE_PRESET_FUTURE:
        return _as_date(now + timedelta(days=1)), _as_date(datetime(9999, 12, 31))
    elif preset_year(token) is not None:
        year = preset_year(token)
        return _as_date(datetime(year, 1, 1)), _as_date(datetime(year, 12, 31))
    else:
        return None, None
    return _as_date(since), _as_date(now)


@dataclass
class DocumentQuery:
    """What the workspace is currently showing.

    matches() is pure: it reads the item and this object, never a widget and
    never the app. That is what makes the filter testable, storable as a saved
    search, and settable by a plugin without walking dropdown models.
    """

    search: str = ''
    concept: str = ''
    country: str = ANY
    group: str = ANY
    sentby: str = ANY
    purpose: str = ANY
    sentto: str = ANY
    date_mode: str = DATE_ALL
    date_since: Optional[object] = None
    date_until: Optional[object] = None
    # Which sidebar entry the range came from, when it came from one. Carried so
    # the query can be written back to the sidebar and so a saved search can
    # re-resolve it. Filtering never reads it: date_mode and the bounds decide.
    date_preset: str = ''
    only_pending: bool = False
    # An explicit set of document ids to show, and nothing else. Used to put a
    # list somebody already worked out in front of the user: the documents a
    # health check named, a plugin's own selection. None means no restriction;
    # an empty set means show nothing, which is a real answer and not the same.
    only_ids: Optional[frozenset] = None
    # Lifted checks. A plugin filtering on its own membership (a project, say)
    # needs documents whose fields or dates the repository config does not
    # recognise, so it can switch off the two checks that would hide them.
    ignore_date: bool = False
    ignore_active: bool = False
    # Whether a field value is a whole code or part of one. The window passes
    # the id of the dropdown entry somebody picked and means exactly it, so a
    # code that is part of a longer one must not drag that one in. The command
    # line takes what somebody typed, where 'vatt' means Vattenfall and the
    # code, VATTENFALL, is not what anyone remembers. Part of the description
    # counts too: that is the text shown in the sidebar and in the results.
    partial_fields: bool = False

    def matches(self, item) -> bool:
        """True when the document belongs in the current view."""
        active = True if self.ignore_active else item.active
        in_range = True if self.ignore_date else self._matches_date(item)

        if self.only_ids is not None and item.id not in self.only_ids:
            return False

        conditions = (
            self._matches_search(item),
            self._matches_concept(item),
            self._matches_field(self.country, item.country, item.country_dsc),
            self._matches_field(self.group, item.group, item.group_dsc),
            self._matches_field(self.sentby, item.sentby_id, item.sentby_dsc),
            self._matches_field(self.purpose, item.purpose, item.purpose_dsc),
            self._matches_field(self.sentto, item.sentto_id, item.sentto_dsc),
        )
        if not all(conditions):
            return False

        if self.only_pending:
            # Review lists what needs attention, whatever its date.
            return not active
        return active and in_range

    def _matches_field(self, selected, value, description) -> bool:
        """One field of the query against one field of the document."""
        return _matches_value(selected, value, description, self.partial_fields)

    def _matches_search(self, item) -> bool:
        if not self.search:
            return True
        return self.search.upper() in item.search_text_upper

    def _matches_concept(self, item) -> bool:
        if not self.concept:
            return True
        return self.concept.upper() in item.subtitle.upper()

    def _matches_date(self, item) -> bool:
        if self.date_mode == DATE_ALL:
            return True
        item_date = parse_date(item.date)
        if self.date_mode == DATE_NONE:
            return item_date is None
        if item_date is None:
            return False
        # Either bound may be unset. The console can ask for everything since
        # a date, or up to one, with nothing on the other side.
        if self.date_since is not None and item_date < self.date_since:
            return False
        if self.date_until is not None and item_date > self.date_until:
            return False
        return True

    def to_dict(self) -> dict:
        """Plain types only, so a saved search is JSON."""
        data = asdict(self)
        for key in ('date_since', 'date_until'):
            value = data[key]
            data[key] = value.strftime('%Y%m%d') if value is not None else None
        return data

    @classmethod
    def from_dict(cls, data: dict):
        """Rebuild a query, ignoring keys this version does not know."""
        known = {f.name for f in fields(cls)}
        values = {k: v for k, v in data.items() if k in known}
        for key in ('date_since', 'date_until'):
            if values.get(key):
                values[key] = parse_date(values[key])
        return cls(**values)


def _matches_value(selected: str, value: str, description: str = '',
                   partial: bool = False) -> bool:
    """One dropdown, or one typed word, against one field value.

    The sentinels come first and mean the same either way: Any takes every
    document, None only the ones whose field is empty.
    """
    if selected == ANY:
        return True
    if selected == NONE:
        return len(value) == 0
    if partial:
        wanted = selected.upper()
        return wanted in value.upper() or wanted in (description or '').upper()
    return selected.upper() == value.upper()
