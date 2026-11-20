# pylint: disable=E1101

"""
# File: export2csv.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Plugin for exporting items to CSV
"""

import os
import csv
from datetime import date
from gettext import gettext as _

from gi.repository import GLib

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

def document_row(util, name):
    """One CSV row: the seven fields, a hyphen inside the concept kept whole,
    then the extension."""
    _stem, extension = util.filename_details(name)
    return list(util.get_fields(name)) + [extension]


def write_csv(filepath, header, rows):
    with open(filepath, 'w', newline='', encoding='utf-8') as csvfile:
        writer = csv.writer(csvfile)
        writer.writerow(header)
        writer.writerows(rows)


plugin_info = {
        'Module':        'export2csv',
        'Name':          'MiAZExport2CSV',
        'Loader':        'python',
        'Description':   _('Export to CSV'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2025 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-export2csv',
        'Category':      'Documents',
        'Subcategory':   'Export',
        'MenuEntries':   [
            ('export', _('Export to CSV')),
        ]
    }


class Export2CSV(MiAZExtension):
    """Export the selected documents to a CSV file.

    Adds a workspace menu entry. Each selected document becomes one CSV row,
    with the seven filename fields split into columns plus the extension.
    """
    __gtype_name__ = 'MiAZExport2CSVPlugin'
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

        ## Get services
        self.util = self.app.get_service('util')
        self.actions = self.app.get_service('actions')
        self.srvdlg = self.app.get_service('dialogs')
        self.factory = self.app.get_service('factory')

        # Connect signals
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
        """Ask where to save the selected documents as CSV, then write and open it.

        Each selected item becomes one row, with its seven filename fields
        split into columns plus the file extension. Does nothing when no items
        are selected.
        """
        if self.actions.stop_if_no_items():
            self.log.debug("No items selected")
            return
        self._rows = [document_row(self.util, item.id)
                      for item in self.workspace.get_selected_items()]
        self.factory.create_filechooser_for_saving(
            self._on_save_response, f"miaz-{date.today():%Y%m%d}.csv")

    def _on_save_response(self, dialog, result):
        try:
            gfile = dialog.save_finish(result)
        except GLib.Error as error:
            self.log.debug(f"No file was chosen: {error.message}")
            return
        self.factory.remember_directory(gfile)
        self.save(gfile.get_path())

    def save(self, filepath):
        """Write the rows prepared by export to filepath and open it."""
        header = [_('Date'), _('Country'), _('Group'), _('Send by'), _('Purpose'),
                  _('Concept'), _('Send to'), _('Extension')]
        try:
            write_csv(filepath, header, self._rows)
        except OSError as error:
            self.srvdlg.show_error(
                title=_('The CSV file could not be saved'),
                body=GLib.markup_escape_text(f'{filepath}: {error.strerror or error}'))
            return False
        self.util.filename_display(filepath)
        self.srvdlg.show_toast(_('Saved as {name}').format(name=os.path.basename(filepath)))
        return True
