# File: renames.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The renames a repository went through, so plugin data can follow them. No GTK.

"""A journal of document renames, kept in the repository configuration.

A plugin that stores something per document (a project, a periodicity, an
amount) follows a rename through the 'filename-renamed' signal. A plugin that
is turned off hears nothing, so a document renamed meanwhile lost its project
or its amount when the plugin came back. The journal keeps every rename with a
sequence number; a plugin remembers the last one it saw and replays the rest
when it is turned on again.
"""

import json
import os
import threading

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.util import atomic_json_save

JOURNAL_NAME = 'renames.json'

# Kept short: a plugin off for longer than this many renames replays what is
# left and loses the oldest. Thousands of renames is a mass rename of the whole
# repository, which a plugin turned off for that long has no hope of following.
MAX_ENTRIES = 5000

_lock = threading.Lock()


class RenameJournal:
    """The renames of one repository, oldest first, each with a sequence number."""

    def __init__(self, conf_dir):
        self.path = os.path.join(conf_dir, JOURNAL_NAME)
        self.log = MiAZLog('MiAZ.Renames')

    def _read(self):
        try:
            with open(self.path, encoding='utf-8') as handle:
                data = json.load(handle)
        except FileNotFoundError:
            return {'next': 0, 'entries': []}
        except (OSError, ValueError) as error:
            self.log.warning(f"Rename journal unreadable, starting a new one: {error}")
            return {'next': 0, 'entries': []}
        if not isinstance(data, dict):
            return {'next': 0, 'entries': []}
        data.setdefault('next', 0)
        data.setdefault('entries', [])
        return data

    def append(self, old, new):
        """Record one rename, by document name."""
        old, new = os.path.basename(old), os.path.basename(new)
        if not old or not new or old == new:
            return
        with _lock:
            data = self._read()
            data['entries'].append({'seq': data['next'], 'old': old, 'new': new})
            data['next'] += 1
            data['entries'] = data['entries'][-MAX_ENTRIES:]
            try:
                atomic_json_save(self.path, data)
            except OSError as error:
                self.log.error(f"Could not record the rename of {old}: {error}")

    def position(self) -> int:
        """The sequence number the next rename will get."""
        return self._read()['next']

    def since(self, position):
        """(old, new) pairs recorded at or after `position`, oldest first."""
        return [(entry['old'], entry['new']) for entry in self._read()['entries']
                if entry.get('seq', -1) >= position]
