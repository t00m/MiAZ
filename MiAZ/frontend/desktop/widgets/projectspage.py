# pylint: disable=E1101

# File: projectspage.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The Projects page of the workspace: the list and the project beside it

from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.icons import project_icon
from MiAZ.backend.projects import ARCHIVED, OPEN, STATUSES, title_key
from MiAZ.frontend.desktop.widgets import projectdialogs
from MiAZ.frontend.desktop.widgets.projectdialogs import (SOON_DAYS,
                                                          STATUS_LABELS,
                                                          deadline_text)
from MiAZ.frontend.desktop.widgets.projectview import MiAZProjectView

# Below this width the project takes the place of the list.
COLLAPSE_BELOW = 720
# Below this one a task has no room for its arrows.
COMPACT_BELOW = 480

# App config key: the categories folded in the list, in lower case.
FOLDED_CONFIG_KEY = 'projects-folded'
# App config key: what the projects of a category are sorted by.
ORDER_CONFIG_KEY = 'projects-order'
BY_NAME, BY_DEADLINE = 'name', 'deadline'


def summary(project, documents: int) -> str:
    """One line on where a project stands."""
    parts = []
    if project.status != OPEN:
        parts.append(STATUS_LABELS.get(project.status, project.status))
    if project.tasks_left:
        parts.append(ngettext('{count} task left', '{count} tasks left',
                              project.tasks_left).format(count=project.tasks_left))
    parts.append(ngettext('{count} document', '{count} documents',
                          documents).format(count=documents))
    if project.due:
        parts.append(deadline_text(project.days_left()))
    return ' · '.join(part for part in parts if part)


