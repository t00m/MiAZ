# pylint: disable=E1101

# File: projectspage.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The Projects page of the workspace: the list and the project beside it

from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.icons import project_icon
from MiAZ.backend.projects import ARCHIVED, OPEN, STATUSES, days_until
from MiAZ.frontend.desktop.widgets import projectdialogs
from MiAZ.frontend.desktop.widgets.projectdialogs import (SOON_DAYS,
                                                          STATUS_LABELS,
                                                          due_text)
from MiAZ.frontend.desktop.widgets.projectview import MiAZProjectView

# Below this width the project takes the place of the list.
COLLAPSE_BELOW = 720

def summary(project, documents: int, to_confirm: int = 0) -> str:
    """One line on where a project stands."""
    parts = []
    if project.status != OPEN:
        parts.append(STATUS_LABELS.get(project.status, project.status))
    progress = project.progress()
    if progress.missing:
        parts.append(ngettext('{count} missing', '{count} missing',
                              progress.missing).format(count=progress.missing))
    if to_confirm:
        parts.append(ngettext('{count} to confirm', '{count} to confirm',
                              to_confirm).format(count=to_confirm))
    parts.append(ngettext('{count} document', '{count} documents',
                          documents).format(count=documents))
    for value, expected in project.due_dates()[:1]:
        parts.append(due_text(expected, days_until(value)))
    return ' · '.join(part for part in parts if part)


def order(project):
    """What needs attention first: by status, then by deadline, then title."""
    status = STATUSES.index(project.status) if project.status in STATUSES else 0
    # Waiting is still work to do, so it is not pushed under the open ones.
    due = project.due_dates()
    return (0 if status < 2 else status,
            due[0][0] if due else project.deadline or '99999999',
            project.title.casefold())


