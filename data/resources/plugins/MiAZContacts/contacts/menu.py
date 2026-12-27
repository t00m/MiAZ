# File: menu.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The actions on a contact, shared by its card and its window

from gettext import gettext as _

from gi.repository import Gio
from gi.repository import GLib

from contacts import reach

GROUP = 'contact'


def detailed(name, value):
    return Gio.Action.print_detailed_name(f'{GROUP}.{name}', GLib.Variant('s', value))


def _plain(text):
    """A label showing an address: one underscore would mark a shortcut key."""
    return text.replace('_', '__')


def build_menu(key, contact, in_window=False):
    """The menu of one contact. What cannot work is left out. The window shows
    the details already, so there the menu only has the rest."""
    known = reach.known(contact)
    menu = Gio.Menu()

    def section(entries):
        if entries:
            part = Gio.Menu()
            for label, target in entries:
                if isinstance(target, Gio.Menu):
                    part.append_submenu(label, target)
                else:
                    part.append(label, target)
            menu.append_section(None, part)

    if known and not in_window:
        section([(_('Show details'), detailed('details', key))])
        reaching = []
        addresses = reach.emails(contact)
        if len(addresses) == 1:
            reaching.append((_('Write email'), detailed('write', addresses[0][1])))
        elif addresses:
            several = Gio.Menu()
            for person, address in addresses:
                label = f'{person}: {address}' if person else address
                several.append(_plain(label), detailed('write', address))
            reaching.append((_('Write email'), several))
        labels = {'email': _('Email'), 'phone': _('Phone'),
                  'address': _('Address'), 'iban': _('IBAN')}
        copy = Gio.Menu()
        for kind, value in reach.main_values(contact).items():
            copy.append(labels[kind], detailed('copy', value))
        copy.append(_('All details'), detailed('copy', reach.as_text(contact)))
        reaching.append((_('Copy'), copy))
        section(reaching)
    section([(_('Show documents'), detailed('documents', key))])
    changing = []
    if not in_window:
        changing.append((_('Edit…') if known else _('Add details…'),
                         detailed('edit', key)))
    if known:
        changing.append((_('Delete details…'), detailed('delete', key)))
    section(changing)
    return menu


def action_group(plugin, before_leaving=None):
    """The actions the menu and the buttons name. `before_leaving` runs before
    the documents take the place of what is on screen."""
    actions = plugin.app.get_service('actions')

    def documents(key):
        if before_leaving is not None:
            before_leaving()
        plugin.show_documents(key)

    group = Gio.SimpleActionGroup()
    for name, handler in (
            ('details', plugin.show_contact),
            ('edit', plugin.open_editor),
            ('delete', plugin.ask_delete),
            ('documents', documents),
            ('write', actions.write_email),
            ('open', actions.open_uri),
            ('copy', actions.copy_text)):
        action = Gio.SimpleAction.new(name, GLib.VariantType.new('s'))
        action.connect('activate', lambda _action, value, run: run(value.get_string()), handler)
        group.add_action(action)
    return group
