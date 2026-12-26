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
from gi.repository import Gtk

from MiAZ.backend.projects import ARCHIVED


class MiAZProjectTicks(Gtk.Box):
    """One row per project, ticked when the documents are in it."""

    __gtype_name__ = 'MiAZProjectTicks'

    def __init__(self, service):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                         hexpand=True, vexpand=True)
        self.service = service
        self._items = []
        # Project key to its check button, and to how it was at the start:
        # True, False, or None when only some of the documents are in it.
        self.checks = {}
        self._before = {}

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
        self.checks, self._before = {}, {}
        for project in self.service.by_category():
            count = sum(1 for item in self._items if project.includes(item))
            if project.status == ARCHIVED and not count:
                continue
            state = (True if count and count == len(self._items)
                     else None if count else False)
            self._add_row(project, state)
        self._sync_empty()

    def _sync_empty(self):
        self.empty.set_visible(not self.checks)
        self.listbox.set_visible(bool(self.checks))

    def _add_row(self, project, state):
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        check.set_active(bool(state))
        check.set_inconsistent(state is None)
        # A click on a half tick settles it.
        check.connect('toggled', lambda button: button.set_inconsistent(False))
        row = Adw.ActionRow(title=GLib.markup_escape_text(project.title),
                            subtitle=GLib.markup_escape_text(project.category))
        row.add_prefix(check)
        row.set_activatable_widget(check)
        self.listbox.append(row)
        self.checks[project.key] = check
        self._before[project.key] = state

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


class MiAZProjectTab(MiAZProjectTicks):
    """The Projects tab of the rename dialog (see the document tab contract in
    AGENTS.md). Written only once the rename went through."""

    __gtype_name__ = 'MiAZProjectTab'

    def set_document(self, doc_id):
        self.set_items([self.service.item_of(doc_id)])

    def apply(self, _old_id, new_id):
        item = self.service.index.build_item(new_id)
        return self.service.apply_ticks(self, [item])
