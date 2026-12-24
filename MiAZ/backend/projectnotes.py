# File: projectnotes.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Notes on a project, and the notes of the documents in it

"""Two kinds of notes matter to a project. Those written about the project
itself are kept here, one folder per project beside the notes of the
documents. Those written about its documents stay where they are: they are
looked up, never copied, so a note has one text wherever it is read.

A note is the same Markdown file in both cases, written by the same store.

A folder each, and not a prefix in the file name as documents have: notes are
found by `<name>_*`, and TAX_* would take the notes of TAX_2025 too. It also
keeps them out of NotesStore.list_all(), which an older MiAZ reads as notes
whose document is lost.
"""

import json
import os
from typing import Dict, List, Optional
from urllib.parse import quote, unquote

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.notes import Note, NotesStore, newest_first, notes_dir

PROJECTS_DIRNAME = 'projects'
# Every note of a project has this name; the folder says which project.
NOTE_NAME = 'note'
# Written when a project is deleted and its notes stay: what it was called.
TITLE_FILE = 'project.json'

# What MiAZOCR files its text under. It is the text of the document, not
# something somebody wrote about it, so a project leaves it out until asked.
OCR_CATEGORY = 'OCR'


def _folder_name(key: str) -> str:
    """A key as a folder. Old keys came from a free text box."""
    name = quote(key, safe=' ')
    return '%2E' + name[1:] if name.startswith('.') else name


class ProjectNotes:
    """The notes on the projects of one repository."""

    def __init__(self, repo_docs: str, log=None):
        self.log = log or MiAZLog('MiAZ.ProjectNotes')
        self.root = os.path.join(notes_dir(repo_docs), PROJECTS_DIRNAME)

    def folder(self, key: str) -> str:
        return os.path.join(self.root, _folder_name(key))

    def store(self, key: str) -> NotesStore:
        """Where the notes of one project are read and written. Its folder is
        made with the first note."""
        return NotesStore(self.folder(key), self.log, create=False)

    def key_of(self, path: str) -> Optional[str]:
        """The project a note file is about, or None for one on a document."""
        folder = os.path.dirname(path)
        if os.path.dirname(folder) != self.root:
            return None
        return unquote(os.path.basename(folder))

    def paths(self, key: str) -> List[str]:
        return self.store(key).list_for_document(NOTE_NAME)

    def count(self, key: str) -> int:
        return len(self.paths(key))

    def keys(self) -> List[str]:
        """The projects that have notes, deleted ones included."""
        try:
            names = sorted(os.listdir(self.root))
        except OSError:
            return []
        return [key for key in map(unquote, names) if self.paths(key)]

    # Writing
    def create(self, key: str, header: Dict[str, str], body: str) -> str:
        return self.store(key).create(NOTE_NAME, header, body)

    def remember(self, key: str, title: str):
        """The project is going and its notes stay: keep what it was called."""
        if not self.paths(key):
            return
        path = os.path.join(self.folder(key), TITLE_FILE)
        try:
            with open(path, 'w', encoding='utf-8') as fout:
                json.dump({'title': title}, fout, ensure_ascii=False)
        except OSError as error:
            self.log.error(f"Could not write '{path}': {error}")

    def title(self, key: str) -> str:
        """What a deleted project was called, or its key."""
        try:
            with open(os.path.join(self.folder(key), TITLE_FILE),
                      encoding='utf-8') as fin:
                return str(json.load(fin)['title'])
        except (OSError, ValueError, KeyError, TypeError):
            return key

    def delete(self, key: str) -> int:
        """Delete every note on a project. Returns how many went."""
        store, paths = self.store(key), self.paths(key)
        for path in paths:
            store.delete(path)
        self._tidy(key)
        return len(paths) - self.count(key)

    def attach(self, path: str, key: str) -> str:
        """Move a note, from a document or another project, to this project.
        Returns its new path."""
        return self._move(path, self.store(key), NOTE_NAME)

    def attach_to_document(self, path: str, store: NotesStore, name: str) -> str:
        """Move a note, wherever it is, to a document. Returns its new path."""
        return self._move(path, store, name)

    def _move(self, path: str, store: NotesStore, name: str) -> str:
        origin = self.key_of(path)
        target = store.attach(path, name)
        if origin is not None:
            self._tidy(origin)
        return target

    def _tidy(self, key: str):
        """Remove the folder of a project once its last note has gone."""
        folder = self.folder(key)
        if self.paths(key) or not os.path.isdir(folder):
            return
        try:
            if os.path.exists(os.path.join(folder, TITLE_FILE)):
                os.unlink(os.path.join(folder, TITLE_FILE))
            os.rmdir(folder)
        except OSError as error:
            # Something else is in there. It is not ours to remove.
            self.log.warning(f"Folder '{folder}' stays: {error}")

    # Reading
    def notes(self, key: str, title: Optional[str] = None) -> List[Note]:
        """The notes on one project, newest first."""
        store = self.store(key)
        title = title or self.title(key)
        return newest_first(store.load(path, project=key, project_title=title)
                            for path in self.paths(key))

    def all_notes(self, titles: Dict[str, str]) -> List[Note]:
        """The notes on every project. `titles` are those that exist."""
        return [note for key in self.keys()
                for note in self.notes(key, titles.get(key))]


def notes_of_documents(store: NotesStore, names) -> List[Note]:
    """The notes on these documents, newest first."""
    names = set(names)
    # One listing for all of them: a rule may take a thousand documents.
    return newest_first(store.load(path) for path in store.list_all()
                        if store.document_id_of(path) in names)


def without_ocr(notes) -> List[Note]:
    return [note for note in notes if note.category != OCR_CATEGORY]
