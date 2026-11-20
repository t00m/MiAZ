# pylint: disable=E1101
# File: importfromzip.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Plugin for importing documents from a ZIP file

import os
import shutil
import zipfile
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.duplicates import file_digest
from MiAZ.backend.importer import free_target
from MiAZ.backend.tasks import run_in_background
from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
    'Module':      'importfromzip',
    'Name':        'MiAZImportFromZip',
    'Loader':      'python',
    'Description': _('Import documents from a ZIP file'),
    'Authors':     'Tomás Vírseda <tomasvirseda@gmail.com>',
    'Copyright':   'Copyright © 2026 Tomás Vírseda',
    'Website':     'http://github.com/t00m/MiAZ',
    'Help':        'https://t00m.github.io/MiAZ/go.html?id=plugin-importfromzip',
    'Category':    'Documents',
    'Subcategory': 'Import',
    'MenuEntries': [
        ('import', _('Import documents from ZIP')),
    ]
}


# Files an operating system leaves in folders, never documents.
JUNK_NAMES = {'thumbs.db', 'desktop.ini', '.ds_store', 'ehthumbs.db'}


def is_junk(member):
    """True for a ZIP member that is not a document: a folder, a hidden file,
    the macOS resource fork folder, or an operating system's index file."""
    if member.endswith('/'):
        return True
    parts = member.replace('\\', '/').split('/')
    if '__MACOSX' in parts:
        return True
    name = parts[-1]
    return not name or name.startswith('.') or name.lower() in JUNK_NAMES


def documents_in_zip(zip_path):
    """(documents, skipped): the member names worth importing, and how many
    were left out as junk. Raises zipfile.BadZipFile for a file that is not a
    ZIP archive."""
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
    documents = [name for name in names if not is_junk(name)]
    skipped = len([name for name in names if not name.endswith('/')]) - len(documents)
    return documents, skipped


def already_present(docs_dir, filepaths):
    """The files whose content is already a document in the repository.

    Compared by size first and by sha256 only when the size matches, so a ZIP
    imported twice does not hash the whole repository.
    """
    sizes = {}
    try:
        entries = list(os.scandir(docs_dir))
    except OSError:
        return set()
    for entry in entries:
        if entry.is_file(follow_symlinks=False) and not entry.name.startswith('.'):
            try:
                sizes.setdefault(entry.stat().st_size, []).append(entry.path)
            except OSError:
                continue
    digests = {}
    present = set()
    for filepath in filepaths:
        try:
            size = os.path.getsize(filepath)
        except OSError:
            continue
        candidates = sizes.get(size)
        if not candidates:
            continue
        digest = file_digest(filepath)
        if digest is None:
            continue
        for candidate in candidates:
            if candidate not in digests:
                digests[candidate] = file_digest(candidate)
            if digests[candidate] == digest:
                present.add(filepath)
                break
    return present


def copy_into_repository(util, docs_dir, filepaths, log):
    """Copy the extracted files into the repository. Returns (targets, failed).

    Each file gets its normalized, uppercase name, numbered on the concept when
    that name is taken. A ZIP often holds two scan.pdf in different folders,
    and a document can already be in the repository under the same name: the
    copy used to overwrite in both cases, without a word.

    Only the copy happens here. 'filename-added' is emitted later, from the
    main loop, which is why this does not go through importer.import_paths.
    """
    targets = []
    failed = []
    total = len(filepaths)
    for position, filepath in enumerate(filepaths, start=1):
        log.info(f"Copying document {position}/{total}")
        basename = util.filename_upper(util.filename_normalize(filepath))
        target = free_target(docs_dir, basename)
        if util.filename_copy(filepath, target):
            targets.append(target)
        else:
            failed.append(os.path.basename(filepath))
    return targets, failed


