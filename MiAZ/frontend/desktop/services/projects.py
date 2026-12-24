# File: projects.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Projects, as the window sees them

"""Projects in the desktop: the page, the sidebar filter, the menu entries,
the tab of the rename dialog and "work on this project".

What a project is, and which documents are in it, is in backend/projects.py,
which the command line uses too. MiAZRepository owns the store, so this
service asks for it every time instead of keeping one.
"""

import os
from datetime import datetime
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Gio
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.models import Project
from MiAZ.backend.projects import (ARCHIVED, BY_RULE, NO_PROJECT, OPEN,
                                   WAITING, TemplateStore, days_until)
from MiAZ.frontend.desktop.widgets.projectdialogs import SOON_DAYS
from MiAZ.frontend.desktop.widgets.projectspage import MiAZProjectsPage
from MiAZ.frontend.desktop.widgets.projectticks import (MiAZProjectTab,
                                                        MiAZProjectTicks)

PAGE = 'projects'
PAGE_ICON = 'io.github.t00m.MiAZ-project-symbolic'
FILTER = 'projects'
ANY = 'Any'
COLUMN = 'projects'

# Documents arrive in bursts. One message says what a burst may have brought.
ARRIVAL_DELAY_MS = 500
# Dates get nearer with nothing else happening.
CLOCK_SECONDS = 600


