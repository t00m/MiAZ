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
    # Empty for a note on a project, which has the project's key instead.
    document_id = GObject.Property(type=str)
    project = GObject.Property(type=str)
    # The document or the title of the project, whichever it is filed against.
    about = GObject.Property(type=str)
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


def note_row(note) -> Note:
    """A row for a note read by the backend."""
    header = note.header
    shown = [label_of(header.get(key, ''))
             for key in ('Category', 'Priority', 'Status')]
    return Note(
        path=note.path,
        document_id=note.document_id,
        project=note.project,
        about=note.about,
        author=header.get('Author', ''),
        category=header.get('Category', ''),
        date=header.get('Date', ''),
        priority=header.get('Priority', ''),
        status=header.get('Status', ''),
        summary=note.summary,
        haystack='\n'.join([note.about, *header.values(), *shown,
                            note.body]).lower(),
    )


def load_note(store, note_path: str) -> Note:
    """Read one note file into a row."""
    return note_row(store.load(note_path))