class MiAZImportFromZipPlugin(MiAZExtension):
    __gtype_name__ = 'MiAZImportFromZipPlugin'
    plugin = None

    def do_activate(self):
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()

        self.repository = self.app.get_service('repo')
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')

        self.workspace = self.app.get_widget('workspace')
        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect('workspace-loaded', self.startup)

    def do_deactivate(self):
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        self.plugin.set_started(False)

    def startup(self, *args):
        if not self.plugin.started():
            self.plugin.install_menu_entries({'import': self.select_zip_file})
            self.plugin.set_started(started=True)

    def select_zip_file(self, *args):
        parent = self.app.get_widget('window')
        factory = self.app.get_service('factory')
        initial_folder = Gio.File.new_for_path(factory.last_directory())
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Select a ZIP file'))
        dialog.set_initial_folder(initial_folder)
        zip_filter = Gtk.FileFilter()
        zip_filter.set_name(_('ZIP archives'))
        zip_filter.add_pattern('*.zip')
        dialog.set_default_filter(zip_filter)
        dialog.set_modal(True)
        dialog.open(parent, None, self._on_filechooser_response)

    def _on_filechooser_response(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error as err:
            self.log.debug(f"ZIP file selection cancelled or failed: {err.message}")
            return

        zip_path = file.get_path()
        self.app.get_service('factory').remember_directory(zip_path)
        try:
            documents, junk = documents_in_zip(zip_path)
        except (zipfile.BadZipFile, OSError) as error:
            self.log.error(f"Cannot read ZIP '{zip_path}': {error}")
            self.srvdlg.show_error(
                title=_('Import error'),
                body=_('<b>{name}</b> is not a ZIP file MiAZ can read.').format(
                    name=GLib.markup_escape_text(os.path.basename(zip_path))))
            return
        if not documents:
            self.srvdlg.show_info(
                title=_('Nothing to import'),
                body=_('<b>{name}</b> holds no documents.').format(
                    name=GLib.markup_escape_text(os.path.basename(zip_path))))
            return
        body = ngettext('<b>{name}</b> holds {count} document.',
                        '<b>{name}</b> holds {count} documents.',
                        len(documents)).format(
                            name=GLib.markup_escape_text(os.path.basename(zip_path)),
                            count=len(documents))
        if junk:
            body += '\n' + ngettext(
                '{count} system file, such as Thumbs.db, is left out.',
                '{count} system files, such as Thumbs.db, are left out.',
                junk).format(count=junk)
        body += '\n' + _('Documents already in the repository are skipped.')
        dialog = self.srvdlg.show_action(
            title=ngettext('Import {count} document?', 'Import {count} documents?',
                           len(documents)).format(count=len(documents)),
            body=body)
        dialog.connect('response', self._on_confirm_response, zip_path)
        self.plugin.register_widget('importfromzip-confirm', dialog)
        dialog.present(self.app.get_widget('window'))

    def _on_confirm_response(self, _dialog, response, zip_path):
        if response != 'apply':
            return
        # Suspend on the main loop before the worker starts, so there is no
        # window where the watcher is still live and reacting to the copies.
        # Local to this import: a second import started before this one ends
        # takes its own handle instead of overwriting this one.
        suspend = self.app.get_widget('workspace').suspend_updates()
        self.app.get_service('watcher').set_active(False)
        run_in_background(
            lambda: self._import_zip(zip_path),
            on_done=lambda result: self._finish_import(result, suspend),
            on_error=lambda error: self._on_import_crashed(error, suspend),
            name='importfromzip',
            label=_('Importing a ZIP file'),
            queued=True)

    def _import_zip(self, zip_path):
        """Unzip and copy the documents. Returns (targets, error message or None).

        Runs off the main loop, so it does I/O only: the signals go out in
        _finish_import. A failure part way through still returns the documents
        already copied, because those files are on disk and their
        'filename-added' has to be emitted or nothing will know about them.
        """
        extract_dir = self.util.get_temp_dir()
        copied_targets = []
        error_msg = None
        skipped = 0
        try:
            self.util.directory_create(extract_dir)
            self.util.unzip(zip_path, extract_dir)

            filepaths = []
            for root, _dirs, files in os.walk(extract_dir):
                for name in files:
                    path = os.path.join(root, name)
                    if not is_junk(os.path.relpath(path, extract_dir)):
                        filepaths.append(path)

            present = already_present(self.repository.docs, filepaths)
            skipped = len(present)
            filepaths = [path for path in filepaths if path not in present]
            copied_targets, failed = copy_into_repository(
                self.util, self.repository.docs, filepaths, self.log)
            if failed:
                error_msg = _('These documents could not be imported:\n{names}').format(
                    names='\n'.join(failed))
        except (zipfile.BadZipFile, RuntimeError) as error:
            self.log.error(f"Error importing ZIP '{zip_path}': {error}")
            error_msg = _('The ZIP file could not be unpacked. It may be damaged '
                          'or protected with a password.')
        except OSError as error:
            self.log.error(f"Error importing ZIP '{zip_path}': {error}")
            error_msg = _('The documents could not be copied: {reason}').format(
                reason=error.strerror or str(error))
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)
        return copied_targets, error_msg, skipped

    def _on_import_crashed(self, error, suspend=None):
        """The worker died before it could return anything.

        The watcher and the update gate are turned off before the thread
        starts, so something has to turn them back on. Without this the
        workspace would stop refreshing for the rest of the session.
        """
        self.log.error(f"ZIP import failed: {error}")
        self._finish_import(([], str(error)), suspend)

    def _finish_import(self, result, suspend=None):
        # Main thread: emit signals and update UI.
        targets, error_msg = result[0], result[1]
        skipped = result[2] if len(result) > 2 else 0
        watcher = self.app.get_service('watcher')
        if error_msg:
            self.srvdlg.show_error(title=_('Import error'), body=error_msg)
        for target in targets:
            self.util.emit('filename-added', target)
        watcher.set_active(True)
        # Ask while still suspended, then release: the gate turns however many
        # requests came in during the import into one refresh.
        self.app.get_widget('workspace').update()
        if suspend is not None:
            suspend.release()
        if targets or skipped:
            msg = ngettext('{count} document imported from ZIP',
                           '{count} documents imported from ZIP',
                           len(targets)).format(count=len(targets))
            if skipped:
                msg += ', ' + ngettext('{count} already there',
                                       '{count} already there',
                                       skipped).format(count=skipped)
            self.srvdlg.show_toast(msg)