def order(project, by=BY_NAME):
    """By category, those without one last. Inside it by name, or what needs
    attention first: by status, then by deadline, then name."""
    group = (not project.category, project.category.casefold(), project.category)
    name = (title_key(project.title), project.key)
    if by != BY_DEADLINE:
        return group + name
    status = STATUSES.index(project.status) if project.status in STATUSES else 0
    # Waiting is still work to do, so it is not pushed under the open ones.
    return group + (0 if status < 2 else status,
                    project.deadline or '99999999') + name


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
        # Category to the row that heads it. Empty when no project has one.
        self.headings = {}
        self._folded = self._read_folded()
        self._order = self._read_order()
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
                          'tax return, a car, a school year. It keeps them '
                          'together with a list of what is left to do.'))
        button = Gtk.Button(label=_('New project…'), halign=Gtk.Align.CENTER)
        button.add_css_class('pill')
        button.add_css_class('suggested-action')
        button.connect('clicked', self._on_new)
        # The templates of other repositories are here too.
        self.button_templates = Gtk.Button(label=_('Manage templates…'),
                                           halign=Gtk.Align.CENTER)
        self.button_templates.add_css_class('flat')
        self.button_templates.connect('clicked', self._on_manage_templates)
        buttons = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        buttons.append(button)
        buttons.append(self.button_templates)
        self.empty.set_child(buttons)

        self.stack = Gtk.Stack(hhomogeneous=False, vhomogeneous=False)
        self.stack.add_named(self.split, 'projects')
        self.stack.add_named(self.empty, 'empty')
        self.set_child(self.stack)

        narrow = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(f'max-width: {COLLAPSE_BELOW}sp'))
        narrow.add_setter(self.split, 'collapsed', True)
        self.add_breakpoint(narrow)
        # Only the last one that fits is applied, so it does both.
        phone = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(f'max-width: {COMPACT_BELOW}sp'))
        phone.add_setter(self.split, 'collapsed', True)
        phone.connect('apply', lambda *_a: self.view.set_compact(True))
        phone.connect('unapply', lambda *_a: self.view.set_compact(False))
        self.add_breakpoint(phone)

        service.connect('projects-changed', self._on_projects_changed)
        self.app.get_service('notes').connect('notes-changed', self.refresh_project)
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
        actions = Gio.SimpleActionGroup()
        menu = Gio.Menu()
        for name, label, handler in (
                ('category', _('New category…'),
                 lambda *_a: projectdialogs.ask_category_projects(self.service)),
                ('templates', _('Manage templates…'), self._on_manage_templates)):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', handler)
            actions.add_action(action)
            menu.append(label, f'projects.{name}')
        sort = Gio.SimpleAction.new_stateful(
            'sort', GLib.VariantType.new('s'), GLib.Variant('s', self._order))
        sort.connect('change-state', self._on_sort)
        actions.add_action(sort)
        section = Gio.Menu()
        section.append(_('Name'), f'projects.sort::{BY_NAME}')
        section.append(_('Deadline'), f'projects.sort::{BY_DEADLINE}')
        menu.append_section(_('Sort by'), section)
        self.actions = actions
        self.insert_action_group('projects', actions)
        header.pack_end(Gtk.MenuButton(
            icon_name='view-more-symbolic', menu_model=menu,
            tooltip_text=_('More actions')))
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

    def refresh_project(self, *_args):
        """Notes, contacts and amounts are not in the list, so only the project
        is read again."""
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
        shown.sort(key=lambda project: order(project, self._order))
        items = self.service.index.documents()

        self._rebuilding = True
        try:
            while (row := self.listbox.get_row_at_index(0)) is not None:
                self.listbox.remove(row)
            self._rows, self.headings = {}, {}
            grouped = any(project.category for project in shown)
            for project in shown:
                if grouped and project.category not in self.headings:
                    heading = self._build_heading(project.category, [
                        one for one in shown if one.category == project.category])
                    self.listbox.append(heading)
                    self.headings[project.category] = heading
                row = self._build_row(project, len(project.documents(items)))
                self.listbox.append(row)
                self._rows[project.key] = row
                row.set_visible(not (grouped and self._is_folded(project.category)))
            if self._key not in self._rows:
                self._key = shown[0].key if shown else None
            if self._key is not None:
                self.listbox.select_row(self._rows[self._key])
        finally:
            self._rebuilding = False
        # Archived ones only is not "no projects yet": the toggle finds them.
        self.stack.set_visible_child_name('projects' if projects else 'empty')
        self.button_templates.set_visible(bool(self.service.templates.keys()))
        self.view.show_project(self._key)

    def _read_order(self):
        appconf = self.app.get_config('App')
        by = appconf.get(ORDER_CONFIG_KEY) if appconf is not None else None
        return BY_DEADLINE if by == BY_DEADLINE else BY_NAME

    def _on_sort(self, action, value):
        action.set_state(value)
        self._order = value.get_string()
        appconf = self.app.get_config('App')
        if appconf is not None:
            appconf.set(ORDER_CONFIG_KEY, self._order)
        self.refresh()

    # Categories
    def _read_folded(self):
        appconf = self.app.get_config('App')
        folded = appconf.get(FOLDED_CONFIG_KEY) if appconf is not None else None
        return set(folded) if isinstance(folded, list) else set()

    def _is_folded(self, category):
        return category.casefold() in self._folded

    def _fold(self, category, folded):
        if folded:
            self._folded.add(category.casefold())
        else:
            self._folded.discard(category.casefold())
        appconf = self.app.get_config('App')
        if appconf is not None:
            appconf.set(FOLDED_CONFIG_KEY, sorted(self._folded))

    def _build_heading(self, category, projects):
        """The name of a category. Pressing it hides or shows its projects."""
        folded = self._is_folded(category)
        name = category or _('No category')
        box = Gtk.Box(spacing=6)
        box.append(Gtk.Image.new_from_icon_name(
            'pan-end-symbolic' if folded else 'pan-down-symbolic'))
        label = Gtk.Label(label=name, xalign=0.0, hexpand=True,
                          ellipsize=Pango.EllipsizeMode.END)
        label.add_css_class('heading')
        box.append(label)
        if folded:
            # What the hidden rows would say.
            days = min((project.days_left() for project in projects if project.due),
                       default=None)
            if days is not None and days <= SOON_DAYS:
                box.append(self._build_alarm(days))
            count = Gtk.Label(label=str(len(projects)))
            count.add_css_class('dim-label')
            box.append(count)
        if category:
            box.append(self._build_heading_menu(category))
        row = Gtk.ListBoxRow(child=box, selectable=False)
        row.update_property([Gtk.AccessibleProperty.LABEL], [name])
        # GTK takes a number here, and complains about a bool.
        row.update_state([Gtk.AccessibleState.EXPANDED], [int(not folded)])
        row.category = category
        return row

    def _build_heading_menu(self, category):
        actions = Gio.SimpleActionGroup()
        menu = Gio.Menu()
        for name, label, handler in (
                ('show', _('Show documents'),
                 lambda: self.service.show_documents_of_category(category)),
                ('choose', _('Choose projects…'),
                 lambda: projectdialogs.ask_category_projects(self.service, category)),
                ('rename', _('Rename…'),
                 lambda: projectdialogs.ask_category_name(self.service, category)),
                ('remove', _('Remove category'),
                 lambda: self._on_remove_category(category))):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', lambda _a, _p, run=handler: run())
            actions.add_action(action)
            menu.append(label, f'category.{name}')
        button = Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu,
                                valign=Gtk.Align.CENTER,
                                tooltip_text=_('More actions'))
        button.add_css_class('flat')
        button.insert_action_group('category', actions)
        return button

    def _on_remove_category(self, category):
        store = self.service.store
        keys = store.remove_category(category)
        self.service.srvdlg.show_toast(
            _('Category removed, its projects stay'), timeout=6,
            button_label=_('Undo'),
            on_button=lambda: store.put_in_category(category, keys))

    def _toggle_heading(self, category):
        self._fold(category, not self._is_folded(category))
        self.refresh()
        # The rows are new ones: the keyboard stays where it was.
        self.headings[category].grab_focus()

    @staticmethod
    def _build_alarm(days):
        alarm = Gtk.Image.new_from_icon_name('io.github.t00m.MiAZ-dialog-warning-symbolic')
        alarm.set_tooltip_text(deadline_text(days))
        alarm.add_css_class('error' if days < 0 else 'warning')
        return alarm

    def _build_row(self, project, documents):
        row = Adw.ActionRow(title=GLib.markup_escape_text(project.title),
                            subtitle=GLib.markup_escape_text(
                                summary(project, documents)))
        row.set_title_lines(1)
        row.add_prefix(Gtk.Image.new_from_icon_name(project_icon(project.icon)))
        days = project.days_left() if project.due else None
        if days is not None and days <= SOON_DAYS:
            row.add_suffix(self._build_alarm(days))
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
        project = self.service.get(key)
        if project is None:
            return
        self._key = key
        if self._is_folded(project.category):
            self._fold(project.category, False)
        self.refresh()
        self.split.set_show_content(True)

    def get_key(self):
        return self._key

    def _on_row_selected(self, _listbox, row):
        if self._rebuilding or row is None:
            return
        self._key = row.project_key
        self.view.show_project(self._key)

    def _on_row_activated(self, _listbox, row):
        if not hasattr(row, 'project_key'):
            self._toggle_heading(row.category)
            return
        self.split.set_show_content(True)

    def _on_manage_templates(self, *_args):
        dialog = projectdialogs.manage_templates(self.service)
        dialog.connect('closed', lambda *_a: self.button_templates.set_visible(
            bool(self.service.templates.keys())))

    def _on_new(self, *_args):
        projectdialogs.ask_new(self.service, on_created=self.select)
