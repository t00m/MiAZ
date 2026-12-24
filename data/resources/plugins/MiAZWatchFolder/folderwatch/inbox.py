# File: inbox.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: What waits in a watched folder. No GTK here.

import os

from MiAZ.backend.importer import file_stamp, is_junk

# What browsers and sync programs call a file they have not finished.
UNFINISHED = ('.part', '.partial', '.crdownload', '.download', '.opdownload',
              '.tmp', '.filepart')

# Why a folder cannot be watched.
IS_WATCHED = 'watched'
IS_REPOSITORY = 'repository'


def is_repository(folder) -> bool:
    return os.path.exists(os.path.join(folder, '.conf', 'repo.json'))


def waiting(folder) -> dict:
    """{path: stamp} of the files in a folder that may be added.

    The ones directly inside. Left out: links, empty files, files of the
    operating system, locks of office programs and unfinished downloads. A
    folder that is not there, such as an unplugged disk, holds nothing.
    """
    if is_repository(folder):
        return {}
    try:
        with os.scandir(folder) as entries:
            paths = [entry.path for entry in entries
                     if entry.is_file(follow_symlinks=False)
                     and not is_junk(entry.name)
                     and not entry.name.startswith('~')
                     and not entry.name.lower().endswith(UNFINISHED)]
    except OSError:
        return {}
    found = {}
    for path in sorted(paths):
        stamp = file_stamp(path)
        if stamp is not None and stamp[0] > 0:
            found[path] = stamp
    return found


def look(folders, before, leave) -> tuple:
    """(seen, ready): what is in the folders now, and what can be added.

    A file is ready when it is exactly as it was at the previous look, so one
    being copied or downloaded waits until it stops changing. `leave` holds
    files to pass over, by path, with the stamp they had: a file that changed
    since is a new one.
    """
    seen = {}
    for folder in folders:
        seen.update(waiting(folder))
    ready = [path for path, stamp in seen.items()
             if before.get(path) == stamp
             and tuple(leave.get(path) or ()) != stamp]
    return seen, ready


def refusal(folder, folders, repositories) -> str:
    """Why a folder cannot be watched, or '' when it can.

    A repository is never watched, nor is anything inside one: its documents
    would leave it for the Trash.
    """
    folder = os.path.realpath(folder)
    if folder in {os.path.realpath(other) for other in folders}:
        return IS_WATCHED
    if is_repository(folder):
        return IS_REPOSITORY
    for repository in repositories:
        root = os.path.realpath(repository)
        if folder == root or folder.startswith(root.rstrip(os.sep) + os.sep):
            return IS_REPOSITORY
    return ''
