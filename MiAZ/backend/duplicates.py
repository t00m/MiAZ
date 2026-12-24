# File: duplicates.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Find documents with identical content. No GTK/Adw/Gdk imports
#              (backend layer), so it runs without a display.

import hashlib
import os
import stat

from MiAZ.backend.log import MiAZLog

log = MiAZLog('MiAZ.Duplicates')

# Read in chunks: the largest document in a real repository here is 47 MB and
# nothing may load a whole file into memory.
CHUNK = 1024 * 1024


def file_digest(path):
    """The sha256 of a file, or None when it cannot be read.

    A file the scan cannot open is skipped rather than raising: one bad file
    must not cost the whole result.
    """
    try:
        digest = hashlib.sha256()
        with open(path, 'rb') as handle:
            for chunk in iter(lambda: handle.read(CHUNK), b''):
                digest.update(chunk)
        return digest.hexdigest()
    except (OSError, ValueError) as error:
        log.debug(f"Cannot hash '{path}': {error}")
        return None


def _by_size(paths):
    """{size: [path]}, skipping anything that is not a readable file.

    One stat per path. It used to call os.path.isfile and then
    os.path.getsize, both of which reach os.stat, so every document cost two
    round trips to answer one question. On a remote repository of 1322
    documents that is 1322 round trips spent on nothing.
    """
    sizes = {}
    for path in paths:
        try:
            status = os.stat(path)
        except OSError as error:
            log.debug(f"Cannot stat '{path}': {error}")
            continue
        if not stat.S_ISREG(status.st_mode):
            continue
        sizes.setdefault(status.st_size, []).append(path)
    return sizes


class ContentIndex:
    """Whether a file is already a document of a repository, by its content.

    Compared by size first and by sha256 only when a size matches, so asking
    does not hash the whole repository. It reads the folder once, when made:
    say with add() what is copied in afterwards.
    """

    def __init__(self, docs_dir):
        try:
            with os.scandir(docs_dir) as entries:
                names = [entry.path for entry in entries
                         if entry.is_file(follow_symlinks=False)
                         and not entry.name.startswith('.')]
        except OSError as error:
            log.error(f"Cannot list '{docs_dir}': {error}")
            names = []
        self._sizes = _by_size(names)
        self._digests = {}

    def add(self, path):
        for size, paths in _by_size([path]).items():
            self._sizes.setdefault(size, []).extend(paths)

    def holds(self, path, digest=None) -> bool:
        """Whether the repository has this file's content. Pass its digest
        when it is known already."""
        for size in _by_size([path]):
            for candidate in self._sizes.get(size, ()):
                if digest is None:
                    digest = file_digest(path)
                    if digest is None:
                        return False
                if candidate not in self._digests:
                    self._digests[candidate] = file_digest(candidate)
                if self._digests[candidate] == digest:
                    return True
        return False


def find_duplicates(paths):
    """{path: [other paths with identical content]}, exact matches only.

    Files are grouped by size first, and a size holding one file is never
    hashed: two files of different sizes cannot be identical, so the prefilter
    is exact and costs nothing. On a 1336 document repository that hashes 302
    files instead of 1336.

    Exact means byte for byte. The same letter scanned twice does not match.
    """
    by_hash = {}
    for group in _by_size(paths).values():
        if len(group) < 2:
            continue
        for path in group:
            digest = file_digest(path)
            if digest is not None:
                by_hash.setdefault(digest, []).append(path)

    duplicates = {}
    for group in by_hash.values():
        if len(group) < 2:
            continue
        for path in group:
            duplicates[path] = [other for other in group if other != path]
    return duplicates
