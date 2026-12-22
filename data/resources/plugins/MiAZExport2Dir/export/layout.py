"""
# File: layout.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Where an exported document lands: pattern, directories and name

Pure Python: no GTK, no repository, no application. The plugin gathers the
fields of each document and asks this module where the copy goes, which is
what makes both answerable in a test.
"""

from datetime import datetime
from gettext import gettext as _

# readable_name and unique_target are used through this module.
from MiAZ.backend.exportnames import (field_label, readable_name, sanitize,  # noqa: F401
                                      unique_target)

# The letters accepted in the pattern, and what each one means.
PATTERNS = {
    'Y': _('Year'),
    'm': _('Month'),
    'd': _('Day'),
    'C': _('Country'),
    'G': _('Group'),
    'P': _('Purpose'),
    'B': _('Sent by'),
    'T': _('Sent to'),
}

# How the folders nest, whatever order the boxes were ticked in: the date
# first, then the fields as the filename has them. One fixed order means the
# dialog can be a row of checkboxes instead of a string to type.
ORDER = 'YmdCGBPT'

# Position of each pattern letter in the seven filename fields. The date has
# no entry: Y, m and d are parts of field 0, not fields of their own.
FIELD = {
    'C': 1,
    'G': 2,
    'B': 3,
    'P': 4,
    'T': 6,
}

# A document whose field is empty still has to go somewhere. Without this it
# went one directory higher than the rest, because os.path.join drops an empty
# segment silently.
UNKNOWN = '_unknown'

def canonical(keys) -> str:
    """The ticked letters as a pattern, in ORDER, without what it does not know.

    keys is read once, so an iterator is as good as a string: a generator over
    the ticked checkboxes was being consumed by the first membership test and
    every letter after the first was lost.
    """
    ticked = set(keys)
    return ''.join(key for key in ORDER if key in ticked)


def directory_parts(fields: list, pattern: str, labels: list = None) -> list:
    """The directories a document gets under the target, one per letter.

    fields are the seven filename fields; labels, when given, are their
    descriptions and replace the keys. Raises ValueError when the pattern asks
    for a part of a date the document does not have.
    """
    return [sanitize(_value_for(key, fields, labels)) or UNKNOWN
            for key in pattern]


def _value_for(key: str, fields: list, labels: list = None) -> str:
    if key in ('Y', 'm', 'd'):
        # Numbers, never month names: these directories are read in order.
        moment = datetime.strptime(fields[0], '%Y%m%d')
        return {'Y': f'{moment.year:04d}',
                'm': f'{moment.month:02d}',
                'd': f'{moment.day:02d}'}[key]
    return field_label(fields, labels, FIELD[key])
