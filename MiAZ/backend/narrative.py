# File: narrative.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: A document told in words. Pure Python.

"""What a document is, written the way a person would say it.

The text uses the seven fields and then places the document among the others
on the same matter: what came before it, how long before, and how many
there are. No GTK and no file is read, so a view can ask for it per row.
"""

from datetime import datetime
from gettext import gettext as _
from gettext import ngettext

from MiAZ.backend.conversation import concept_key
from MiAZ.backend.util import UNKNOWN_DATE, date_is_valid


class Matters:
    """The documents grouped by matter (`concept_key`), each group oldest first."""

    def __init__(self, items):
        self._groups = {}
        for item in items:
            self._groups.setdefault(concept_key(item.subtitle), []).append(item)
        self._positions = {}
        for group in self._groups.values():
            # The order the Conversations view uses.
            group.sort(key=lambda i: (i.date, i.sentby_id, i.sentto_id, i.id))
            for position, item in enumerate(group):
                self._positions[item.id] = position

    def of(self, item):
        """(group, position) of a document; ([], 0) when it is not known."""
        if item.id not in self._positions:
            return [], 0
        return self._groups[concept_key(item.subtitle)], self._positions[item.id]


# What the heading above a text already says, beside the date.
CONCEPT = 'concept'
SENDER = 'sender'


def _known(date):
    return date != UNKNOWN_DATE and date_is_valid(date)


def _long_date(date):
    # Translated with the text, so both are in one language. One string, since
    # "May" on its own is also the short name of the month elsewhere.
    months = _('January February March April May June July August September '
               'October November December').split()
    return _('{day} {month} {year}').format(
        day=int(date[6:]), month=months[int(date[4:6]) - 1], year=date[:4])


def _in_sentence(text):
    """A label inside a sentence: 'Letter' reads 'letter', 'SEPA' stays."""
    return ' '.join(word.lower() if word[1:].islower() else word for word in text.split(' '))


def _purpose(item):
    # A bare key is a code, not a word.
    return _in_sentence(item.purpose_dsc) if item.purpose_dsc else item.purpose


def _elapsed(first, second):
    """The time between two dates, in the unit a person would use."""
    days = (datetime.strptime(second, '%Y%m%d') - datetime.strptime(first, '%Y%m%d')).days
    if days <= 60:
        return ngettext('{count} day', '{count} days', days).format(count=days)
    months = round(days / 30.44)
    if months < 24:
        return ngettext('{count} month', '{count} months', months).format(count=months)
    years = round(days / 365.25)
    return ngettext('{count} year', '{count} years', years).format(count=years)


def _what(item, heading=None):
    """Date, sender, recipient, purpose and concept, less what the heading says."""
    same = item.sentby_id == item.sentto_id
    if heading == CONCEPT:
        text = (_('{sender} kept this {purpose}.') if same else
                _('{sender} sent {recipient} this {purpose}.'))
        date = ''
    elif heading == SENDER:
        # Read after the name of the sender: "Acme: Sent John this letter".
        text = (_('Kept this {purpose} about “{concept}”.') if same else
                _('Sent {recipient} this {purpose} about “{concept}”.'))
        date = ''
    elif _known(item.date):
        text = (_('On {date}, {sender} kept this {purpose} about “{concept}”.') if same else
                _('On {date}, {sender} sent {recipient} this {purpose} about “{concept}”.'))
        date = _long_date(item.date)
    else:
        text = (_('{sender} kept this {purpose} about “{concept}”, with no known date.') if same else
                _('{sender} sent {recipient} this {purpose} about “{concept}”, with no known date.'))
        date = ''
    return text.format(date=date, sender=item.sentby_dsc or item.sentby_id,
                       recipient=item.sentto_dsc or item.sentto_id, purpose=_purpose(item),
                       concept=item.subtitle.replace('_', ' '))


def _one_of(count):
    return ngettext('It is one of {count} document on this matter.',
                    'It is one of {count} documents on this matter.', count).format(count=count)


def _among_others(item, matters):
    """Where the document sits among those on the same matter."""
    group, position = matters.of(item)
    count = len(group)
    if count == 0:
        return ''
    if count == 1:
        return _('No other document is about this.')
    if not _known(item.date):
        return _one_of(count)
    if position == 0:
        last = max((i.date for i in group if _known(i.date)), default=item.date)
        if last == item.date:
            return ngettext('It is the first of {count} document on this matter.',
                            'It is the first of {count} documents on this matter.',
                            count).format(count=count)
        return ngettext('It is the first of {count} document on this matter, the last from {date}.',
                        'It is the first of {count} documents on this matter, the last from {date}.',
                        count).format(count=count, date=_long_date(last))
    previous = group[position - 1]
    if not _known(previous.date):
        return _one_of(count)
    if previous.date == item.date:
        text = ngettext('It has the same date as the {purpose} from {sender}, '
                        'and is document {position} of {total} on this matter.',
                        'It has the same date as the {purpose} from {sender}, '
                        'and is document {position} of {total} on this matter.', count)
        elapsed = ''
    else:
        text = ngettext('It came {time} after the {purpose} from {sender}, '
                        'as document {position} of {total} on this matter.',
                        'It came {time} after the {purpose} from {sender}, '
                        'as document {position} of {total} on this matter.', count)
        elapsed = _elapsed(previous.date, item.date)
    return text.format(time=elapsed, purpose=_purpose(previous),
                       sender=previous.sentby_dsc or previous.sentby_id,
                       position=position + 1, total=count)


def describe(item, matters, heading=None):
    """The document in two or three sentences.

    `heading` is CONCEPT or SENDER when the text goes under a heading with the
    date and that: the text leaves both out instead of saying them again.
    """
    filed = _('It is filed under {group}, {country}.').format(
        group=item.group_dsc or item.group, country=item.country_dsc or item.country)
    return ' '.join(part for part in (_what(item, heading), filed, _among_others(item, matters)) if part)
