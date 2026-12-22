# File: exportnames.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Names for documents that leave the repository

"""Readable names for someone who does not know MiAZ filenames, and a free
name when two documents want the same one. Used by the export plugins and by
the project package."""

import os
import re
from datetime import datetime

# Anything that could turn one directory into two, or point outside the target.
_UNSAFE = re.compile(r'[\\/\x00-\x1f]')


def sanitize(segment: str) -> str:
    """One path segment, with nothing in it that could escape the target."""
    text = _UNSAFE.sub('_', segment or '').strip()
    # '.' and '..' name a directory that already exists somewhere else.
    if set(text) == {'.'}:
        text = text.replace('.', '_')
    return text


def readable_name(fields: list, extension: str, labels: list = None) -> str:
    """The document renamed for someone who does not know MiAZ filenames.

    Every field is kept, so two documents cannot collapse into one name, but
    the date is written the way it is read and each key becomes its
    description. A field with no value is left out.
    """
    parts = [_readable_date(fields[0])]
    for index in range(1, 7):
        value = sanitize(field_label(fields, labels, index))
        if value:
            parts.append(value)
    name = ' - '.join(part for part in parts if part)
    return f"{name}.{extension}" if extension else name


def unique_target(path: str, taken: set, exists=os.path.exists) -> str:
    """The given path, or the next free '(n)' variant of it.

    Two documents can produce the same readable name (the same day, the same
    parties, a concept that differs only in case), and the folder may already
    hold a file of that name from an earlier export. Overwriting either would
    lose it without saying so.
    """
    def is_taken(candidate):
        return candidate in taken or exists(candidate)

    if not is_taken(path):
        return path
    stem, extension = os.path.splitext(path)
    number = 2
    while is_taken(f"{stem} ({number}){extension}"):
        number += 1
    return f"{stem} ({number}){extension}"


def field_label(fields: list, labels: list, index: int) -> str:
    """The description of a field, or the key when there is no description."""
    value = fields[index] if index < len(fields) else ''
    if labels is not None:
        text = labels[index] if index < len(labels) else ''
        return text or value
    return value


def _readable_date(value: str) -> str:
    try:
        return datetime.strptime(value, '%Y%m%d').strftime('%Y-%m-%d')
    except (ValueError, TypeError):
        # Not a date. The plugin still exports the document, and the name it
        # carries is the honest thing to show.
        return sanitize(value)
