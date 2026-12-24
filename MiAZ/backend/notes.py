"""
# File: notes.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: notes attached to documents: storage, categories, backup

Notes were MiAZNotes, a plugin, until 0.3. A note is part of what MiAZ knows
about a document, and reading or writing one has nothing to do with a window:
`miaz ocr` files the text it extracts as a note on a machine with no display.
So the store moved here and the views stayed in the frontend.

This is a move. The classes are the plugin's own, and the on-disk location is
unchanged, so every repository written by an older MiAZ is read by this one
with nothing to migrate.

Nothing here imports Gtk, Adw or Gdk. tests/test_notes.py fails if that
changes.
"""

import difflib
import getpass
import glob
import json
import os
import shutil
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from gettext import gettext as _
from typing import Dict, List, Tuple

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.util import check_zip_members

_module_log = MiAZLog('MiAZ.Notes')


# Where notes are kept inside a repository's .conf directory, and everywhere
# they have been kept before, oldest first. `MiAZNotes` was the plugin's name
# and then, briefly, the directory's; neither says what is in it.
NOTES_DIRNAME = 'notes'
LEGACY_DIRNAMES = (('plugins', 'MiAZNotes'), ('MiAZNotes',))


def notes_dir(repo_docs: str) -> str:
    """Where a repository keeps its notes."""
    return os.path.join(repo_docs, '.conf', NOTES_DIRNAME, 'data')


def legacy_notes_dirs(repo_docs: str) -> list:
    """Every place a repository's notes may still be, oldest first."""
    return [os.path.join(repo_docs, '.conf', *names, 'data')
            for names in LEGACY_DIRNAMES]


def _unique_name(path: str) -> str:
    """`path`, or the next free name beside it.

    Same shape the store uses for two notes filed in one second: a counter
    before the extension, which document_id_of, list_for_document and
    rename_for_document all ignore.
    """
    if not os.path.exists(path):
        return path
    stem, extension = os.path.splitext(path)
    counter = 2
    while os.path.exists(f'{stem}-{counter}{extension}'):
        counter += 1
    return f'{stem}-{counter}{extension}'


def _move_tree(source: str, target: str, log) -> int:
    """Move everything under `source` into `target`, overwriting nothing.

    Returns the number of files moved. The source tree is removed only where
    it ends up empty, so anything that could not be moved stays where it is
    rather than being deleted.
    """
    moved = 0
    for root, _dirs, files in os.walk(source):
        relative = os.path.relpath(root, source)
        destination = target if relative == '.' else os.path.join(target, relative)
        os.makedirs(destination, exist_ok=True)
        for filename in files:
            source_file = os.path.join(root, filename)
            target_file = _unique_name(os.path.join(destination, filename))
            try:
                shutil.move(source_file, target_file)
                moved += 1
                if os.path.basename(target_file) != filename:
                    log.warning(f"Note '{filename}' already existed at the new "
                                f"location; kept both, the moved one as "
                                f"'{os.path.basename(target_file)}'")
            except OSError as error:
                log.error(f"Could not move '{source_file}': {error}")

    # os.listdir rather than walk's `dirs` and `files`: those are read before
    # the children are removed, so the parent still looks occupied and the
    # directory this exists to clear away is the one that survives.
    try:
        for root, _dirs, _files in os.walk(source, topdown=False):
            if not os.listdir(root):
                os.rmdir(root)
    except OSError as error:
        log.debug(f"Old notes directory not removed: {error}")
    return moved


def migrate_notes(repo_docs: str, log=None) -> int:
    """Gather a repository's notes into .conf/notes.

    They have been in two other places. `.conf/plugins/MiAZNotes` is where the
    plugin wrote them, and `.conf/MiAZNotes` is where they briefly went when
    the plugin became core, before the directory got a name that describes
    what is in it rather than what used to manage it. Both are read, oldest
    first, because a repository can hold both: one MiAZ knew the first
    location and a later one knew the second.

    Runs whenever a repository is opened, by the window or by a command, so a
    repository migrates the first time either one touches it. Returns how many
    files were moved, which is 0 for a repository with nothing to move: the
    common case after the first open.

    Nothing is ever overwritten. A file whose name is taken at the target
    arrives beside the one already there.
    """
    log = log or _module_log
    target = os.path.join(repo_docs, '.conf', NOTES_DIRNAME)
    moved = 0
    for names in LEGACY_DIRNAMES:
        source = os.path.join(repo_docs, '.conf', *names)
        if os.path.isdir(source):
            moved += _move_tree(source, target, log)

    if moved:
        log.info(f"Notes migrated: {moved} file(s) now in {target}")
    return moved


