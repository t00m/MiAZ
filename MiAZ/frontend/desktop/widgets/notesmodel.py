# pylint: disable=E1101

"""
# File: notesmodel.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: A note as the list views show it, read from the notes store
"""

from gi.repository import GObject

from MiAZ.backend.notes import (CATEGORIES, PRIORITIES, STATUSES,  # noqa: F401
                                label_of)


class Note(GObject.GObject):
    """One row of a notes list. Values are the stored ones, not translated."""

    __gtype_name__ = 'MiAZNotesNote'

    path = GObject.Property(type=str)
    document_id = GObject.Property(type=str)
    author = GObject.Property(type=str)
    category = GObject.Property(type=str)
    date = GObject.Property(type=str)
    priority = GObject.Property(type=str)
    status = GObject.Property(type=str)
    summary = GObject.Property(type=str)
    # Lower-case text of the whole note, for the search box.
    haystack = GObject.Property(type=str)

    def __init__(self, **kwargs):
        super().__init__()
        for key, value in kwargs.items():
            if value is None:
                continue
            self.set_property(key.replace('_', '-'), value)


def load_note(store, note_path: str) -> Note:
    """Read one note file into a row."""
    header, body = store.read(note_path)
    document_id = store.document_id_of(note_path)
    shown = [label_of(header.get(key, ''))
             for key in ('Category', 'Priority', 'Status')]
    return Note(
        path=note_path,
        document_id=document_id,
        author=header.get('Author', ''),
        category=header.get('Category', ''),
        date=header.get('Date', ''),
        priority=header.get('Priority', ''),
        status=header.get('Status', ''),
        summary=store.summary_of(body),
        haystack='\n'.join([document_id, *header.values(), *shown, body]).lower(),
    )
