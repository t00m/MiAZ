# pylint: disable=E1101

# File: projectticks.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Tick the projects of one or several documents

"""The same list in two places: the "Add to project…" dialog and the Projects
tab of the rename dialog. Nothing is written here; the caller asks for the
changes when the user confirms.
"""

from gettext import gettext as _

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Gtk

from MiAZ.backend.projects import ARCHIVED, BY_HAND, EXPECTED_OPEN


class MiAZProjectTicks(Gtk.Box):
    """One row per project, ticked when the documents are in it."""

    __gtype_name__ = 'MiAZProjectTicks'

    def __init__(self, service, fill_expected=False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         hexpand=True, vexpand=True)
        self.service = service
        self._fill_expected = fill_expected
        self._items = []
        # Project key to its check button, and to how it was at the start:
        # True, False, or None when only some of the documents are in it.
        self.checks = {}
        self._before = {}
        # Project key to (combo, [expected id]) for "this is the document…".
        self._fills = {}

        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class('boxed-list')
        self.empty = Gtk.Label(label=_('There are no projects yet. Name the first one below.'),
                               xalign=0.0, wrap=True)
        self.empty.add_css_class('dim-label')

        self.entry = Adw.EntryRow(title=_('New project'))
        self.entry.set_show_apply_button(True)
        self.entry.connect('apply', self._on_new_project)
        new = Gtk.ListBox()
        new.set_selection_mode(Gtk.SelectionMode.NONE)
        new.add_css_class('boxed-list')
        new.append(self.entry)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                      margin_top=6, margin_bottom=6, margin_start=6, margin_end=6)
        box.append(self.empty)
        box.append(self.listbox)
        box.append(new)
        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(box)
        self.append(scroll)

    def set_items(self, items):
        self._items = list(items)
        while (row := self.listbox.get_row_at_index(0)) is not None:
            self.listbox.remove(row)
        self.checks, self._before, self._fills = {}, {}, {}
        for project in self.service.all():
            matcher = project.matcher()
            reasons = [matcher(item) for item in self._items]
            count = sum(1 for reason in reasons if reason)
            if project.status == ARCHIVED and not count:
                continue
            state = (True if count == len(reasons) and count
                     else None if count else False)
            by_rule = count and not any(BY_HAND in reason for reason in reasons)
            self._add_row(project, state, _('By its rule') if by_rule else '')
        self._sync_empty()

    def _sync_empty(self):
        self.empty.set_visible(not self.checks)
        self.listbox.set_visible(bool(self.checks))

    def _add_row(self, project, state, subtitle=''):
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        check.set_active(bool(state))
        check.set_inconsistent(state is None)
        # A click on a half tick settles it.
        check.connect('toggled', lambda button: button.set_inconsistent(False))
        row = Adw.ActionRow(title=GLib.markup_escape_text(project.title),
                            subtitle=subtitle)
        row.add_prefix(check)
        row.set_activatable_widget(check)
        self.listbox.append(row)
        self.checks[project.key] = check
        self._before[project.key] = state
        if self._fill_expected:
            self._add_fill(project, row, check)

    def _add_fill(self, project, row, check):
        """Offer the documents this project still waits for."""
        name = self._items[0].id if self._items else ''
        waiting = [item for item in project.expected
                   if item.state == EXPECTED_OPEN or item.document == name]
        if not waiting:
            return
        labels = [_('Not an expected document')] + [item.label for item in waiting]
        combo = Gtk.DropDown.new_from_strings(labels)
        combo.set_valign(Gtk.Align.CENTER)
        combo.set_tooltip_text(_('The expected document this one is'))
        for position, item in enumerate(waiting, 1):
            if item.document == name and name:
                combo.set_selected(position)
        check.bind_property('active', combo, 'sensitive',
                            GObject.BindingFlags.SYNC_CREATE)
        row.add_suffix(combo)
        self._fills[project.key] = (combo, [None] + [item.id for item in waiting],
                                    combo.get_selected())

    def _on_new_project(self, entry):
        title = entry.get_text().strip()
        if not title:
            return
        project = self.service.store.create(title)
        if project is not None:
            self._add_row(project, False)
            self.checks[project.key].set_active(True)
            self._sync_empty()
            entry.set_text('')

    def get_changes(self):
        """(keys to add to, keys to remove from). Untouched ones are neither."""
        add, remove = [], []
        for key, check in self.checks.items():
            if check.get_inconsistent():
                continue
            if check.get_active() and self._before[key] is not True:
                add.append(key)
            elif not check.get_active() and self._before[key] is not False:
                remove.append(key)
        return add, remove

    def get_fills(self):
        """{project key: expected id} for the choices the user changed."""
        return {key: ids[combo.get_selected()]
                for key, (combo, ids, before) in self._fills.items()
                if self.checks[key].get_active()
                and combo.get_selected() != before and combo.get_selected()}


class MiAZProjectTab(MiAZProjectTicks):
    """The Projects tab of the rename dialog (see the document tab contract in
    AGENTS.md). Written only once the rename went through."""

    __gtype_name__ = 'MiAZProjectTab'

    def __init__(self, service):
        super().__init__(service, fill_expected=True)

    def set_document(self, doc_id):
        self.set_items([self.service.item_of(doc_id)])

    def apply(self, _old_id, new_id):
        item = self.service.index.build_item(new_id)
        changed = self.service.apply_ticks(self, [item])
        for key, expected in self.get_fills().items():
            changed = self.service.store.link(key, expected, new_id) or changed
        return changed