HEADER_KEYS = ('Author', 'Category', 'Date', 'Priority', 'Status')
DEFAULT_CATEGORY = 'General'
DEFAULT_PRIORITY = 'Medium'
DEFAULT_STATUS = 'Draft'
NOTE_EXTENSION = '.md'


def N_(text: str) -> str:
    """Mark a value for translation without translating it."""
    return text


# The values the editor offers, as they are stored: always in English, so a
# note means the same whatever language the window is in. label_of() is what a
# person reads.
CATEGORIES = (N_('General'), N_('Personal'), N_('Work'), N_('Finance'),
              N_('Legal'), N_('Health'), N_('Reference'))
# Lowest first: the order is the rank a listing sorts by.
PRIORITIES = (N_('Low'), N_('Medium'), N_('High'), N_('Critical'))
STATUSES = (N_('Draft'), N_('In Progress'), N_('Review'), N_('Done'),
            N_('Archived'))

KNOWN_VALUES = {'Category': CATEGORIES, 'Priority': PRIORITIES,
                'Status': STATUSES}


def label_of(value: str) -> str:
    """What a stored value reads as in the language of the user."""
    return _(value) if value else ''


def canonical(key: str, value: str) -> str:
    """The stored form of a header value.

    Until 0.6 the editor stored the translated word, while a new note got the
    English default, so a filter in a translated window missed half the notes.
    Both spellings are read as the English one. A category the user invented
    is kept as it is.
    """
    value = (value or '').strip()
    known = KNOWN_VALUES.get(key, ())
    if value in known:
        return value
    for item in known:
        if value and value == _(item):
            return item
    return value


# How far into the rename journal the notes have got. It sits beside the notes
# rather than among them, so a notes backup does not carry it.
RENAMES_POSITION = 'renames-position'


def follow_renames(repo_docs: str, journal, log=None) -> int:
    """Move the notes of every document renamed since the last call.

    A rename made in the window or by `miaz rename` is in the journal, whoever
    was listening. The first call reads the whole journal, which reattaches the
    notes an older `miaz rename` left behind. A name that a document has again
    is skipped: its notes may be that document's own.
    """
    log = log or _module_log
    data_dir = notes_dir(repo_docs)
    if journal is None or not os.path.isdir(data_dir):
        return 0
    marker = os.path.join(os.path.dirname(data_dir), RENAMES_POSITION)
    try:
        with open(marker, encoding='utf-8') as fin:
            position = int(fin.read().strip() or 0)
    except (OSError, ValueError):
        position = 0
    upto = journal.position()
    if position == upto:
        return 0
    store = NotesStore(data_dir, log)
    moved = 0
    for old, new in journal.since(position):
        if os.path.exists(os.path.join(repo_docs, old)):
            continue
        moved += len(store.rename_for_document(old, new))
    try:
        with open(marker, 'w', encoding='utf-8') as fout:
            fout.write(f'{upto}\n')
    except OSError as error:
        log.warning(f"Could not record how far notes followed renames: {error}")
    if moved:
        log.info(f"{moved} notes moved to the new name of their document")
    return moved


def suggest_documents(missing_id: str, candidates, limit: int = 5) -> List[str]:
    """The documents most likely to be the one a note lost, best first.

    A document renamed outside MiAZ keeps most of its name, so the names are
    compared as text. Anything less than fairly alike is left out: a wrong
    suggestion at the top of a list gets clicked.
    """
    scored = []
    for name in candidates:
        ratio = difflib.SequenceMatcher(None, missing_id, name).ratio()
        if ratio >= 0.6:
            scored.append((-ratio, name))
    return [name for _score, name in sorted(scored)[:limit]]
