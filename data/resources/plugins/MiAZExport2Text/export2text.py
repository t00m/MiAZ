# pylint: disable=E1101

"""
# File: export2text.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Plugin for exporting items filenames to plain text
"""

import os
from datetime import date
from gettext import gettext as _

from gi.repository import GLib

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
        'Module':        'export2text',
        'Name':          'MiAZExport2Text',
        'Loader':        'python',
        'Description':   _('Export to text editor'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2025 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-export2text',
        'Category':      'Documents',
        'Subcategory':   'Export',
        'MenuEntries':   [
            ('export', _('Export to text editor')),
        ]
    }


class Export2Text(MiAZExtension):
    """Export the selected document filenames to a plain text file.

    Adds a workspace menu entry. Writes one filename per line and opens the
    file with the default text editor.
    """
    __gtype_name__ = 'MiAZExport2TextPlugin'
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
        self.srvdlg = self.app.get_service('dialogs')
        self.factory = self.app.get_service('factory')
        self.util = self.app.get_service('util')

        # Connect signals to startup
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
        """Ask where to save the selected document names, then write and open the file.

        One filename per line. Does nothing when no items are selected.
        """
        if self.actions.stop_if_no_items():
            self.log.debug("No items selected")
            return
        self._text = ''.join(f"{item.id}\n" for item in self.workspace.get_selected_items())
        self.factory.create_filechooser_for_saving(
            self._on_save_response, f"miaz-{date.today():%Y%m%d}.txt")

    def _on_save_response(self, dialog, result):
        try:
            gfile = dialog.save_finish(result)
        except GLib.Error as error:
            self.log.debug(f"No file was chosen: {error.message}")
            return
        self.factory.remember_directory(gfile)
        self.save(gfile.get_path())

    def save(self, filepath):
        """Write the names prepared by export to filepath and open it."""
        try:
            with open(filepath, 'w', encoding='utf-8') as target:
                target.write(self._text)
        except OSError as error:
            self.srvdlg.show_error(
                title=_('The text file could not be saved'),
                body=GLib.markup_escape_text(f'{filepath}: {error.strerror or error}'))
            return False
        self.util.filename_display(filepath)
        self.srvdlg.show_toast(_('Saved as {name}').format(name=os.path.basename(filepath)))
        return True
