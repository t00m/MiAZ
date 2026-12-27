# pylint: disable=E1101

"""
# File: contactbook.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Keep the details of senders and recipients
"""

import os
import sys
from gettext import gettext as _
from gettext import ngettext

from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
    'Module':        'contactbook',
    'Name':          'MiAZContacts',
    'Loader':        'python',
    'Description':   _('Keep the details of senders and recipients'),
    'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
    'Copyright':     'Copyright © 2026 Tomás Vírseda',
    'Website':       'http://github.com/t00m/MiAZ',
    'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-contacts',
    'Category':      'Documents',
    'Subcategory':   'Contacts',
    'MenuEntries':   [
        ('manage', _('Keep the details of senders and recipients')),
    ]
}

# The view this plugin registers on the documents toolbar.
VIEW_NAME = 'contacts'
VIEW_ICON = 'system-users-symbolic'


class Contacts(MiAZExtension):
    """The people and organisations the documents name.

    Every document says who sent it and who received it. This gives those
    codes a record: names, addresses, phones, emails, web, social profiles
    and bank accounts, kept as vCard so they can leave as easily as they
    arrived.
    """
    __gtype_name__ = 'MiAZContactsPlugin'
    plugin = None

    def do_activate(self):
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')
        self.repository = self.app.get_service('repo')
        self._store = None
        self._view = None
        self._details = None

        source_dir = os.path.dirname(os.path.abspath(__file__))
        if source_dir not in sys.path:
            sys.path.insert(0, source_dir)

        self.workspace = self.app.get_widget('workspace')
        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect('workspace-loaded',
                                                           self.startup)

    def do_deactivate(self):
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        if self._details is not None:
            self._details.close()
        self.plugin.set_started(False)

    def startup(self, *args):
        if self.plugin.started():
            return
        self.plugin.install_menu_entries({'manage': self.open_manager})
        self._add_view()
        self.plugin.set_started(started=True)

    def _add_view(self):
        """Put the Contacts view beside the other views of the documents."""
        from contacts.cardview import MiAZContactsView
        self._view = MiAZContactsView(self.app, self)
        self.app.add_widget('workspace-contacts', self._view)
        button = Gtk.Button()
        button.set_tooltip_text(_('Add, import, export and delete contacts'))
        button.connect('clicked', self.open_manager)
        self.app.add_widget('contacts-button-manage', button)
        self.plugin.add_workspace_view(
            self._view, VIEW_NAME, VIEW_ICON, _('Contacts'),
            control=(button, 'io.github.t00m.MiAZ-list-edit-symbolic', _('Manage contacts…')))

    def get_store(self):
        """The contact store of the open repository, built on first use."""
        if self._store is None:
            from contacts.store import ContactStore
            self._store = ContactStore(self.plugin.get_data_dir(), self.log)
        return self._store

    def make_manager(self):
        """A manager over this repository's store."""
        from contacts.manager import ContactManager
        return ContactManager(self.app, self)

    def open_manager(self, *args):
        """Open the list of every contact in this repository."""
        self.make_manager().present(self.app.get_dialog_parent())

    def refresh_view(self):
        """Redraw the cards after the contacts changed, and the project page."""
        self.get_store().load(force=True)
        if self._view is not None:
            self._view.refresh()
        if self._details is not None:
            self._details.refresh()
        projects = self.app.get_service('projects')
        if projects is not None:
            projects.details_changed()

    def contacts_of(self, items):
        """A Summary of each sender and recipient of these documents. The
        project page shows them."""
        from contacts.parties import summaries
        return summaries(items, self.app.get_service('index').documents(),
                         self.get_store().get)

    def make_editor(self):
        """A fresh editor over this repository's store."""
        from contacts.editor import ContactEditor
        return ContactEditor(self.app, self.get_store())

    def documents_of(self, key):
        """Every document of the repository this contact sent or received."""
        from contacts.parties import documents_for
        return documents_for(key, self.app.get_service('index').documents())

    def describe(self, key):
        """What the documents call this key, or the key."""
        for item in self.app.get_service('index').documents():
            if item.sentby_id == key:
                return item.sentby_dsc or key
            if item.sentto_id == key:
                return item.sentto_dsc or key
        return key

    def name_of(self, key):
        contact = self.get_store().get(key)
        return (contact and (contact.fn or contact.org)) or self.describe(key)

    def show_contact(self, key):
        """The details of a contact, or the editor when there are none yet."""
        from contacts.details import ContactDetails
        from contacts.reach import known
        if not known(self.get_store().get(key)):
            self.open_editor(key)
            return
        if self._details is not None:
            self._details.close()
        details = ContactDetails(self, key)
        self._details = details

        def closed(*_args):
            if self._details is details:
                self._details = None
        details.present(self.app.get_dialog_parent()).connect('closed', closed)

    def show_documents(self, key):
        """Every document of a contact, whatever the filters were showing."""
        self.workspace.show_stack_page('workspace-default')
        self.workspace.show_documents(
            self.documents_of(key),
            label=_('Documents of {name}').format(name=self.name_of(key)))

    def ask_delete(self, key, on_deleted=None):
        """Ask first, and say what deleting does not do."""
        store = self.get_store()
        contact = store.get(key)
        if contact is None:
            return

        def responded(_dialog, response, _data):
            if response != 'apply':
                return
            store.delete(key)
            self.refresh_view()
            if on_deleted is not None:
                on_deleted()
        body = _('The details of {name} are deleted. {key} stays in the '
                 'vocabulary, because documents are filed under it.').format(
                     name=GLib.markup_escape_text(contact.display_name()), key=key)
        if contact.people:
            count = len(contact.people)
            body += ' ' + ngettext('Its {count} person is deleted too.',
                                   'Its {count} people are deleted too.',
                                   count).format(count=count)
        self.srvdlg.show_confirmation(
            title=_('Delete these details?'), body=body,
            callback=responded).present(self.app.get_dialog_parent())

    def open_editor(self, key, description=''):
        """Edit one contact, and redraw the cards once it is saved."""
        description = description or self.describe(key)
        window = self.app.get_dialog_parent()
        editor = self.make_editor()
        editor.present(window, key, description, on_saved=self._on_saved)

    def _on_saved(self, contact):
        self.refresh_view()
        self.srvdlg.show_toast(
            _('Saved {name}').format(name=contact.display_name()))