class MiAZProjects(GObject.GObject):
    """The projects of the open repository."""

    __gtype_name__ = 'MiAZProjects'
    __gsignals__ = {
        # Something about a project changed, or which one is being worked on.
        'projects-changed': (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    MENU_ENTRIES = (
        ('projects-assign', _('Add to project…')),
        ('projects-unassign', _('Remove from all projects…')),
        ('projects-manage', _('Manage projects')),
    )

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.log = MiAZLog('MiAZ.Projects.Desktop')
        self.util = app.get_service('util')
        self.repository = app.get_service('repo')
        self.index = app.get_service('index')
        self.factory = app.get_service('factory')
        self.srvdlg = app.get_service('dialogs')
        self.workspace = None
        self.page = None
        self._stack_page = None
        self.dropdown = None
        # The project being worked on: documents added join it.
        self.active_key = None
        self._templates = None
        self._filter_cache = (None, None)
        self._populating = False
        # {name: ids of the expected documents its earlier name fitted}
        self._arrived = {}
        self._arrival_id = None
        self._today = datetime.now().date()
        self._column = None
        # What the column reads: (store state, matchers, {document: text})
        self._column_cache = (None, (), {})

        app.get_service('document-tabs').register(
            owner='core', name='projects', title=_('Projects'),
            factory=lambda _app: MiAZProjectTab(self), icon_name=PAGE_ICON)
        self.repository.connect('repository-switched', self._on_repository_switched)
        self.util.connect('filename-added', self._on_filename_added)
        self.util.connect('filename-renamed', self._on_filename_renamed)
        self.index.connect('index-loaded', self._on_index_loaded)
        self.index.connect('index-changed', self._on_index_changed)
        app.connect('application-started', self._bind_workspace)

    # Data
    @property
    def store(self):
        return self.repository.projects

    @property
    def templates(self):
        if self._templates is None:
            self._templates = TemplateStore(self.app.get_env()['LPATH']['ETC'])
        return self._templates

    def get(self, key):
        return self.store.get(key) if self.store is not None and key else None

    def all(self, archived=True):
        return self.store.all(archived) if self.store is not None else []

    def item_of(self, name):
        """The document of this name as the index has it, or read from it."""
        return self.index.document(name) or self.index.build_item(name)

    def documents(self, project):
        return project.documents(self.index.documents())

    # Following the repository
    def _on_repository_switched(self, *_args):
        self.active_key = None
        self._arrived.clear()
        if self.store is not None:
            self.store.on_changed = self._on_store_changed
        self._on_store_changed()

    def _on_store_changed(self):
        self._filter_cache = (None, None)
        if self.active_key is not None and self.get(self.active_key) is None:
            self.active_key = None
        self._populate_dropdown()
        self._update_banner()
        self._update_badge()
        self.emit('projects-changed')
        if self.workspace is not None:
            if self._selected_key() is not None:
                self.workspace.filters_changed()
            if self._column.get_visible():
                self._column.get_sorter().changed(Gtk.SorterChange.DIFFERENT)
                self.workspace.refresh_rows()

    def _on_index_loaded(self, *_args):
        # A full scan is also what follows an undo or a sync, and both can
        # bring other project files along.
        if self.store is not None and not self.store.reload_if_changed():
            self._on_index_changed()

    def _on_index_changed(self, *_args):
        self._update_banner()
        self.emit('projects-changed')

    def _on_filename_added(self, _util, path):
        name = os.path.basename(path)
        project = self.get(self.active_key)
        if project is not None:
            self.store.add(project.key, [name])
        self._say_joined(name)
        self._note_arrival(name)

    def _on_filename_renamed(self, _util, source, target):
        name, before = os.path.basename(target), os.path.basename(source)
        self._say_joined(name, before)
        # One already announced is not news under a better name.
        seen = self._arrived.pop(before, None)
        self._note_arrival(name, self._fits(before) if seen is None else seen)

    # Expected documents that may have arrived
    def _fits(self, name) -> dict:
        """{(project key, expected id): expected} this document may be."""
        item = self.index.build_item(name)
        return {(project.key, expected.id): expected
                for project in self.all() if project.active
                for expected in project.fits(item)}

    def _note_arrival(self, name, seen=()):
        self._arrived[name] = seen
        if self._arrival_id is None:
            self._arrival_id = GLib.timeout_add(ARRIVAL_DELAY_MS, self._say_arrived)

    def _say_arrived(self):
        self._arrival_id = None
        arrived, self._arrived = self._arrived, {}
        found = {}
        for name, seen in arrived.items():
            found.update((key, expected) for key, expected in self._fits(name).items()
                         if key not in seen)
        if not found:
            return GLib.SOURCE_REMOVE
        (key, _expected_id), expected = next(iter(found.items()))
        if len(found) == 1:
            text = _('“{label}” of {project} may have arrived').format(
                label=expected.label, project=self.get(key).title)
        else:
            text = ngettext('{count} document you expect may have arrived',
                            '{count} documents you expect may have arrived',
                            len(found)).format(count=len(found))
        self.srvdlg.show_toast(text, timeout=8, button_label=_('Show'),
                               on_button=lambda: self.show_page(key=key))
        return GLib.SOURCE_REMOVE

    # Dates to meet
    def due_dates(self):
        """[(YYYYMMDD, project, expected document or None for the deadline)]
        of every project with work to do, the nearest first."""
        return sorted(((value, project, expected) for project in self.all()
                       for value, expected in project.due_dates()),
                      key=lambda due: due[0])

    def _update_badge(self):
        """Say on the Projects button how many projects need attention."""
        if self._stack_page is None:
            return
        nearest = [days_until(project.due_dates()[0][0])
                   for project in self.all() if project.due_dates()]
        self._stack_page.set_badge_number(
            sum(1 for days in nearest if days <= SOON_DAYS))
        self._stack_page.set_needs_attention(any(days < 0 for days in nearest))

    def _on_clock(self):
        today = datetime.now().date()
        if today != self._today:
            self._today = today
            self._update_badge()
            self.emit('projects-changed')
        return GLib.SOURCE_CONTINUE

    # The column of the document table
    def _install_column(self):
        """Projects in the table, for who asks for it in the column chooser."""
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', lambda _factory, cell: cell.set_child(
            Gtk.Label(xalign=0.0, ellipsize=Pango.EllipsizeMode.END)))
        factory.connect('bind', self._on_cell_bind)
        column = Gtk.ColumnViewColumn.new(_('Projects'), factory)
        column.set_resizable(True)
        column.set_fixed_width(160)
        column.set_visible(False)
        column.set_sorter(Gtk.CustomSorter.new(self._compare_projects))
        self.workspace.add_column(COLUMN, _('Projects'), column)
        self._column = column

    def _projects_text(self, item) -> str:
        if self.store is None:
            return ''
        # Rows on screen are many and projects change seldom.
        state = (self.store, self.store.revision)
        if self._column_cache[0] != state:
            self._column_cache = (state, [
                (project.title, project.matcher())
                for project in self.all(archived=False)], {})
        _state, matchers, texts = self._column_cache
        if item.id not in texts:
            texts[item.id] = ', '.join(title for title, reasons in matchers
                                       if reasons(item))
        return texts[item.id]

    def _on_cell_bind(self, _factory, cell):
        item = cell.get_item()
        text = self._projects_text(item) if item is not None else ''
        cell.get_child().set_text(text)
        cell.get_child().set_tooltip_text(text or None)

    def _compare_projects(self, first, second, _data=None):
        one, other = (self._projects_text(item).casefold()
                      for item in (first, second))
        return (one > other) - (one < other)

    def _say_joined(self, name, before=None):
        """Tell the user a rule took a document, since nobody put it there."""
        def by_rule(document):
            item = self.index.build_item(document)
            return [project for project in self.all()
                    if project.status in (OPEN, WAITING)
                    and BY_RULE in project.reasons(item)]
        joined = by_rule(name)
        if before is not None and joined:
            earlier = {project.key for project in by_rule(before)}
            joined = [found for found in joined if found.key not in earlier]
        if joined:
            self.srvdlg.show_toast(_('In project {projects} now, by its rule').format(
                projects=', '.join(project.title for project in joined)))

    # The window
    def menu(self):
        """The Projects submenu of the document menu, built once: that menu is
        made again whenever a plugin comes or goes."""
        callbacks = {'projects-assign': self.choose_for_selection,
                     'projects-unassign': self.remove_selection,
                     'projects-manage': self.show_page}
        shortcuts = self.app.get_service('shortcuts')
        menu = Gio.Menu.new()
        for name, label in self.MENU_ENTRIES:
            menuitem = self.app.get_widget(f'menuitem-{name}')
            if menuitem is None:
                menuitem = self.factory.create_menuitem(
                    name, label, callbacks[name], None,
                    shortcuts.accelerators_for(name))
                self.app.add_widget(f'menuitem-{name}', menuitem)
            menu.append_item(menuitem)
        return menu

    def _bind_workspace(self, *_args):
        workspace = self.app.get_widget('workspace')
        if self.workspace is not None or workspace is None:
            return
        self.workspace = workspace
        self.page = MiAZProjectsPage(self)
        self.app.add_widget('workspace-projects', self.page)
        self._stack_page = workspace.add_stack_page(
            self.page, PAGE, _('Projects'), PAGE_ICON)
        self._install_column()
        self._setup_dropdown()
        workspace.register_filter_view(FILTER, self._matches_filter)
        workspace.register_query_hook(FILTER, self._adjust_query)
        self.banner = self.app.get_widget('workspace-project-banner')
        self.banner.connect('button-clicked', lambda *_a: self.stop_working())
        self._update_banner()
        self._update_badge()
        GLib.timeout_add_seconds(CLOCK_SECONDS, self._on_clock)

    def show_page(self, *_args, key=None):
        if self.workspace is None:
            return
        self.workspace.show_stack_page(PAGE)
        if key is not None:
            self.page.select(key)

    # The sidebar filter
    def _setup_dropdown(self):
        dropdown = self.factory.create_dropdown_generic(item_type=Project)
        dropdown.set_size_request(190, -1)
        dropdown.miaz_filter_title = _('Project')
        self.app.get_widget('sidebar-dropdown-size-group').add_widget(dropdown)
        # The list the workspace reads for chips, highlight and Clear.
        self.app.get_widget('plugin-dropdowns').append(dropdown)
        self.app.get_widget('sidebar-core-section').prepend(dropdown)
        self.app.add_widget('sidebar-dropdown-project', dropdown)
        self.dropdown = dropdown
        self._populate_dropdown()
        dropdown.connect('notify::selected-item', self._on_dropdown_changed)

    def _on_dropdown_changed(self, *_args):
        if not self._populating:
            self.workspace.filters_changed()

    def _populate_dropdown(self):
        if self.dropdown is None:
            return
        selected = self._selected_key()
        items = [Project(id=ANY, title=_('Any project')),
                 Project(id=NO_PROJECT, title=_('No project'))]
        items += [Project(id=project.key, title=project.title)
                  for project in self.all()
                  if project.status != ARCHIVED or project.key == selected]
        self._populating = True
        try:
            model = self.dropdown.get_model().get_model().get_model()
            model.splice(0, model.get_n_items(), items)
            self._select_in_dropdown(selected)
        finally:
            self._populating = False

    def _select_in_dropdown(self, key):
        model = self.dropdown.get_model()
        for position in range(model.get_n_items()):
            if model.get_item(position).id == (key or ANY):
                self.dropdown.set_selected(position)
                return True
        self.dropdown.set_selected(0)
        return False

    def _selected_key(self):
        """The filter: a project key, NO_PROJECT, or None for any."""
        item = self.dropdown.get_selected_item() if self.dropdown is not None else None
        return None if item is None or item.id == ANY else item.id

    def _adjust_query(self, query):
        """A project is shown whole, whatever its documents' dates or values."""
        if self._selected_key() not in (None, NO_PROJECT):
            query.ignore_date = True
            query.ignore_active = True

    def _matches_filter(self, item, _model):
        key = self._selected_key()
        if key is None or self.store is None:
            return True
        state = (key, self.store.revision)
        if self._filter_cache[0] != state:
            if key == NO_PROJECT:
                matchers = [project.matcher() for project in self.all()]

                def keep(document):
                    return not any(reasons(document) for reasons in matchers)
            else:
                project = self.get(key)
                keep = project.matcher() if project is not None else (lambda _d: False)
            self._filter_cache = (state, keep)
        return bool(self._filter_cache[1](item))

    def show_documents_of(self, key):
        """The Documents page with this project's documents and no others."""
        self.workspace.show_stack_page('workspace-default')
        self.workspace.clear_filters()
        project = self.get(key)
        if project is None:
            return
        if not self._select_in_dropdown(key):
            # An archived project is not in the list until it is asked for.
            model = self.dropdown.get_model().get_model().get_model()
            model.append(Project(id=key, title=project.title))
            self._select_in_dropdown(key)

    # Working on a project
    def work_on(self, key):
        """Show a project and put in it every document added from now on."""
        if self.get(key) is None:
            return
        self.active_key = key
        self._update_banner()
        self.emit('projects-changed')
        self.show_documents_of(key)

    def stop_working(self):
        key, self.active_key = self.active_key, None
        self._update_banner()
        self.emit('projects-changed')
        if self._selected_key() == key:
            self.dropdown.set_selected(0)

    def _update_banner(self):
        banner = self.app.get_widget('workspace-project-banner')
        if banner is None:
            return
        project = self.get(self.active_key)
        if project is not None:
            text = _('Working on {project}. Documents you add join it.').format(
                project=project.title)
            missing = project.progress().missing
            if missing:
                text += ' ' + ngettext('{count} document is missing.',
                                       '{count} documents are missing.',
                                       missing).format(count=missing)
            banner.set_title(GLib.markup_escape_text(text))
        banner.set_revealed(project is not None)

    # The selection
    def choose_for_selection(self, *_args):
        """Tick the projects of the selected documents."""
        items = list(self.workspace.get_selected_items()) if self.workspace else []
        if not items:
            self.srvdlg.show_error(
                title=_('No document selected'),
                body=_('Select one or more documents first.'))
            return
        ticks = MiAZProjectTicks(self)
        ticks.set_items(items)
        dialog = self.srvdlg.show_action(
            title=ngettext('Projects of {count} document',
                           'Projects of {count} documents',
                           len(items)).format(count=len(items)),
            widget=ticks, width=460, height=480)
        dialog.set_response_label('apply', _('Save'))
        self.app.add_widget('projects-assign-dialog', dialog)
        self.app.add_widget('projects-assign-ticks', ticks)

        def on_response(_dialog, response):
            if response == 'apply':
                self.apply_ticks(ticks, items)
        dialog.connect('response', on_response)
        dialog.present(self.app.get_dialog_parent())

    def apply_ticks(self, ticks, items):
        """Write what the user ticked and unticked, and say it."""
        add, remove = ticks.get_changes()
        lines = []
        for key in add:
            self.store.add(key, [item.id for item in items])
            lines.append(_('Added to {project}').format(project=self.get(key).title))
        for key in remove:
            self.store.remove(key, items)
            lines.append(_('Removed from {project}').format(
                project=self.get(key).title))
        if lines:
            self.srvdlg.show_toast('. '.join(lines))
        return bool(lines)

    def remove_selection(self, *_args):
        """Ask, then take the selection out of every project it is in."""
        items = list(self.workspace.get_selected_items()) if self.workspace else []
        if not items:
            return
        projects = [project for project in self.all()
                    if any(project.includes(item) for item in items)]
        count = len(items)
        if not projects:
            self.srvdlg.show_toast(ngettext(
                'The document belongs to no project',
                'These {count} documents belong to no project',
                count).format(count=count))
            return
        names = '\n'.join(GLib.markup_escape_text(project.title)
                          for project in projects)
        dialog = self.srvdlg.show_confirmation(
            title=ngettext('Remove {count} document from all its projects?',
                           'Remove {count} documents from all their projects?',
                           count).format(count=count),
            body=ngettext('Project affected:\n\n{names}',
                          'Projects affected:\n\n{names}',
                          len(projects)).format(names=names),
            confirm_label=_('Remove'))

        def on_response(_dialog, response):
            if response != 'apply':
                return
            for project in projects:
                self.store.remove(project.key, items)
            self.srvdlg.show_toast(ngettext(
                '{count} document removed from {projects}',
                '{count} documents removed from {projects}', count).format(
                    count=count,
                    projects=', '.join(project.title for project in projects)))
        dialog.connect('response', on_response)
        self.app.add_widget('projects-unassign-dialog', dialog)
        dialog.present(self.app.get_dialog_parent())

    # Notes
    def notes(self, project):
        """The notes on a project, and those on its documents: two lists."""
        return self.app.get_service('notes').notes_of_project(
            project, self.documents(project))

    # Money, when MiAZOikos is on
    def totals(self, items):
        """[(currency, income, expense, net)] as text, or [] without Oikos."""
        system = self.app.get_service('plugin-system')
        plugin = system.get_extension('miazoikos') if system is not None else None
        read = getattr(plugin, 'totals_of', None)
        if read is None:
            return []
        try:
            return read([item.id for item in items])
        except Exception as error:
            self.log.error(f"MiAZOikos could not total a project: {error}")
            return []
