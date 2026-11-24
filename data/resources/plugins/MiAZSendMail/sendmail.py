# pylint: disable=E1101

"""
# File: sendmail.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Open a new message in the desktop's mail client with the selected documents attached

MiAZ sends nothing itself. It hands the documents to xdg-email, which opens
the composer of the desktop's default mail client; the user writes and sends
the message there. What to run is decided in mailout/compose.py, which has no
GTK; this module gathers the selection and asks the questions.
"""

from gettext import gettext as _

from gi.repository import Gtk

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin
from MiAZ.frontend.desktop.widgets import barstyle

plugin_info = {
        'Module':        'sendmail',
        'Name':          'MiAZSendMail',
        'Loader':        'python',
        'Description':   _('Send documents by email'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2026 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-sendmail',
        'Category':      'Documents',
        'Subcategory':   'Export',
        'MenuEntries':   [
            ('send', _('Send by email…')),
        ]
    }

BUTTON_KEY = 'plugin-sendmail-button'
ICON_NAME = 'mail-send-symbolic'


class SendMail(MiAZExtension):
    __gtype_name__ = 'MiAZSendMailPlugin'
    plugin = None

    def do_activate(self):
        """Plugin activation"""
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()

        self.actions = self.app.get_service('actions')
        self.repository = self.app.get_service('repo')
        self.srvdlg = self.app.get_service('dialogs')

        self.button = None
        self._selection_handler = None

        self.workspace = self.app.get_widget('workspace')
        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect('workspace-loaded', self.startup)

    def do_deactivate(self):
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        if self._selection_handler is not None:
            self.workspace.disconnect(self._selection_handler)
            self._selection_handler = None
        # The plugin system takes the button out of the bar and forgets its key.
        self.button = None
        self.plugin.set_started(False)

    def startup(self, *args):
        if self.plugin.started():
            return
        self.plugin.install_menu_entries({'send': self.send})
        self.button = self._build_button()
        self.plugin.add_headerbar_widget(self.button, position='right',
                                         widget_key=BUTTON_KEY)
        self._selection_handler = self.workspace.connect(
            'workspace-view-selection-changed', self._on_selection_changed)
        self._on_selection_changed()
        self.plugin.set_started(started=True)

    def _build_button(self):
        """The Actions bar button, labelled the way that bar labels its own."""
        button = Gtk.Button()
        button.add_css_class('flat')
        style = barstyle.get_bar_style(self.app, barstyle.ACTIONS)
        barstyle.style_button(button, ICON_NAME, _('Send by email'), style)
        button.set_tooltip_text(_('Open a new message with the selected documents attached'))
        button.connect('clicked', lambda _button: self.send())
        return button

    def _on_selection_changed(self, *args):
        if self.button is not None:
            self.button.set_visible(bool(self.workspace.get_selected_items()))

    def send(self, *args):
        """Open a new message with the selected documents attached."""
        self.log.debug('Send by email is not wired yet')
