# pylint: disable=E1101

"""
# File: scan.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Scan plugin
"""

import os
import re
import glob
import subprocess
from gettext import gettext as _

from gi.repository import Adw
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

_DESKTOP_SEARCH_PATTERNS = [
    '~/.local/share/applications/*.desktop',
    '~/.applications/*.desktop',
    '~/.local/share/flatpak/exports/share/applications/*.desktop',
    '~/.gnome/apps/*.desktop',
    '~/.kde/share/applications/*.desktop',
    '/usr/share/applications/*.desktop',
    '/usr/local/share/applications/*.desktop',
    '/var/lib/flatpak/exports/share/applications/*.desktop',
    '/var/lib/snapd/desktop/applications/*.desktop',
    '/etc/xdg/autostart/*.desktop',
    '/opt/*/share/applications/*.desktop',
]

def command_argv(command):
    """Split a scanner command the way a shell would. ValueError when it cannot."""
    try:
        ok, argv = GLib.shell_parse_argv(command)
    except GLib.Error as error:
        raise ValueError(error.message) from None
    if not ok or not argv:
        raise ValueError(_('The command is empty'))
    return argv


plugin_info = {
        'Module':        'scan',
        'Name':          'MiAZImportFromScan',
        'Loader':        'python',
        'Description':   _('Import document from scanner'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2025 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-importfromscan',
        'Category':      'Documents',
        'Subcategory':   'Import',
        'MenuEntries':   [
            ('scan', _('Scan a document')),
        ]
    }


class MiAZImportFromScanPlugin(MiAZExtension):
    __gtype_name__ = 'MiAZImportFromScanPlugin'
    plugin = None

    def do_activate(self):
        """Plugin activation"""
        # Setup plugin
        ## Get pointer to app
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)

        ## Initialize plugin
        self.plugin.register(self, plugin_info)
        # Filled by the first _search_scan_apps call, see why there.
        self._scan_apps = None

        ## Get logger
        self.log = self.plugin.get_logger()

        ## Get services
        self.factory = self.app.get_service('factory')

        # Connect signals to startup
        self.workspace = self.app.get_widget('workspace')

        # Always start, even with no scanner application found: the settings
        # group is where the user types the command for one.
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
            self.plugin.install_menu_entries({'scan': self.exec_scanner})
            self.plugin.install_settings_group(self.build_settings)
            self.plugin.set_started(started=True)

    def _get_origin(self, desktop_path):
        """Return a human-readable origin label for a .desktop file path."""
        home = os.path.expanduser('~')
        checks = [
            (os.path.join(home, '.local', 'share', 'flatpak'), _('Flatpak')),
            ('/var/lib/flatpak',                                _('Flatpak')),
            ('/var/lib/snapd',                                  _('Snap')),
            (os.path.join(home, '.kde'),                        _('KDE')),
            (os.path.join(home, '.gnome'),                      _('GNOME')),
            ('/opt' + os.sep,                                   _('Third-party')),
            ('/etc/xdg',                                        _('Autostart')),
            (os.path.join(home, '.local', 'share', 'applications'), _('User')),
            (os.path.join(home, '.applications'),               _('User')),
            ('/usr/local/share',                                _('System')),
            ('/usr/share',                                      _('System')),
        ]
        for prefix, label in checks:
            if desktop_path.startswith(prefix):
                return label
        return _('Unknown')

    def _iter_desktop_files(self):
        """Yield (path, origin) tuples for unique .desktop files across all search locations."""
        seen = set()
        for pattern in _DESKTOP_SEARCH_PATTERNS:
            for desktop_path in glob.glob(os.path.expanduser(pattern)):
                name = os.path.basename(desktop_path)
                if name not in seen:
                    seen.add(name)
                    yield desktop_path, self._get_origin(desktop_path)

    def _search_scan_app(self):
        """Return the first scanner application found, or None.

        Collects them all rather than stopping at the first. Activation walks
        the desktop files anyway to decide whether this plugin has anything to
        offer, and the settings group needs the full list; doing it once here
        means the Settings tab does not repeat a fifth of a second of
        filesystem work the moment it is opened.
        """
        scanapps = self._search_scan_apps()
        if not scanapps:
            return None
        appinfo, _origin = scanapps[0]
        return appinfo

    def _search_scan_apps(self):
        """Return (appinfo, origin) pairs for all scanner applications found on the system.

        Answered from memory after the first call. Walking every .desktop file
        on the system and building a Gio.DesktopAppInfo for each takes about a
        fifth of a second, which is most of what the Settings tab costs to
        open, and the set of installed applications does not change while a
        dialog is on screen. A plugin reload builds a fresh instance and so
        starts over.
        """
        if self._scan_apps is not None:
            return self._scan_apps
        scanapps = []
        try:
            for desktop_path, origin in self._iter_desktop_files():
                desktop_name = os.path.basename(desktop_path)
                try:
                    appinfo = Gio.DesktopAppInfo.new_from_filename(desktop_path)
                    if appinfo is None:
                        continue
                    categories = appinfo.get_categories()
                    if categories is not None:
                        if re.search('scan', categories, re.IGNORECASE):
                            scanapps.append((appinfo, origin))
                except TypeError as error:
                    self.log.debug(f"Skipping desktop entry '{desktop_name}': {error}")
        except AttributeError as error:
            self.log.error(f"Could not search scanner apps: {error}")
            # Not remembered: the walk failed rather than found nothing, and
            # the next caller deserves a fresh attempt.
            return scanapps
        self._scan_apps = scanapps
        return scanapps

    def exec_scanner(self, *args):
        """Launch the chosen scanner application or command, and say so when it fails."""
        saved_app = self.plugin.get_config_key('scanner_app')
        if not saved_app:
            scanapp = self._search_scan_app()
            if scanapp is None:
                self._show_launch_error(
                    _('No scanner application is set'),
                    _('MiAZ found no scanning application. Type the command '
                      'that starts yours in the plugin settings.'))
                return False
            saved_app = scanapp.get_id()

        if saved_app.endswith('.desktop'):
            try:
                appinfo = Gio.DesktopAppInfo.new(saved_app)
            except TypeError:
                appinfo = None
            if appinfo is None:
                self._show_launch_error(
                    _('The scanner application is not installed'),
                    _('<b>{name}</b> was not found. Choose another one in the '
                      'plugin settings.').format(
                          name=GLib.markup_escape_text(saved_app)))
                return False
            try:
                appinfo.launch([], None)
                return True
            except GLib.Error as error:
                self._show_launch_error(
                    _('The scanner application did not start'),
                    GLib.markup_escape_text(f'{saved_app}: {error.message}'))
                return False

        try:
            argv = command_argv(saved_app)
            subprocess.Popen(argv)
            return True
        except (ValueError, OSError) as error:
            self.log.error(f"Failed to launch scanner '{saved_app}': {error}")
            self._show_launch_error(
                _('The scanner command did not start'),
                GLib.markup_escape_text(f'{saved_app}: {error}'))
            return False

    def _show_launch_error(self, title, body):
        srvdlg = self.app.get_service('dialogs')
        dialog = srvdlg.show_error(title=title, body=body)
        if dialog is None:
            return
        dialog.add_response('settings', _('Open Settings'))
        dialog.connect('response', self._on_launch_error_response)
        self.plugin.register_widget('importfromscan-error', dialog)

    def _on_launch_error_response(self, _dialog, response):
        if response == 'settings':
            self.app.get_service('actions').show_repository_settings(page='settings')

    def build_settings(self):
        """Return the scanner settings as a group, for the Repository Settings tab."""
        group = Adw.PreferencesGroup(title=_('Scanner application'))
        scan_apps = self._search_scan_apps()
        saved_app = self.plugin.get_config_key('scanner_app') or ''
        app_ids = [app.get_id() for app, _origin in scan_apps]
        app_names = [f"{app.get_display_name()} ({origin})"
                     for app, origin in scan_apps]
        other = len(app_ids)

        string_list = Gtk.StringList()
        for name in app_names:
            string_list.append(name)
        string_list.append(_('Other command'))

        combo = Adw.ComboRow(title=_('Application'))
        combo.set_subtitle(_('Scanner application to launch'))
        combo.set_model(string_list)

        entry_row = Adw.EntryRow(title=_('Scanner command'))
        entry_row.set_show_apply_button(True)
        if saved_app and saved_app not in app_ids:
            entry_row.set_text(saved_app)

        if saved_app in app_ids:
            combo.set_selected(app_ids.index(saved_app))
        elif saved_app or not app_ids:
            combo.set_selected(other)
        else:
            combo.set_selected(0)
        entry_row.set_visible(combo.get_selected() == other)

        def _on_combo_changed(row, _gparam):
            pos = row.get_selected()
            entry_row.set_visible(pos == other)
            if 0 <= pos < other:
                self.plugin.set_config_key('scanner_app', app_ids[pos])
                self.log.debug(f"Scanner app set to: {app_ids[pos]}")

        def _on_entry_apply(row):
            cmd = row.get_text().strip()
            if not cmd:
                return
            try:
                command_argv(cmd)
            except ValueError as error:
                row.add_css_class('error')
                row.set_tooltip_text(str(error))
                return
            row.remove_css_class('error')
            row.set_tooltip_text(None)
            self.plugin.set_config_key('scanner_app', cmd)
            self.log.debug(f"Scanner command set to: {cmd}")

        combo.connect('notify::selected', _on_combo_changed)
        entry_row.connect('apply', _on_entry_apply)
        group.add(combo)
        group.add(entry_row)
        if not app_ids:
            group.set_description(_('No scanner application was found. Type '
                                    'the command that starts yours.'))
        self.plugin.register_widget('importfromscan-settings-combo', combo)
        self.plugin.register_widget('importfromscan-settings-command', entry_row)
        return group