class MiAZProjectsPage(Adw.BreakpointBin):
    """Every project, with the chosen one beside the list."""

    __gtype_name__ = 'MiAZProjectsPage'

    def __init__(self, service):
        super().__init__(hexpand=True, vexpand=True)
        self.set_size_request(300, 200)
        self.service = service
        self.app = service.app
        self._key = None
        self._rows = {}
        self._rebuilding = False
        # Set while the page is off screen and something changed meanwhile.
        self._stale = True

        self.view = MiAZProjectView(service)
        self.split = Adw.NavigationSplitView()
        self.split.set_min_sidebar_width(240)
        self.split.set_max_sidebar_width(340)
        self.split.set_sidebar_width_fraction(0.32)
        self.split.set_sidebar(self._build_list())
        self.split.set_content(self.view)

        self.empty = Adw.StatusPage(
            icon_name='io.github.t00m.MiAZ-project-symbolic',
            title=_('No projects yet'),
            description=_('A project gathers the documents of one matter: a '
                          'tax return, a car, a school year. It says what you '
                          'have and what is still missing.'))
        button = Gtk.Button(label=_('New project…'), halign=Gtk.Align.CENTER)
        button.add_css_class('pill')
        button.add_css_class('suggested-action')
        button.connect('clicked', self._on_new)
        self.empty.set_child(button)

        self.stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False)
        self.stack.add_named(self.split, 'projects')
        self.stack.add_named(self.empty, 'empty')
        self.set_child(self.stack)

        narrow = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(f'max-width: {COLLAPSE_BELOW}sp'))
        narrow.add_setter(self.split, 'collapsed', True)
        self.add_breakpoint(narrow)

        service.connect('projects-changed', self._on_projects_changed)
        self.app.get_service('notes').connect('notes-changed', self._on_notes_changed)
        self.connect('map', lambda *_a: self.refresh() if self._stale else None)

    def _build_list(self):
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.listbox.add_css_class('navigation-sidebar')
        self.listbox.connect('row-selected', self._on_row_selected)
        self.listbox.connect('row-activated', self._on_row_activated)
        scroll = Gtk.ScrolledWindow(vexpand=True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(self.listbox)

        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)
        header.set_title_widget(Adw.WindowTitle(title=_('Projects')))
        button = Gtk.Button(icon_name='io.github.t00m.MiAZ-list-add-symbolic',
                            tooltip_text=_('New project…'))
        button.connect('clicked', self._on_new)
        header.pack_start(button)
        self.toggle_archived = Gtk.ToggleButton(
            icon_name='io.github.t00m.MiAZ-filetype-archive-symbolic',
            tooltip_text=_('Show archived projects'))
        self.toggle_archived.connect('toggled', lambda *_a: self.refresh())
        header.pack_end(self.toggle_archived)

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(header)
        toolbar.set_content(scroll)
        return Adw.NavigationPage(title=_('Projects'), child=toolbar)

    # Keeping up
    def _on_projects_changed(self, *_args):
        if self.get_mapped():
            self.refresh()
        else:
            self._stale = True

    def _on_notes_changed(self, *_args):
        # The list says nothing about notes, so only the project is read again.
        if self.get_mapped():
            self.view.show_project(self._key)
        else:
            self._stale = True

    def refresh(self):
        """List the projects again, keeping the one on screen."""
        self._stale = False
        projects = self.service.all()
        self.toggle_archived.set_visible(
            any(project.status == ARCHIVED for project in projects))
        shown = [project for project in projects
                 if project.status != ARCHIVED or project.key == self._key
                 or self.toggle_archived.get_active()]
        shown.sort(key=order)
        items = self.service.index.documents()

        self._rebuilding = True
        try:
            while (row := self.listbox.get_row_at_index(0)) is not None:
                self.listbox.remove(row)
            self._rows = {}
            for project in shown:
                waiting = (project.suggestions(items) if project.active else ())
                row = self._build_row(project, len(project.documents(items)),
                                      len(waiting))
                self.listbox.append(row)
                self._rows[project.key] = row
            if self._key not in self._rows:
                self._key = shown[0].key if shown else None
            if self._key is not None:
                self.listbox.select_row(self._rows[self._key])
        finally:
            self._rebuilding = False
        # Archived ones only is not "no projects yet": the toggle finds them.
        self.stack.set_visible_child_name('projects' if projects else 'empty')
        self.view.show_project(self._key)

    def _build_row(self, project, documents, to_confirm):
        row = Adw.ActionRow(title=GLib.markup_escape_text(project.title),
                            subtitle=GLib.markup_escape_text(
                                summary(project, documents, to_confirm)))
        row.set_title_lines(1)
        row.add_prefix(Gtk.Image.new_from_icon_name(project_icon(project.icon)))
        due = project.due_dates()
        days = days_until(due[0][0]) if due else None
        if days is not None and days <= SOON_DAYS:
            alarm = Gtk.Image.new_from_icon_name('io.github.t00m.MiAZ-dialog-warning-symbolic')
            alarm.set_tooltip_text(due_text(due[0][1], days))
            alarm.add_css_class('error' if days < 0 else 'warning')
            row.add_suffix(alarm)
        if project.key == self.service.active_key:
            mark = Gtk.Image.new_from_icon_name('io.github.t00m.MiAZ-document-edit-symbolic')
            mark.set_tooltip_text(_('You are working on this project'))
            mark.add_css_class('accent')
            row.add_suffix(mark)
        row.project_key = project.key
        return row

    # Choosing
    def select(self, key):
        """Show a project, archived or not."""
        if self.service.get(key) is None:
            return
        self._key = key
        self.refresh()
        self.split.set_show_content(True)

    def get_key(self):
        return self._key

    def _on_row_selected(self, _listbox, row):
        if self._rebuilding or row is None:
            return
        self._key = row.project_key
        self.view.show_project(self._key)

    def _on_row_activated(self, _listbox, _row):
        self.split.set_show_content(True)

    def _on_new(self, *_args):
        projectdialogs.ask_new(self.service, on_created=self.select)
