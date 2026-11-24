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

import os
import shutil
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin
from MiAZ.frontend.desktop.widgets import barstyle

# The plugin folder is on the import path once the plugin system loads it.
from mailout import compose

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
SIZE_KEY = 'plugin-sendmail-size-question'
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
        """Open a new message with the selected documents attached.

        The checks run in the order of the spec's A-7: a selection, every file
        still there, xdg-email on PATH, the size, and then who to send it to.
        """
        if self.actions.stop_if_no_items():
            self.log.debug('No documents selected')
            return
        items = list(self.workspace.get_selected_items())
        paths = [os.path.join(self.repository.docs, item.id) for item in items]

        missing = [item.id for item, path in zip(items, paths) if not os.path.exists(path)]
        if missing:
            self._report_missing(missing)
            return

        if shutil.which('xdg-email') is None:
            self._report_no_xdg_email()
            return

        sizes = [os.path.getsize(path) for path in paths]
        if compose.is_large(sizes):
            self._ask_about_size(items, paths, sizes)
            return
        self._choose_recipient(items, paths)

    def _ask_about_size(self, items, paths, sizes):
        size = GLib.format_size(compose.total_size(sizes))
        body = _('These documents add up to {size}. Many mail servers refuse '
                 'messages over 25 MB.').format(size=size)
        answered = []

        def on_response(dialog, response, _data=None):
            # Closing the dialog answers again, with Cancel: only the first counts.
            if answered:
                return
            answered.append(response)
            self.app.remove_widget(SIZE_KEY)
            dialog.close()
            if response == 'apply':
                self._choose_recipient(items, paths)
            else:
                self.log.debug('Sending cancelled: the attachments are large')

        dialog = self.srvdlg.show_question(title=_('Large attachments'), body=body,
                                           callback=on_response)
        dialog.set_response_label('apply', _('Send Anyway'))
        dialog.set_response_label('cancel', _('Cancel'))
        dialog.set_default_response('cancel')
        self.app.add_widget(SIZE_KEY, dialog)
        dialog.present(self.app.get_widget('window'))

    def _choose_recipient(self, items, paths):
        self._launch(items, paths, None)

    def _launch(self, items, paths, recipient):
        """Run xdg-email without waiting for it.

        xdg-email runs `thunderbird -compose` in the foreground, so when
        Thunderbird was not running yet it only returns once Thunderbird is
        closed. Waiting asynchronously keeps MiAZ usable, with no thread.
        """
        argv = compose.build_command(paths, compose.subject(items),
                                     compose.body(items), recipient)
        flags = Gio.SubprocessFlags.STDOUT_SILENCE | Gio.SubprocessFlags.STDERR_PIPE
        try:
            process = Gio.Subprocess.new(argv, flags)
        except GLib.Error as error:
            self._report_failure(error.message)
            return
        self.log.debug(f"xdg-email started with {len(paths)} attachment(s)")
        process.communicate_utf8_async(None, None, self._on_finished, len(paths))

    def _on_finished(self, process, result, count):
        try:
            _ok, _stdout, stderr = process.communicate_utf8_finish(result)
        except GLib.Error as error:
            self._report_failure(error.message)
            return
        status = process.get_exit_status() if process.get_if_exited() else -1
        if status == 0:
            self.srvdlg.show_toast(ngettext('Opened a new message with {count} document',
                                            'Opened a new message with {count} documents',
                                            count).format(count=count))
            return
        self.log.warning(f"xdg-email ended with status {status}: {(stderr or '').strip()}")
        self._report_failure(compose.exit_reason(status, stderr))

    def _report_failure(self, reason):
        self.srvdlg.show_error(title=_('The mail client did not start'),
                               body=GLib.markup_escape_text(reason))

    def _report_missing(self, missing):
        body = ngettext('This document is not in the repository any more:',
                        'These documents are not in the repository any more:',
                        len(missing))
        names = '\n'.join(GLib.markup_escape_text(name) for name in missing)
        self.srvdlg.show_error(title=_('Nothing was sent'), body=f'{body}\n\n{names}')

    def _report_no_xdg_email(self):
        """The shape of the missing tools dialog in widgets/rename.py."""
        body = _(
            'Sending by email needs the command <b>xdg-email</b>, which is not '
            'installed. The <b>xdg-utils</b> package provides it.\n\n'
            'Install it and try again:\n\n'
            '• Fedora: <tt>sudo dnf install xdg-utils</tt>\n'
            '• Debian/Ubuntu: <tt>sudo apt install xdg-utils</tt>\n'
            '• Arch: <tt>sudo pacman -S xdg-utils</tt>')
        self.srvdlg.show_error(title=_('xdg-email is not installed'), body=body)