FRONTMATTER_DELIMITER = '---'


def holds(value: str, wanted: str) -> bool:
    """True when `wanted` is empty, or is part of `value` whatever the case.

    The one rule every note filter follows. A note is found by part of a word
    for the same reason a document is: what somebody types is the word they
    remember, not the value as it is written down.
    """
    if not wanted:
        return True
    return wanted.upper() in (value or '').upper()


@dataclass(frozen=True)
class Note:
    """One note, as everything that reads notes sees it.

    The header is a dictionary because that is what the file holds and what
    the editor writes back. The five keys that mean something are properties,
    so a caller showing a note does not spell the key names again.
    """

    path: str
    document_id: str
    header: Dict[str, str]
    body: str
    # Set for a note on a project, which has no document_id.
    project: str = ''
    project_title: str = ''

    @property
    def about(self) -> str:
        """What the note is filed against: a document or a project."""
        return self.document_id or self.project_title

    @property
    def author(self) -> str:
        return self.header.get('Author', '')

    @property
    def category(self) -> str:
        return self.header.get('Category', '')

    @property
    def date(self) -> str:
        return self.header.get('Date', '')

    @property
    def priority(self) -> str:
        return self.header.get('Priority', '')

    @property
    def status(self) -> str:
        return self.header.get('Status', '')

    @property
    def summary(self) -> str:
        """The first line worth reading, which is what a listing shows."""
        return NotesStore.summary_of(self.body)


def note_matches(note: Note, text: str = '', document: str = '',
                 category: str = '', status: str = '', priority: str = '') -> bool:
    """Whether a note passes every filter given. See NotesStore.search."""
    if not holds(note.document_id, document):
        return False
    # Either spelling finds a note: the stored one, or the word the window
    # shows for it.
    if not all(holds(value, wanted) or holds(label_of(value), wanted)
               for value, wanted in ((note.category, category),
                                     (note.status, status),
                                     (note.priority, priority))):
        return False
    return not text or holds('\n'.join(
        [note.about, note.body, *note.header.values()]), text)


def newest_first(notes) -> List[Note]:
    """By the date the header carries, which is the date a listing shows.

    The filename timestamp is the note's creation and stops moving when a
    note is edited, which would leave a listing looking unsorted.
    """
    return sorted(notes, key=lambda note: (note.date, note.path), reverse=True)


