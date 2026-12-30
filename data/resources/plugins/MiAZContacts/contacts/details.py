# File: details.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: One contact to read, copy and write to

from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gtk
from gi.repository import Pango

from contacts import iban as ibanlib
from contacts import menu as menulib
from contacts import reach
from contacts.card import photo_texture


class ContactDetails:
    """A window with everything MiAZ keeps about one contact.

    Nothing is changed here: the editor is one button away, and what it saves
    shows at once.
    """

    def __init__(self, plugin, key):
        self.plugin = plugin
        self.app = plugin.app
        self.key = key
        self.dialog = None

    def present(self, parent):
        self.content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        self.content.set_margin_top(6)
        self.content.set_margin_bottom(6)
        # Room for the shadow of the lists.
        self.content.set_margin_start(3)
        self.content.set_margin_end(3)
        scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER,
                                      hexpand=True, vexpand=True, child=self.content)
        self.dialog = self.app.get_service('dialogs').show_noop(
            title=_('Contact'), widget=scrolled, width=560, height=640)
        self.dialog.insert_action_group(menulib.GROUP, menulib.action_group(
            self.plugin, before_leaving=self.close))
        self.button_edit = Gtk.Button(label=_('Edit'))
        self.button_edit.set_detailed_action_name(menulib.detailed('edit', self.key))
        self.dialog.add_header_widget(self.button_edit, start=True)
        self.button_menu = Gtk.MenuButton(icon_name='view-more-symbolic',
                                          tooltip_text=_('More actions'))
        self.dialog.add_header_widget(self.button_menu, start=False)
        self.app.add_widget('contact-details-dialog', self.dialog)
        self.refresh()
        self.dialog.present(parent)
        return self.dialog

    def close(self):
        if self.dialog is not None:
            self.dialog.force_close()

    def refresh(self):
        """Read the contact again. Its window closes once it has no details."""
        contact = self.plugin.get_store().get(self.key)
        if not reach.known(contact):
            self.close()
            return
        self.button_menu.set_menu_model(
            menulib.build_menu(self.key, contact, in_window=True))
        while (child := self.content.get_first_child()) is not None:
            self.content.remove(child)
        self.content.append(self._head(contact))
        for title, rows in self._groups(contact):
            self._add_group(title, rows)
        people = [self._person(one) for one in contact.people]
        self._add_group(_('People'), people)
        if contact.note:
            self._add_group(_('Note'), [self._row(contact.note, copy=contact.note)])

    def _add_group(self, title, rows):
        if not rows:
            return
        group = Adw.PreferencesGroup(title=title)
        for row in rows:
            group.add(row)
        self.content.append(group)

    def _head(self, contact):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        name = contact.display_name()
        avatar = Adw.Avatar(size=72, show_initials=True, text=name)
        avatar.set_custom_image(photo_texture(contact))
        box.append(avatar)
        count = len(self.plugin.documents_of(self.key))
        about = [contact.org if contact.org != name else '', contact.title]
        for text, style in (
                (name, 'title-2'),
                (' · '.join(filter(None, about)), 'body'),
                (' · '.join((self.key, ngettext(
                    '{count} document', '{count} documents',
                    count).format(count=count))), 'dim-label')):
            if text:
                label = Gtk.Label(label=text, wrap=True, selectable=True,
                                  justify=Gtk.Justification.CENTER)
                # It is there to be copied, not to stop Tab on its way.
                label.set_focusable(False)
                label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
                label.add_css_class(style)
                box.append(label)
        return box

    def _groups(self, card):
        """The groups of a contact or of a person: a title and its rows."""
        yield _('Email'), [
            self._row(one.value, one.type, copy=one.value,
                      button=(_('Write'), 'write', one.value))
            for one in card.emails if one.value]
        yield _('Phone'), [self._row(one.value, one.type, copy=one.value)
                           for one in card.phones if one.value]
        yield _('Address'), [
            self._row(', '.join(one.lines()), one.type, copy=reach.address_text(one))
            for one in card.addresses if one.lines()]
        for title, entries in ((_('Web'), card.urls), (_('Social profiles'), card.socials)):
            yield title, [
                self._row(one.value, one.type, copy=one.value,
                          button=(_('Open'), 'open', reach.web_uri(one.value)))
                for one in entries if one.value]
        yield _('Bank accounts'), [self._account(one) for one in card.accounts]

    def _person(self, person):
        name = person.person_name()
        row = Adw.ExpanderRow()
        row.set_use_markup(False)
        row.set_title(name)
        row.set_subtitle(person.title)
        for title, rows in self._groups(person):
            for one in rows:
                # No headings inside a person, so each row says what it is.
                kind = one.get_subtitle()
                one.set_subtitle(f'{title} · {kind}' if kind else title)
                row.add_row(one)
        if person.note:
            row.add_row(self._row(person.note, _('Note'), copy=person.note))
        return row

    def _account(self, account):
        about = [account.label]
        if account.holder:
            about.append(_('held by {holder}').format(holder=account.holder))
        about += [account.bank, account.bic]
        return self._row(ibanlib.display(account.iban) or _('no IBAN'),
                         ' · '.join(filter(None, about)),
                         copy=ibanlib.normalise(account.iban))

    @staticmethod
    def _row(value, about='', copy='', button=None):
        """A value in full, with what can be done with it."""
        row = Adw.ActionRow(use_markup=False)
        row.set_title(value)
        row.set_subtitle(about)
        row.set_title_lines(0)
        row.set_title_selectable(True)
        if button is not None and button[2]:
            label, action, target = button
            widget = Gtk.Button(label=label, valign=Gtk.Align.CENTER)
            widget.set_detailed_action_name(menulib.detailed(action, target))
            widget.add_css_class('flat')
            widget.update_property([Gtk.AccessibleProperty.LABEL], [f'{label}: {value}'])
            row.add_suffix(widget)
        if copy:
            widget = Gtk.Button(icon_name='edit-copy-symbolic', valign=Gtk.Align.CENTER,
                                tooltip_text=_('Copy'))
            widget.set_detailed_action_name(menulib.detailed('copy', copy))
            widget.add_css_class('flat')
            widget.update_property([Gtk.AccessibleProperty.LABEL],
                                   [_('Copy {text}').format(text=value)])
            row.add_suffix(widget)
        return row
