# pylint: disable=E1101
# File: importfromzip.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Plugin for importing documents from a ZIP file

import os
import shutil
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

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
        dirpath = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS)
        initial_folder = Gio.File.new_for_path(dirpath)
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
        try:
            self.util.directory_create(extract_dir)
            self.util.unzip(zip_path, extract_dir)

            filepaths = []
            for root, _dirs, files in os.walk(extract_dir):
                for name in files:
                    if not name.startswith('.'):
                        filepaths.append(os.path.join(root, name))

            copied_targets, failed = copy_into_repository(
                self.util, self.repository.docs, filepaths, self.log)
            if failed:
                error_msg = _('These documents could not be imported:\n{names}').format(
                    names='\n'.join(failed))
        except Exception as error:
            self.log.error(f"Error importing ZIP '{zip_path}': {error}")
            error_msg = str(error)
        finally:
            shutil.rmtree(extract_dir, ignore_errors=True)
        return copied_targets, error_msg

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
        targets, error_msg = result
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
        if targets:
            msg = ngettext('{count} document imported from ZIP',
                           '{count} documents imported from ZIP',
                           len(targets)).format(count=len(targets))
            self.srvdlg.show_toast(msg)