class NotesStore:
    """File-based store for plain Markdown notes with a YAML-style header."""

    def __init__(self, data_dir: str, log, create: bool = True):
        """`create=False` leaves the folder to be made by the first note."""
        self.data_dir = data_dir
        self.log = log
        if create and not os.path.exists(self.data_dir):
            try:
                os.makedirs(self.data_dir, exist_ok=True)
            except Exception as error:
                self.log.error(f"Could not create notes data dir '{self.data_dir}': {error}")

    # CRUD
    def create(self, document_id: str, header: Dict[str, str], body: str) -> str:
        timestamp = datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')
        note_path = self._free_path(document_id, timestamp)
        merged = self.default_header()
        merged.update({k: v for k, v in header.items() if v is not None})
        merged['Date'] = self._now_local()
        self._write(note_path, merged, body)
        self.log.debug(f"Note created: {note_path}")
        return note_path

    def _free_path(self, document_id: str, timestamp: str) -> str:
        """A note path nothing is using yet.

        The name is stamped to the second, so two notes filed against one
        document inside the same second used to land on the same path and the
        second silently overwrote the first. A person clicking twice rarely
        managed it; `miaz ocr A.pdf A.pdf` manages it every time.

        The suffix goes after the timestamp, where document_id_of (which
        splits on the last '_'), list_for_document (which globs '<id>_*') and
        rename_for_document (which keeps everything after the id) all ignore
        it.
        """
        base = os.path.join(self.data_dir, f"{document_id}_{timestamp}")
        candidate = f"{base}{NOTE_EXTENSION}"
        counter = 2
        while os.path.exists(candidate):
            candidate = f"{base}-{counter}{NOTE_EXTENSION}"
            counter += 1
        return candidate

    def read(self, note_path: str) -> Tuple[Dict[str, str], str]:
        try:
            with open(note_path, 'r', encoding='utf-8') as fin:
                text = fin.read()
        except Exception as error:
            self.log.warning(f"Could not read note '{note_path}': {error}")
            return self.default_header(), ''
        return self.parse_header(text)

    def update(self, note_path: str, header: Dict[str, str], body: str) -> None:
        merged = self.default_header()
        merged.update({k: v for k, v in header.items() if v is not None})
        merged['Date'] = self._now_local()
        self._write(note_path, merged, body)
        self.log.debug(f"Note updated: {note_path}")

    def set_fields(self, note_path: str, **fields) -> bool:
        """Change header values of a note and nothing else in it.

        The date is kept: it says when the note was last written, and filing
        ten notes as Done is not writing them again.
        """
        header, body = self.read(note_path)
        changed = {key: value for key, value in fields.items()
                   if header.get(key) != value}
        if not changed or not os.path.exists(note_path):
            return False
        header.update(changed)
        self._write(note_path, header, body)
        return True

    def attach(self, note_path: str, document_id: str) -> str:
        """File one note against another document. Returns its new path."""
        if (os.path.dirname(note_path) == self.data_dir
                and self.document_id_of(note_path) == document_id):
            return note_path
        stamp = os.path.basename(note_path)[:-len(NOTE_EXTENSION)]
        stamp = stamp[stamp.rfind('_') + 1:]
        target = self._free_path(document_id, stamp)
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            os.rename(note_path, target)
        except OSError as error:
            self.log.error(f"Could not attach note '{note_path}': {error}")
            return note_path
        self.log.debug(f"Note attached: {note_path} -> {target}")
        return target

    def orphans(self, document_ids) -> List[str]:
        """The notes whose document is not among the ones given."""
        present = set(document_ids)
        return [path for path in self.list_all()
                if self.document_id_of(path) not in present]

    def delete(self, note_path: str) -> None:
        try:
            os.unlink(note_path)
            self.log.debug(f"Note deleted: {note_path}")
        except OSError as error:
            self.log.error(f"Could not delete note '{note_path}': {error}")

    # Queries
    def list_for_document(self, document_id: str) -> List[str]:
        pattern = os.path.join(
            glob.escape(self.data_dir),
            f"{glob.escape(document_id)}_*{NOTE_EXTENSION}")
        return sorted(glob.glob(pattern))

    def latest_body(self, document_id: str, category: str) -> str:
        """The body of the newest note of one category on a document, or ''.

        Note names carry their creation time, so the last one listed is the
        newest. Detect uses it to read the text MiAZOCR already extracted.
        """
        for note_path in reversed(self.list_for_document(document_id)):
            header, body = self.read(note_path)
            if header.get('Category') == category:
                return body
        return ''

    def count_for_document(self, document_id: str) -> int:
        return len(self.list_for_document(document_id))

    def has_notes(self, document_id: str) -> bool:
        if not document_id:
            return False
        return self.count_for_document(document_id) > 0

    def list_all(self) -> List[str]:
        pattern = os.path.join(glob.escape(self.data_dir), f"*{NOTE_EXTENSION}")
        return sorted(glob.glob(pattern))

    def search(self, text: str = '', document: str = '', category: str = '',
               status: str = '', priority: str = '') -> List[Note]:
        """Every note that matches all of the filters given, newest first.

        Each filter is part of a value, compared without case. `text` is
        looked for in the body, in the header values and in the name of the
        document the note is filed against, so one word finds a note whether
        it was written in the note or is what the note is about.

        Reads every note, which is what filtering on their contents means. A
        repository holds tens of them, not thousands, and the all-notes view
        already reads them all to show them.
        """
        return newest_first(
            note for note in map(self.load, self.list_all())
            if note_matches(note, text, document, category, status, priority))

    def load(self, path: str, **project) -> Note:
        """One note, read. A note on a project says so and has no document."""
        header, body = self.read(path)
        return Note(path=path, header=header, body=body,
                    document_id='' if project else self.document_id_of(path),
                    **project)

    def document_id_of(self, note_path: str) -> str:
        name = os.path.basename(note_path)
        if name.endswith(NOTE_EXTENSION):
            name = name[: -len(NOTE_EXTENSION)]
        sep = name.rfind('_')
        if sep < 0:
            return name
        return name[:sep]

    def rename_for_document(self, old_id: str, new_id: str) -> List[Tuple[str, str]]:
        moves = []
        for note_path in self.list_for_document(old_id):
            basename = os.path.basename(note_path)
            new_basename = new_id + basename[len(old_id):]
            new_path = os.path.join(self.data_dir, new_basename)
            if os.path.exists(new_path):
                # os.rename would replace it: two notes made in the same second.
                self.log.error(f"Note not moved, '{new_path}' already exists")
                continue
            try:
                os.rename(note_path, new_path)
                moves.append((note_path, new_path))
                self.log.debug(f"Note renamed: {note_path} -> {new_path}")
            except OSError as error:
                self.log.error(f"Could not rename note '{note_path}': {error}")
        return moves

    # Header helpers
    def parse_header(self, text: str) -> Tuple[Dict[str, str], str]:
        header = self.default_header()
        lines = text.splitlines()

        idx = 0
        while idx < len(lines) and lines[idx].strip() == '':
            idx += 1

        if idx >= len(lines) or lines[idx].strip() != FRONTMATTER_DELIMITER:
            self.log.warning("Note has no YAML frontmatter; loading as body-only")
            return header, text

        idx += 1
        while idx < len(lines):
            line = lines[idx]
            if line.strip() == FRONTMATTER_DELIMITER:
                idx += 1
                break
            if ':' in line:
                key, _, value = line.partition(':')
                key = key.strip()
                value = value.strip()
                if key in HEADER_KEYS:
                    header[key] = canonical(key, value)
            idx += 1
        else:
            self.log.warning("Note frontmatter is not closed; loading as body-only")
            return self.default_header(), text

        if idx < len(lines) and lines[idx].strip() == '':
            idx += 1

        body = '\n'.join(lines[idx:])
        return header, body

    def serialize_header(self, header: Dict[str, str]) -> str:
        out = [FRONTMATTER_DELIMITER]
        for key in HEADER_KEYS:
            value = header.get(key, '')
            if value is None:
                value = ''
            out.append(f"{key}: {value}")
        out.append(FRONTMATTER_DELIMITER)
        out.append('')
        return '\n'.join(out)

    def default_header(self) -> Dict[str, str]:
        return {
            'Author': self._username(),
            'Category': DEFAULT_CATEGORY,
            'Date': self._now_local(),
            'Priority': DEFAULT_PRIORITY,
            'Status': DEFAULT_STATUS,
        }

    @staticmethod
    def summary_of(body: str) -> str:
        for line in body.splitlines():
            stripped = line.strip().lstrip('#').strip()
            if stripped:
                if len(stripped) > 80:
                    return stripped[:77] + '...'
                return stripped
        return ''

    # Internals
    def _write(self, note_path: str, header: Dict[str, str], body: str) -> None:
        content = self.serialize_header(header) + '\n' + (body or '')
        try:
            os.makedirs(os.path.dirname(note_path), exist_ok=True)
            with open(note_path, 'w', encoding='utf-8', newline='\n') as fout:
                fout.write(content)
        except Exception as error:
            self.log.error(f"Could not write note '{note_path}': {error}")

    @staticmethod
    def _now_local() -> str:
        return datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    @staticmethod
    def _username() -> str:
        try:
            return getpass.getuser()
        except Exception:
            return ''


