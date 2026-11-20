# pylint: disable=E1101

"""
# File: export2zip.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Plugin for exporting documents to ZIP
"""

import os
import shutil
from datetime import datetime
from gettext import gettext as _
from gettext import ngettext


from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin
from MiAZ.backend.models import Country, Date, Group
from MiAZ.backend.models import Purpose, SentBy, SentTo

plugin_info = {
        'Module':        'export2zip',
        'Name':          'MiAZExport2Zip',
        'Loader':        'python',
        'Description':   _('Compress documents into a ZIP file'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2025 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-export2zip',
        'Category':      'Documents',
        'Subcategory':   'Export',
        'MenuEntries':   [
            ('export', _('Create a ZIP file')),
        ]
    }

def archive_name(target_dir, moment):
    """A ZIP name nothing in target_dir has, such as MiAZ-20261114-153000.zip.

    No dot before the extension: util.zip cuts the name at the first one.
    """
    stem = f"MiAZ-{moment:%Y%m%d-%H%M%S}"
    name = f"{stem}.zip"
    number = 2
    while os.path.exists(os.path.join(target_dir, name)):
        name = f"{stem} ({number}).zip"
        number += 1
    return name


Field = {}
Field[Date] = 0
Field[Country] = 1
Field[Group] = 2
Field[SentBy] = 3
Field[Purpose] = 4
Field[SentTo] = 6


class Export2Zip(MiAZExtension):
    __gtype_name__ = 'MiAZExport2ZipPlugin'
    plugin = None

    def do_activate(self):
        """Plugin activation"""
        # Setup plugin
        ## Get pointer to app
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)

        ## Initialize plugin
        self.plugin.register(self, plugin_info)

        ## Get logger
        self.log = self.plugin.get_logger()

        # Get services
        self.actions = self.app.get_service('actions')
        self.factory = self.app.get_service('factory')
        self.repository = self.app.get_service('repo')
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')
        self.srvprg = self.app.get_service('progress')

        # Connect startup signals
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
            self.plugin.install_menu_entries({'export': self.export})
            self.plugin.set_started(started=True)

    def export(self, *args):
        self.items = self.workspace.get_selected_items()
        if self.actions.stop_if_no_items():
            self.log.debug("No items selected")
            return
        self.target_dir = None
        self.factory.create_filechooser_for_directories(self._on_select_folder_response)

    def _on_select_folder_response(self, dialog, result):
        """Take the target directory, then hand the work to a worker.

        Copying every selected document, compressing the lot and deleting the
        temporary tree used to happen right here, on the main loop, inside the
        file chooser's response handler. A few large scans was enough for GNOME
        to decide the window had stopped answering and put up its "not
        responding" dialog. MiAZExport2Dir already does this properly and is
        the model: the plain data is gathered here, and nothing below the
        progress dialog touches GTK.
        """
        try:
            folder = dialog.select_folder_finish(result)
        except Exception as error:
            self.log.debug(f"No directory was chosen: {error}")
            return

        self.target_dir = folder.get_path()
        self.factory.remember_directory(self.target_dir)
        if not self.target_dir or not os.path.exists(self.target_dir):
            self.srvdlg.show_error(
                title=_('Export error'),
                body=_('That directory is not there any more.'))
            return

        # Names, not workspace items: a model row belongs to the widget that
        # owns it, and the worker must not reach into one.
        names = [item.id for item in self.items]
        target_dir = self.target_dir
        self.srvprg.run(
            lambda report: self._compress_all(names, target_dir, report),
            title=_('Create a ZIP file'),
            message=ngettext('Compressing {total} document…', 'Compressing {total} documents…',
                             len(names)).format(total=len(names)),
            parent=self.app.get_widget('window'),
            on_close=lambda ok, result: self._on_export_closed(ok, target_dir),
            cancellable=True)

    def _compress_all(self, names, target_dir, report) -> str:
        """Copy, compress and tidy up. Runs in a worker thread: no GTK here.

        The archive is written straight into the chosen folder, under a name
        no earlier export has taken. Every copy is checked, so the summary
        names the documents left out, and a failure to write the archive is
        said instead of being reported as done.
        """
        staging = self.util.get_temp_dir()
        zip_name = archive_name(target_dir, datetime.now())
        self.util.directory_create(staging)
        failed = []
        try:
            cancelled = getattr(report, 'cancelled', lambda: False)
            for position, name in enumerate(names, start=1):
                if cancelled():
                    return _('Cancelled. No ZIP file was made.')
                report(_('Copying {name}').format(name=name),
                       position / len(names))
                source = os.path.join(self.repository.docs, name)
                if not self.util.filename_copy(source, staging):
                    failed.append(name)

            copied = len(names) - len(failed)
            if not copied:
                return _('No document could be copied, so no ZIP file was made.')
            report(_('Compressing…'), None)
            try:
                self.util.zip(os.path.join(target_dir, zip_name), staging)
            except OSError as error:
                self.log.error(f"Could not write {zip_name} in {target_dir}: {error}")
                return _('The ZIP file could not be written in {folder}: {reason}').format(
                    folder=target_dir, reason=error.strerror or str(error))
        finally:
            shutil.rmtree(staging, ignore_errors=True)
        summary = ngettext('{total} document compressed into {name}',
                           '{total} documents compressed into {name}',
                           copied).format(total=copied, name=zip_name)
        if failed:
            summary += '\n\n' + ngettext(
                'This document could not be copied and is not in the ZIP file:',
                'These documents could not be copied and are not in the ZIP file:',
                len(failed)) + '\n' + '\n'.join(failed)
        return summary

    def _on_export_closed(self, ok, target_dir):
        """Open the directory once the dialog is gone and the UI is usable."""
        if not ok:
            return
        self.util.directory_open(target_dir)
        self.srvdlg.show_toast(_('Check your default file browser'))

