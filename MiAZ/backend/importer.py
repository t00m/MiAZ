
"""
# File: importer.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Put documents from the filesystem into a repository
"""

import os
from collections import namedtuple
from gettext import gettext as _

from MiAZ.backend import util as util_module
from MiAZ.backend.duplicates import file_digest

# Files an operating system leaves in folders, never documents.
JUNK_NAMES = {'thumbs.db', 'desktop.ini', '.ds_store', 'ehthumbs.db'}


def is_junk(member):
    """True for a path that is not a document: a folder, a hidden file, the
    macOS resource fork folder, or an operating system's index file."""
    if member.endswith('/'):
        return True
    parts = member.replace('\\', '/').split('/')
    if '__MACOSX' in parts:
        return True
    name = parts[-1]
    return not name or name.startswith('.') or name.lower() in JUNK_NAMES


def expand_paths(paths, recursive: bool = False):
    """The files a set of given paths would import.

    Directories are replaced by the files they hold: the ones directly inside,
    or the whole tree when recursive. Everything else is kept as it is,
    including a path that does not exist, so the import reports it as failed
    instead of silently dropping it. Symlinked directories are not followed,
    since a link pointing back up the tree would otherwise walk forever.

    The order given is preserved and each file appears once, so the count a
    dialog shows is the number of files the import then copies.
    """
    files = []
    seen = set()

    def add(path):
        if path not in seen:
            seen.add(path)
            files.append(path)

    for path in paths:
        if not path:
            # A remote URI dropped from a browser has no local path.
            continue
        if not os.path.isdir(path):
            add(path)
            continue
        if recursive:
            for folder, _dirs, names in os.walk(path, followlinks=False):
                for name in sorted(names):
                    add(os.path.join(folder, name))
        else:
            for name in sorted(os.listdir(path)):
                child = os.path.join(path, name)
                if os.path.isfile(child):
                    add(child)
    return files


def free_target(docs_dir: str, basename: str) -> str:
    """A path in the repository that nothing is using yet.

    Two directories can each hold a scan.pdf, and both normalize to the same
    repository name. The copy used to overwrite, so importing a directory tree
    kept the last file of each name and lost the others without a word.

    The number goes on the concept, which is the field a person wrote, not on
    the end of the name: the last field is who the document was sent to, and a
    suffix there would invent a recipient.
    """
    target = os.path.join(docs_dir, basename)
    if not os.path.exists(target):
        return target

    name, extension = os.path.splitext(basename)
    counter = 2
    while True:
        fields = name.split('-')
        if len(fields) == 7:
            fields[5] = f'{fields[5]}_{counter}'
            candidate = '-'.join(fields)
        else:
            candidate = f'{name}_{counter}'
        target = os.path.join(docs_dir, f'{candidate}{extension}')
        if not os.path.exists(target):
            return target
        counter += 1


def import_paths(util, docs_dir: str, paths, report=None):
    """Copy every path into the repository under its normalized name.

    Returns (imported, failed): the repository names written, in the order
    they were written, and the basenames of the ones that could not be. Both
    lists, because the caller says what happened: the window shows a toast
    and the command line prints the names.

    Nothing here draws anything, which is why `miaz add` and the window's own
    Add can be the same operation.

    `report(message, fraction)` is called once per document when given, saying
    "340 of 1322" and the name of the document that just arrived. A large
    import is one job, so without it the indicator says "1 running" for as long
    as the copy takes and nothing else. `miaz add` passes none.

    The report comes after the copy, not before it. Reporting first meant the
    last document was announced as finished while it was still being written,
    so the bar sat at 100% for however long the final copy took.
    """
    imported = []
    failed = []
    total = len(paths)
    for position, source in enumerate(paths, start=1):
        name = os.path.basename(source) if source else str(source)
        try:
            # Uppercase here rather than leaving it to the window. A repository
            # stores its names uppercase, and filename_normalize does not do
            # that half: the workspace scan used to rename the file a second
            # time, right after the import, and there is no workspace scan
            # behind `miaz add`.
            basename = util.filename_upper(util.filename_normalize(source))
            target = free_target(docs_dir, basename)
            if util.filename_import(source, target):
                imported.append(os.path.basename(target))
            else:
                failed.append(name)
        except Exception as error:
            failed.append(name)
            util.log.error(f"Could not import '{source}': {error}")
        if report is not None:
            report(_('{done} of {total}: {name}').format(
                done=position, total=total, name=name), position / total)
    return imported, failed


# What move_into_repository did with one file: `target` is the document made,
# '' when the repository had that content already; `trashed` whether the
# original left its folder; `error` why nothing was done, '' when it was.
Moved = namedtuple('Moved', 'target trashed error')


def file_stamp(path):
    """(size, modification time) of a file, or None when it cannot be read."""
    try:
        status = os.stat(path)
    except OSError:
        return None
    return status.st_size, status.st_mtime_ns


def move_into_repository(util, docs_dir: str, source: str, content) -> Moved:
    """Copy a file into the repository and send the original to the Trash.

    The original goes only once the repository is known to hold the same bytes:
    the copy is read back and compared, and a file that changed meanwhile is
    left alone, since something is still writing it. `content` is the
    ContentIndex of the repository.

    Nothing is announced here. The caller emits 'filename-added' for the
    target, from the main loop.
    """
    stamp = file_stamp(source)
    digest = file_digest(source)
    if stamp is None or digest is None:
        return Moved('', False, _('it cannot be read'))
    target = ''
    if not content.holds(source, digest):
        target = free_target(
            docs_dir, util.filename_upper(util.filename_normalize(source)))
        copied = util.filename_copy(source, target) and file_digest(target) == digest
        if not copied or file_stamp(source) != stamp:
            if os.path.exists(target):
                os.unlink(target)
            return Moved('', False, _('it could not be copied') if not copied
                         else _('it is still being written'))
        content.add(target)
    elif file_stamp(source) != stamp:
        return Moved('', False, _('it is still being written'))
    try:
        util_module.trash_file(source)
    except OSError as error:
        util.log.warning(f"'{source}' stays in its folder: {error}")
        return Moved(target, False, '')
    return Moved(target, True, '')