class CategoryStore:
    """Persists user-added note categories alongside the note files."""

    FILENAME = 'categories.json'

    def __init__(self, data_dir: str, log):
        self.data_dir = data_dir
        self.log = log
        self._path = os.path.join(self.data_dir, self.FILENAME)

    def list(self) -> List[str]:
        if not os.path.isfile(self._path):
            return []
        try:
            with open(self._path, 'r', encoding='utf-8') as fin:
                data = json.load(fin)
        except Exception as error:
            self.log.warning(f"Could not read categories '{self._path}': {error}")
            return []
        if not isinstance(data, list):
            return []
        return sorted({str(x).strip() for x in data
                       if isinstance(x, str) and x.strip()})

    def has(self, name: str) -> bool:
        return (name or '').strip() in set(self.list())

    def add(self, name: str) -> bool:
        name = (name or '').strip()
        if not name:
            return False
        items = set(self.list())
        if name in items:
            return False
        items.add(name)
        return self._save(items)

    def remove(self, name: str) -> bool:
        name = (name or '').strip()
        if not name:
            return False
        items = set(self.list())
        if name not in items:
            return False
        items.discard(name)
        return self._save(items)

    def _save(self, items) -> bool:
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            with open(self._path, 'w', encoding='utf-8') as fout:
                json.dump(sorted(items), fout, ensure_ascii=False, indent=2)
            return True
        except Exception as error:
            self.log.error(f"Could not save categories '{self._path}': {error}")
            return False


def _report(progress, message: str, fraction: float = None):
    """Send one progress update, when the caller asked for them.

    Called from wherever the backup runs, a worker thread included: this module
    knows nothing about the UI, so marshalling is the caller's job.
    """
    if progress is not None:
        progress(message, fraction)


class NotesBackup:
    """Zip/unzip the plugin's notes data directory."""

    def __init__(self, data_dir: str, log):
        self.data_dir = data_dir
        self.log = log

    @staticmethod
    def default_backup_name() -> str:
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        return f"MiAZNotes-backup-{timestamp}.zip"

    def backup(self, dest_zip: str, progress=None) -> int:
        """Zip the data directory. progress(message, fraction) is optional and
        is called once per note, so the caller can drive a progress bar."""
        if not os.path.exists(self.data_dir):
            self.log.warning(f"Notes data dir does not exist: {self.data_dir}")
            return 0

        # Listed before writing anything: the total is what makes the caller's
        # progress bar a bar rather than a spinner.
        entries = []
        for root, _dirs, files in os.walk(self.data_dir):
            for filename in files:
                absolute = os.path.join(root, filename)
                entries.append((absolute, os.path.relpath(absolute, self.data_dir)))

        count = 0
        try:
            with zipfile.ZipFile(dest_zip, 'w', zipfile.ZIP_DEFLATED) as zfile:
                for absolute, relative in entries:
                    zfile.write(absolute, relative)
                    count += 1
                    _report(progress, relative, count / len(entries))
        except Exception as error:
            self.log.error(f"Backup failed ({dest_zip}): {error}")
            return 0
        self.log.info(f"Backed up {count} notes to {dest_zip}")
        return count

    def restore(self, source_zip: str, merge: bool = True, progress=None) -> int:
        if not os.path.exists(source_zip):
            self.log.error(f"Backup file not found: {source_zip}")
            return 0

        if not merge and os.path.exists(self.data_dir):
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            backup_dir = f"{self.data_dir}.bak-{timestamp}"
            try:
                os.rename(self.data_dir, backup_dir)
                self.log.info(f"Existing notes preserved at {backup_dir}")
            except OSError as error:
                self.log.error(f"Could not rename '{self.data_dir}': {error}")
                return 0

        os.makedirs(self.data_dir, exist_ok=True)

        count = 0
        try:
            with zipfile.ZipFile(source_zip, 'r') as zfile:
                # A restore archive is a file the user picked, so it is as
                # untrusted as an imported plugin zip. Same check, and it runs
                # over the whole listing before anything is written.
                check_zip_members(zfile.namelist(), self.data_dir)
                members = [info for info in zfile.infolist() if not info.is_dir()]
                for info in members:
                    zfile.extract(info, self.data_dir)
                    count += 1
                    _report(progress, info.filename, count / len(members))
        except Exception as error:
            self.log.error(f"Restore failed ({source_zip}): {error}")
            return 0
        self.log.info(f"Restored {count} notes from {source_zip}")
        return count

    def reset_data_dir(self) -> None:
        if os.path.exists(self.data_dir):
            try:
                shutil.rmtree(self.data_dir)
            except OSError as error:
                self.log.error(f"Could not remove '{self.data_dir}': {error}")
        os.makedirs(self.data_dir, exist_ok=True)
