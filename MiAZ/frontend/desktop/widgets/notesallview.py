# pylint: disable=E1101

"""
# File: notesallview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The Notes page of the workspace: every note, read and managed in one place
"""

import os
from gettext import gettext as _
from gettext import ngettext
from typing import Callable, List, Optional

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Graphene
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.notes import suggest_documents
from MiAZ.frontend.desktop.widgets.noteeditor import NoteEditor
from MiAZ.frontend.desktop.widgets.notesmodel import (CATEGORIES, PRIORITIES,
                                                      STATUSES, Note, label_of,
                                                      load_note, note_row)

ALL_STATUSES = _('All statuses')
ALL_PRIORITIES = _('All priorities')
ALL_CATEGORIES = _('All categories')
ALL_PROJECTS = _('Any project')

# In the project list, for the notes kept when their project was deleted. Not a
# key: keys have no spaces around them.
DELETED_PROJECTS = ' deleted '

# What the scope list offers, in order.
SCOPE_ALL, SCOPE_SHOWN, SCOPE_ORPHANS = range(3)

# Below this width the note goes under the list instead of beside it.
STACK_BELOW = 760


class NotesAllView(Gtk.Box):
    """Every note of the repository, with the selected one beside the list.

    One note selected is shown and can be edited. Several can be changed
    together: status, priority, category, document, or deleted. The actions
    are in the bar above the list and in the right-click menu, which are the
    same action group.
    """

    def __init__(self, app, store, backup, log,
                 category_store=None,
                 project_notes=None,
                 on_changed: Optional[Callable[[], None]] = None,
                 compute_existing_document_ids: Optional[Callable[[], set]] = None,
                 compute_visible_document_ids: Optional[Callable[[], set]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL,
                         hexpand=True, vexpand=True, spacing=0)
        self.app = app
        self.store = store
        self.backup = backup
        self.category_store = category_store
        self.project_notes = project_notes
        self.log = log
        self._on_changed = on_changed
        self._compute_existing_doc_ids = compute_existing_document_ids
        self._compute_visible_doc_ids = compute_visible_document_ids
        self._existing_doc_ids = set()
        self._visible_doc_ids = set()
        # {key: title} of the projects there are, and the documents of the one
        # the page is narrowed to.
        self._projects = {}
        self._project_values: List[str] = []
        self._project_doc_ids = set()
        self._projects_stale = False
        self._search_text = ''
        # The note in the editor, and its text as last read or written.
        self._editing_path = None
        self._loaded = None
        # Set while the list is rebuilt: the selection comes and goes then,
        # and the editor must not follow it.
        self._rebuilding = False
        # Built when the first note is shown. It holds a web view, which is
        # too slow to make at startup for a page that may never be opened.
        self.editor = None

        self._install_actions()
        self._build_ui()
        self.refresh()
        self.connect('map', self._on_map)
    # Actions
    def _install_actions(self):
        self._actions = Gio.SimpleActionGroup()
        for name, handler in (('show-document', self._on_show_document),
                              ('open-document', self._on_open_document),
                              ('edit', self._on_edit),
                              ('attach', self._on_attach),
                              ('delete', self._on_delete),
                              ('new-category', self._on_new_category),
                              ('refresh', lambda *_a: self.refresh()),
                              ('backup', self._on_backup_clicked),
                              ('restore', self._on_restore_clicked)):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', handler)
            self._actions.add_action(action)
        for name, key in (('status', 'Status'), ('priority', 'Priority'),
                          ('category', 'Category')):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new('s'))
            action.connect('activate', self._on_set_field, key)
            self._actions.add_action(action)
        self.insert_action_group('allnotes', self._actions)

    def _build_change_menu(self) -> Gio.Menu:
        """Status, Priority and Category, as submenus."""
        menu = Gio.Menu()
        for title, action, values in (
                (_('Status'), 'status', STATUSES),
                (_('Priority'), 'priority', PRIORITIES),
                (_('Category'), 'category', self._categories())):
            submenu = Gio.Menu()
            for value in values:
                item = Gio.MenuItem.new(label_of(value), None)
                item.set_action_and_target_value(
                    f'allnotes.{action}', GLib.Variant('s', value))
                submenu.append_item(item)
            if action == 'category':
                extra = Gio.Menu()
                extra.append(_('New category…'), 'allnotes.new-category')
                submenu.append_section(None, extra)
            menu.append_submenu(title, submenu)
        return menu

    def _build_context_menu(self) -> Gio.Menu:
        menu = Gio.Menu()
        section = Gio.Menu()
        section.append(self.btn_show.get_label(), 'allnotes.show-document')
        section.append(_('Open document'), 'allnotes.open-document')
        section.append(_('Edit note'), 'allnotes.edit')
        menu.append_section(None, section)
        menu.append_section(None, self._build_change_menu())
        section = Gio.Menu()
        section.append(_('Attach to…'), 'allnotes.attach')
        section.append(_('Delete…'), 'allnotes.delete')
        menu.append_section(None, section)
        return menu

    def _categories(self) -> List[str]:
        custom = []
        if self.category_store is not None:
            custom = [name for name in self.category_store.list()
                      if name not in CATEGORIES]
        used = {note.category for note in self._all_notes()
                if note.category and note.category not in CATEGORIES}
        return [*CATEGORIES, *sorted(used.union(custom))]

    # UI
    def _build_ui(self):
        self.append(self._build_filter_bar())

        self.banner = Adw.Banner(button_label=_('Show them'))
        self.banner.connect('button-clicked', self._on_banner_clicked)
        self.append(self.banner)

        self.append(self._build_action_bar())

        self.list_store = Gio.ListStore(item_type=Note)
        self.item_filter = Gtk.CustomFilter.new(self._filter_func)
        self.filter_model = Gtk.FilterListModel(model=self.list_store,
                                                filter=self.item_filter)
        self.sort_model = Gtk.SortListModel(model=self.filter_model)
        self.selection = Gtk.MultiSelection.new(self.sort_model)
        self.selection.connect('selection-changed', self._on_selection_changed)

        self.column_view = Gtk.ColumnView(model=self.selection)
        self.column_view.set_show_row_separators(True)
        self.column_view.set_enable_rubberband(True)
        self.column_view.set_hexpand(True)
        self.column_view.set_vexpand(True)
        self.column_view.connect('activate', lambda *_a: self._on_edit())

        self._add_column(_('Note'), 'summary', expand=True)
        self._add_column(_('Document or project'), 'about', expand=True)
        date = self._add_column(_('Date'), 'date')
        self._add_column(_('Status'), 'status', rank=STATUSES)
        self._add_column(_('Priority'), 'priority', rank=PRIORITIES)
        self._add_column(_('Category'), 'category')
        self.sort_model.set_sorter(self.column_view.get_sorter())
        self.column_view.sort_by_column(date, Gtk.SortType.DESCENDING)
        self._install_list_controllers()

        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        scroll.set_child(self.column_view)

        self.status_empty = Adw.StatusPage(
            icon_name='io.github.t00m.MiAZ-view-pin-symbolic',
            title=_('No notes'),
            description=_('Select a document and press Ctrl+N to write one.'))
        self.status_nomatch = Adw.StatusPage(
            icon_name='io.github.t00m.MiAZ-view-pin-symbolic',
            title=_('No notes match'),
            description=_('No note passes the filters above.'))
        clear = Gtk.Button(label=_('Clear filters'), halign=Gtk.Align.CENTER)
        clear.add_css_class('pill')
        clear.connect('clicked', lambda _b: self.clear_filters())
        self.status_nomatch.set_child(clear)

        self.list_stack = Gtk.Stack(hexpand=True, vexpand=True)
        self.list_stack.add_named(scroll, 'list')
        self.list_stack.add_named(self.status_empty, 'empty')
        self.list_stack.add_named(self.status_nomatch, 'nomatch')

        self.pane_stack = Gtk.Stack(hexpand=True, vexpand=True)
        self.pane_none = Adw.StatusPage(
            title=_('No note selected'),
            description=_('Select a note to read it here.'))
        self.pane_none.add_css_class('compact')
        self.pane_stack.add_named(self.pane_none, 'none')
        self.pane_many = Adw.StatusPage(
            description=_('Use the buttons above the list, or right-click, '
                          'to change them together.'))
        self.pane_many.add_css_class('compact')
        self.pane_stack.add_named(self.pane_many, 'many')

        self.paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL,
                               hexpand=True, vexpand=True, wide_handle=True)
        self.paned.set_start_child(self.list_stack)
        self.paned.set_end_child(self.pane_stack)
        self.paned.set_shrink_start_child(False)
        self.paned.set_shrink_end_child(False)

        fit = Adw.BreakpointBin()
        fit.set_size_request(320, 240)
        fit.set_child(self.paned)
        narrow = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(f'max-width: {STACK_BELOW}sp'))
        narrow.add_setter(self.paned, 'orientation', Gtk.Orientation.VERTICAL)
        fit.add_breakpoint(narrow)
        self.append(fit)

    def _build_filter_bar(self) -> Gtk.Widget:
        # A wrap box, so a narrow window gets a second line and not a wider
        # window.
        bar = Adw.WrapBox(child_spacing=6, line_spacing=6)
        bar.set_margin_start(6)
        bar.set_margin_end(6)
        bar.set_margin_top(6)
        bar.set_margin_bottom(6)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(_('Search in notes'))
        self.search_entry.set_size_request(220, -1)
        self.search_entry.connect('search-changed', self._on_search_changed)
        bar.append(self.search_entry)

        self.dd_scope = Gtk.DropDown.new_from_strings(
            [_('All notes'), _('Notes of the documents shown'),
             _('Orphan notes')])
        self.dd_scope.set_tooltip_text(_('Which notes to list'))
        self.dd_status = Gtk.DropDown.new_from_strings(
            [ALL_STATUSES, *map(label_of, STATUSES)])
        self.dd_status.set_tooltip_text(_('Filter by status'))
        self.dd_priority = Gtk.DropDown.new_from_strings(
            [ALL_PRIORITIES, *map(label_of, PRIORITIES)])
        self.dd_priority.set_tooltip_text(_('Filter by priority'))
        self._category_values: List[str] = []
        self.dd_category = Gtk.DropDown.new_from_strings([ALL_CATEGORIES])
        self.dd_category.set_tooltip_text(_('Filter by category'))
        self.dd_project = Gtk.DropDown.new_from_strings([ALL_PROJECTS])
        self.dd_project.set_tooltip_text(
            _('Notes on a project and on its documents'))
        # The list shows whole titles; the button gives way, or a long one
        # would be the narrowest the page can get.
        self.dd_project.set_list_factory(self.dd_project.get_factory())
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', lambda _factory, item: item.set_child(
            Gtk.Label(xalign=0.0, ellipsize=Pango.EllipsizeMode.END,
                      max_width_chars=24)))
        factory.connect('bind', lambda _factory, item: item.get_child().set_label(
            item.get_item().get_string()))
        self.dd_project.set_factory(factory)
        self.dd_project.set_visible(False)
        for dropdown in (self.dd_scope, self.dd_project, self.dd_status,
                         self.dd_priority, self.dd_category):
            dropdown.connect('notify::selected', self._on_facet_changed)
            bar.append(dropdown)

        menu = Gio.Menu()
        menu.append(_('Refresh'), 'allnotes.refresh')
        section = Gio.Menu()
        section.append(_('Backup notes…'), 'allnotes.backup')
        section.append(_('Restore notes…'), 'allnotes.restore')
        menu.append_section(None, section)
        self.btn_menu = Gtk.MenuButton(icon_name='open-menu-symbolic',
                                       tooltip_text=_('Notes menu'))
        self.btn_menu.set_menu_model(menu)
        bar.append(self.btn_menu)
        return bar

    def _build_action_bar(self) -> Gtk.Widget:
        bar = Adw.WrapBox(child_spacing=6, line_spacing=6)
        bar.set_margin_start(6)
        bar.set_margin_end(6)
        bar.set_margin_top(6)
        bar.set_margin_bottom(6)

        for label, action in ((_('Show document'), 'show-document'),
                              (_('Attach to…'), 'attach')):
            button = Gtk.Button(label=label)
            button.set_action_name(f'allnotes.{action}')
            bar.append(button)
            if action == 'show-document':
                self.btn_show = button
        self.btn_change = Gtk.MenuButton(label=_('Change'))
        self.btn_change.set_tooltip_text(
            _('Change the status, priority or category of the selected notes'))
        bar.append(self.btn_change)
        delete = Gtk.Button(label=_('Delete…'))
        delete.add_css_class('destructive-action')
        delete.set_action_name('allnotes.delete')
        bar.append(delete)

        self.lbl_count = Gtk.Label(xalign=0.0)
        self.lbl_count.add_css_class('dim-label')
        self.lbl_count.set_margin_start(6)
        bar.append(self.lbl_count)
        return bar

    def _install_list_controllers(self):
        self._popover = Gtk.PopoverMenu()
        self._popover.set_parent(self.column_view)
        self._popover.set_has_arrow(False)
        self._popover.set_halign(Gtk.Align.START)
        self._popover.set_flags(Gtk.PopoverMenuFlags.NESTED)

        controller = Gtk.ShortcutController()
        for trigger, callback in (
                ('Delete', self._on_delete),
                ('F2', self._on_edit),
                ('Menu|<Shift>F10', lambda *_a: self._popup_menu(12, 12))):
            controller.add_shortcut(Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string(trigger),
                Gtk.CallbackAction.new(
                    lambda _widget, _args, run=callback: (run(), True)[1])))
        self.column_view.add_controller(controller)

    def _add_column(self, title: str, prop: str, expand: bool = False,
                    rank=None) -> Gtk.ColumnViewColumn:
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self._on_factory_setup)
        factory.connect('bind', self._on_factory_bind, prop)
        column = Gtk.ColumnViewColumn(title=title, factory=factory)
        column.set_resizable(True)
        column.set_expand(expand)

        def key_of(note):
            value = note.get_property(prop) or ''
            if rank is not None:
                return rank.index(value) if value in rank else -1
            return value.lower()

        def compare(first, second, _data):
            one, two = key_of(first), key_of(second)
            return (one > two) - (one < two)

        column.set_sorter(Gtk.CustomSorter.new(compare, None))
        self.column_view.append_column(column)
        return column

    def _on_factory_setup(self, _factory, list_item):
        box = Gtk.Box(spacing=6, hexpand=True)
        icon = Gtk.Image.new_from_icon_name('dialog-warning-symbolic')
        icon.add_css_class('warning')
        icon.set_visible(False)
        box.append(icon)
        label = Gtk.Label(xalign=0.0, hexpand=True)
        label.set_ellipsize(Pango.EllipsizeMode.END)
        box.append(label)
        gesture = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        gesture.connect('pressed', self._on_right_click, list_item)
        box.add_controller(gesture)
        list_item.set_child(box)

    def _on_factory_bind(self, _factory, list_item, prop: str):
        note = list_item.get_item()
        box = list_item.get_child()
        icon, label = box.get_first_child(), box.get_last_child()
        value = note.get_property(prop) or ''
        tooltip = None
        orphan = False
        if prop == 'about' and note.project:
            tooltip = _('Project {title}').format(title=value)
            if note.project not in self._projects:
                value = _('{title} (deleted project)').format(title=value)
                tooltip = _('This project was deleted and its notes were kept')
        elif prop == 'about':
            orphan = self._is_orphan(note)
            tooltip = (_('{document} is not in the repository').format(
                document=value) if orphan else value)
            value = self._short_name(value)
        elif prop == 'summary':
            tooltip = value
            value = value or _('(empty note)')
        elif prop == 'date':
            tooltip = value
            value = value[:10]
        else:
            value = label_of(value)
        icon.set_visible(orphan or bool(prop == 'about' and note.project))
        icon.set_from_icon_name('dialog-warning-symbolic' if orphan
                                else 'io.github.t00m.MiAZ-project-symbolic')
        (icon.add_css_class if orphan else icon.remove_css_class)('warning')
        # Short values keep their width; long ones give way with an ellipsis.
        label.set_width_chars(18 if prop in ('about', 'summary')
                              else len(value))
        label.set_label(value)
        label.set_tooltip_text(tooltip)

    def _short_name(self, document_id: str) -> str:
        """The concept and the sender, which is what tells documents apart.

        Whole names all start with a date and a country, so in a column they
        were cut before anything useful. The tooltip has the whole name.
        """
        fields = self.app.get_service('util').get_fields(document_id)
        if len(fields) != 7 or not fields[5]:
            return document_id
        return f"{fields[5].replace('_', ' ')} · {fields[3]}"

    # Data
    def _is_orphan(self, note) -> bool:
        """A note whose document is gone. One kept from a deleted project is
        not: the user was asked, and chose it."""
        return not note.project and note.document_id not in self._existing_doc_ids

    def _all_notes(self) -> List[Note]:
        return [self.list_store.get_item(position)
                for position in range(self.list_store.get_n_items())]

    def selected_notes(self) -> List[Note]:
        bitset = self.selection.get_selection()
        return [self.selection.get_item(bitset.get_nth(index))
                for index in range(bitset.get_size())]

    def _selected_paths(self) -> set:
        return {note.path for note in self.selected_notes()}

    def _select_paths(self, paths):
        """Select these notes and no others."""
        self.selection.unselect_all()
        for position in range(self.selection.get_n_items()):
            if self.selection.get_item(position).path in paths:
                self.selection.select_item(position, False)

    def _compute(self, function) -> set:
        if function is None:
            return set()
        try:
            return function() or set()
        except Exception as error:
            self.log.warning(f"Could not list documents for the notes page: {error}")
            return set()

    def set_stores(self, store, backup, category_store, project_notes=None):
        """Point the page at the notes of another repository."""
        self._close_editor()
        self.store = store
        self.backup = backup
        self.category_store = category_store
        self.project_notes = project_notes
        if self.editor is not None:
            self.editor.set_category_store(category_store)

    def update_visible_documents(self):
        """Follow what the Documents page shows, when the scope asks for it."""
        self._visible_doc_ids = self._compute(self._compute_visible_doc_ids)
        if self.dd_scope.get_selected() == SCOPE_SHOWN:
            self._refilter()

    def refresh(self, select=None):
        """Read the notes again, keeping the selection and any open edit.

        `select` names the notes to select afterwards, for a change that gave
        them new paths.
        """
        wanted = set(select) if select is not None else self._selected_paths()
        self._existing_doc_ids = self._compute(self._compute_existing_doc_ids)
        self._visible_doc_ids = self._compute(self._compute_visible_doc_ids)
        notes = []
        for path in (self.store.list_all() if self.store is not None else []):
            notes.append(load_note(self.store, path))
        self._projects = {project.key: project.title
                          for project in self._existing_projects()}
        if self.project_notes is not None:
            notes.extend(map(note_row,
                             self.project_notes.all_notes(self._projects)))
        self._projects_stale = False
        self._rebuilding = True
        try:
            self.list_store.splice(0, self.list_store.get_n_items(), notes)
            self._rebuild_category_dropdown()
            self._rebuild_project_dropdown()
            self.item_filter.changed(Gtk.FilterChange.DIFFERENT)
            self._select_paths(wanted)
        finally:
            self._rebuilding = False
        self.btn_change.set_menu_model(self._build_change_menu())
        self._update_banner()
        self._sync()

    # Projects
    def _existing_projects(self) -> list:
        service = self.app.get_service('projects')
        return service.all() if service is not None else []

    def projects_changed(self):
        """A title or the documents of a project may be others now."""
        if self.get_mapped():
            self.refresh()
        else:
            self._projects_stale = True

    def _on_map(self, *_args):
        if self._projects_stale:
            self.refresh()

    def _selected_project(self) -> str:
        """The key the page is narrowed to, DELETED_PROJECTS, or ''."""
        index = self.dd_project.get_selected()
        return (self._project_values[index - 1]
                if 0 < index <= len(self._project_values) else '')

    def _rebuild_project_dropdown(self):
        previous = self._selected_project()
        self._project_values = list(self._projects)
        titles = list(self._projects.values())
        if any(note.project and note.project not in self._projects
               for note in self._all_notes()):
            self._project_values.append(DELETED_PROJECTS)
            titles.append(_('Deleted projects'))
        self.dd_project.set_model(Gtk.StringList.new([ALL_PROJECTS, *titles]))
        self.dd_project.set_visible(bool(titles))
        if previous in self._project_values:
            self.dd_project.set_selected(self._project_values.index(previous) + 1)
        self._read_project_documents()

    def _read_project_documents(self):
        service = self.app.get_service('projects')
        project = service.get(self._selected_project()) if service else None
        self._project_doc_ids = ({item.id for item in service.documents(project)}
                                 if project is not None else set())

    def show_project(self, key):
        """Only the notes on this project and on its documents."""
        self.clear_filters()
        if key in self._project_values:
            self.dd_project.set_selected(self._project_values.index(key) + 1)

    def _in_project(self, note) -> bool:
        wanted = self._selected_project()
        if not wanted:
            return True
        if wanted == DELETED_PROJECTS:
            return bool(note.project) and note.project not in self._projects
        return note.project == wanted or note.document_id in self._project_doc_ids

    def follow_rename(self, old_id, new_id):
        """Keep the selection and an open edit when a document is renamed.

        A note is named after its document, so its path has just changed.
        """
        def renamed(path):
            folder, name = os.path.split(path)
            if self.store.document_id_of(path) != old_id:
                return path
            return os.path.join(folder, new_id + name[len(old_id):])

        if self._editing_path is not None:
            self._editing_path = renamed(self._editing_path)
        self.refresh(select={renamed(path) for path in self._selected_paths()})

    def _update_banner(self):
        count = sum(1 for note in self._all_notes() if self._is_orphan(note))
        self.banner.set_title(ngettext(
            '{count} note has lost its document',
            '{count} notes have lost their document',
            count).format(count=count))
        self.banner.set_revealed(
            count > 0 and self.dd_scope.get_selected() != SCOPE_ORPHANS)

    def _rebuild_category_dropdown(self):
        index = self.dd_category.get_selected()
        previous = (self._category_values[index - 1]
                    if 0 < index <= len(self._category_values) else '')
        self._category_values = sorted(
            {note.category for note in self._all_notes() if note.category})
        self.dd_category.set_model(Gtk.StringList.new(
            [ALL_CATEGORIES, *map(label_of, self._category_values)]))
        if previous in self._category_values:
            self.dd_category.set_selected(
                self._category_values.index(previous) + 1)

    # Filtering
    def _filter_func(self, note) -> bool:
        scope = self.dd_scope.get_selected()
        if scope == SCOPE_SHOWN and note.document_id not in self._visible_doc_ids:
            return False
        if scope == SCOPE_ORPHANS and not self._is_orphan(note):
            return False
        if not self._in_project(note):
            return False
        for dropdown, values, value in (
                (self.dd_status, STATUSES, note.status),
                (self.dd_priority, PRIORITIES, note.priority),
                (self.dd_category, self._category_values, note.category)):
            index = dropdown.get_selected()
            if 0 < index <= len(values) and values[index - 1] != value:
                return False
        return all(word in note.haystack for word in self._search_text.split())

    def _refilter(self):
        """Apply the filters. A selected note they hide is no longer selected."""
        self.item_filter.changed(Gtk.FilterChange.DIFFERENT)
        self._sync()

    def _on_facet_changed(self, dropdown, _pspec):
        if self._rebuilding:
            return
        if dropdown is self.dd_scope:
            self._update_banner()
        elif dropdown is self.dd_project:
            self._read_project_documents()
        self._refilter()

    def _on_search_changed(self, entry):
        self._search_text = entry.get_text().strip().lower()
        self._refilter()

    def _on_banner_clicked(self, _banner):
        self.clear_filters()
        self.dd_scope.set_selected(SCOPE_ORPHANS)

    def clear_filters(self):
        self.search_entry.set_text('')
        self._search_text = ''
        for dropdown in (self.dd_scope, self.dd_project, self.dd_status,
                         self.dd_priority, self.dd_category):
            dropdown.set_selected(0)
        self._refilter()

    # What the selection means for the rest of the page
    def _on_selection_changed(self, *_args):
        if not self._rebuilding:
            self._sync()

    def _sync(self):
        """Bring the actions, the count and the note pane up to date."""
        notes = self.selected_notes()
        present = [note for note in notes
                   if note.document_id and not self._is_orphan(note)]
        project = self._project_to_show(notes)
        self.btn_show.set_label(_('Show project') if project
                                else _('Show document'))
        for name in ('attach', 'delete', 'status', 'priority', 'category',
                     'new-category'):
            self._actions.lookup_action(name).set_enabled(bool(notes))
        self.btn_change.set_sensitive(bool(notes))
        self._actions.lookup_action('edit').set_enabled(len(notes) == 1)
        self._actions.lookup_action('show-document').set_enabled(
            bool(present or project))
        self._actions.lookup_action('open-document').set_enabled(
            len(notes) == 1 and bool(present))

        total = self.list_store.get_n_items()
        shown = self.selection.get_n_items()
        if notes:
            self.lbl_count.set_text(ngettext(
                '{count} note selected', '{count} notes selected',
                len(notes)).format(count=len(notes)))
        elif shown == total:
            self.lbl_count.set_text(ngettext(
                '{count} note', '{count} notes', total).format(count=total))
        else:
            self.lbl_count.set_text(_('{shown} of {total} notes').format(
                shown=shown, total=total))
        self.list_stack.set_visible_child_name(
            'empty' if total == 0 else 'list' if shown else 'nomatch')
        self._show_in_pane(notes)

    def _show_in_pane(self, notes):
        if len(notes) == 1:
            note = notes[0]
            if note.path == self._editing_path and self.is_editing():
                return
            self._close_editor()
            self._load_editor(note.path)
            return
        self._close_editor()
        if notes:
            self.pane_many.set_title(ngettext(
                '{count} note selected', '{count} notes selected',
                len(notes)).format(count=len(notes)))
        self.pane_stack.set_visible_child_name('many' if notes else 'none')

    # The note pane
    def _load_editor(self, path):
        if self.editor is None:
            self.editor = NoteEditor(category_store=self.category_store)
            self.editor.connect('save-requested', lambda _e: self._save())
            self.editor.connect('discard-requested', self._on_discard)
            self.editor.connect('delete-requested', lambda _e: self._on_delete())
            # The bar above the list has one, for one note or for many.
            self.editor.btn_delete.set_visible(False)
            self.pane_stack.add_named(self.editor, 'note')
        header, body = self.store.read(path)
        self.editor.load(header, body, editable=False)
        self._editing_path = path
        self._loaded = (self.editor.header(), self.editor.body())
        self.pane_stack.set_visible_child_name('note')

    def is_editing(self) -> bool:
        return (self.editor is not None and self._editing_path is not None
                and self.editor.is_editable())

    def _close_editor(self):
        """Leave the note in the pane, saving what was being written.

        Selecting another note, or filtering this one out, is not a way of
        throwing text away. Discard is.
        """
        if self.is_editing():
            header, body = self.editor.header(), self.editor.body()
            if (header, body) != self._loaded and os.path.exists(self._editing_path):
                self.store.update(self._editing_path, header, body)
                self._toast(_('Note saved'))
                # Later: this runs inside a selection change, and re-reading
                # rebuilds the very list that is changing.
                GLib.idle_add(self._changed_later)
            self.editor.set_editable(False)
        self._editing_path = None
        self._loaded = None

    def _save(self):
        path = self._editing_path
        if path is None:
            return
        self.store.update(path, self.editor.header(), self.editor.body())
        self.editor.set_editable(False)
        self._toast(_('Note saved'))
        self._changed(select={path})

    def _on_discard(self, _editor):
        if self._editing_path is not None:
            self._load_editor(self._editing_path)

    def _on_edit(self, *_args):
        if len(self.selected_notes()) != 1 or self.editor is None:
            return
        self.editor.set_editable(True)
        self.editor.body_view.grab_focus()

    def _report_change(self):
        if self._on_changed is not None:
            self._on_changed()

    def _changed_later(self):
        self._changed()
        return GLib.SOURCE_REMOVE

    def _changed(self, select=None):
        """Re-read after a change of ours, and tell the rest of the window."""
        self.refresh(select=select)
        self._report_change()

    # Menu
    def _on_right_click(self, gesture, _n_press, x, y, list_item):
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)
        position = list_item.get_position()
        if not self.selection.is_selected(position):
            self.selection.select_item(position, True)
        found, point = gesture.get_widget().compute_point(
            self.column_view, Graphene.Point().init(x, y))
        self._popup_menu(point.x if found else 12, point.y if found else 12)

    def _popup_menu(self, x, y):
        if not self.selected_notes():
            return
        self._popover.set_menu_model(self._build_context_menu())
        rectangle = Gdk.Rectangle()
        rectangle.x, rectangle.y = int(x), int(y)
        rectangle.width = rectangle.height = 1
        self._popover.set_pointing_to(rectangle)
        self._popover.popup()

    # Actions on the selection
    def _project_to_show(self, notes) -> str:
        """The project these notes are all on, when it still exists."""
        keys = {note.project for note in notes}
        key = keys.pop() if len(keys) == 1 else ''
        return key if key in self._projects else ''

    def _on_show_document(self, *_args):
        project = self._project_to_show(self.selected_notes())
        if project:
            self.app.get_service('projects').show_page(key=project)
            return
        documents = {note.document_id for note in self.selected_notes()
                     if note.document_id and not self._is_orphan(note)}
        if documents:
            self.app.get_widget('workspace').reveal_documents(
                documents, _('Documents of the selected notes'))

    def _on_open_document(self, *_args):
        notes = self.selected_notes()
        if (len(notes) == 1 and notes[0].document_id
                and not self._is_orphan(notes[0])):
            self.app.get_service('actions').document_display(notes[0].document_id)

    def _on_set_field(self, _action, parameter, key):
        self._set_field(key, parameter.get_string())

    def _set_field(self, key, value):
        """Give every selected note one status, priority or category."""
        # An edit left open would write its old header over this change.
        self._close_editor()
        notes = self.selected_notes()
        changed = sum(1 for note in notes
                      if self.store.set_fields(note.path, **{key: value}))
        self._changed(select={note.path for note in notes})
        self._toast(ngettext('{count} note changed to {value}',
                             '{count} notes changed to {value}',
                             changed).format(count=changed,
                                             value=label_of(value)))

    def _on_new_category(self, *_args):
        entry = Adw.EntryRow(title=_('Name'))
        box = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        box.add_css_class('boxed-list')
        box.append(entry)
        dialog = self.app.get_service('dialogs').show_action(
            title=_('New category'),
            body=_('The selected notes are filed under it.'), widget=box)
        dialog.set_response_enabled('apply', False)
        entry.connect('changed', lambda row: dialog.set_response_enabled(
            'apply', bool(row.get_text().strip())))

        def on_response(_dialog, response):
            name = entry.get_text().strip()
            if response == 'apply' and name:
                if self.category_store is not None and name not in CATEGORIES:
                    self.category_store.add(name)
                self._set_field('Category', name)

        dialog.connect('response', on_response)
        self.app.add_widget('notes-category-dialog', dialog)
        dialog.present(self.app.get_dialog_parent(self))

    def _on_attach(self, *_args):
        """Ask which document or project the selected notes belong to."""
        notes = self.selected_notes()
        if not notes:
            return
        owners = {note.document_id for note in notes}
        documents = sorted(self._existing_doc_ids - owners, reverse=True)
        suggested = []
        if len(owners) == 1 and '' not in owners:
            suggested = suggest_documents(next(iter(owners)), documents)
        names = suggested + [name for name in documents if name not in suggested]
        # Not the project they are all on already.
        current = {note.project for note in notes}
        projects = [(key, title) for key, title in self._projects.items()
                    if current != {key}]
        picker = DocumentPicker(names, suggested, projects)
        dialog = self.app.get_service('dialogs').show_action(
            title=ngettext('Attach {count} note',
                           'Attach {count} notes',
                           len(notes)).format(count=len(notes)),
            widget=picker, width=640, height=480)
        dialog.set_response_label('apply', _('Attach'))
        dialog.set_response_enabled('apply', picker.has_choice())
        picker.selection.connect(
            'notify::selected-item', lambda *_a: dialog.set_response_enabled(
                'apply', picker.has_choice()))
        paths = [note.path for note in notes]

        def on_response(_dialog, response):
            if response == 'apply' and picker.has_choice():
                self.attach_notes(paths, picker.get_document(),
                                  picker.get_project())

        dialog.connect('response', on_response)
        self.app.add_widget('notes-attach-dialog', dialog)
        self.app.add_widget('notes-attach-picker', picker)
        dialog.present(self.app.get_dialog_parent(self))

    def attach_notes(self, paths, document=None, project=None):
        """Move notes to a document, or to the project with this key."""
        self._close_editor()
        if project:
            moved = [self.project_notes.attach(path, project) for path in paths]
        elif self.project_notes is not None:
            moved = [self.project_notes.attach_to_document(
                path, self.store, document) for path in paths]
        else:
            moved = [self.store.attach(path, document) for path in paths]
        name = self._projects.get(project, project) if project else document
        self._changed(select=moved)
        self._toast(ngettext('{count} note attached to {document}',
                             '{count} notes attached to {document}',
                             len(moved)).format(count=len(moved),
                                                document=name))

    def _on_delete(self, *_args):
        notes = self.selected_notes()
        if not notes:
            return
        count = len(notes)
        dialog = self.app.get_service('dialogs').show_confirmation(
            title=ngettext('Delete {count} note?', 'Delete {count} notes?',
                           count).format(count=count),
            body=_('This cannot be undone.'))
        paths = [note.path for note in notes]

        def on_response(_dialog, response):
            if response != 'apply':
                return
            # Drop any open edit: it belongs to a note about to go.
            if self.is_editing():
                self.editor.set_editable(False)
            for path in paths:
                self.store.delete(path)
            self._changed(select=())
            self._toast(ngettext('{count} note deleted',
                                 '{count} notes deleted',
                                 count).format(count=count))

        dialog.connect('response', on_response)
        self.app.add_widget('notes-delete-dialog', dialog)
        dialog.present(self.app.get_dialog_parent(self))

    # Backup / Restore
    def _on_backup_clicked(self, *_args):
        if self.backup is None:
            return
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Backup notes'))
        dialog.set_initial_name(self.backup.default_backup_name())
        dialog.save(self.app.get_dialog_parent(), None,
                    self._on_backup_chosen)

    def _on_backup_chosen(self, dialog, result):
        try:
            gfile = dialog.save_finish(result)
        except Exception as error:
            self.log.debug(f"Backup cancelled: {error}")
            return
        if gfile is None:
            return
        self._run_backup(gfile.get_path())

    def _on_restore_clicked(self, *_args):
        if self.backup is None:
            return
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Restore notes from backup'))
        zip_filter = Gtk.FileFilter()
        zip_filter.set_name(_('Zip archives'))
        zip_filter.add_pattern('*.zip')
        dialog.set_default_filter(zip_filter)
        dialog.open(self.app.get_dialog_parent(), None,
                    self._on_restore_chosen)

    def _on_restore_chosen(self, dialog, result):
        try:
            gfile = dialog.open_finish(result)
        except Exception as error:
            self.log.debug(f"Restore cancelled: {error}")
            return
        if gfile is None:
            return
        self._ask_restore_mode(gfile.get_path())

    def _ask_restore_mode(self, zip_path: str):
        dialog = Adw.AlertDialog.new(
            _('Restore mode'),
            _('Merge keeps existing notes and overwrites collisions.\n'
              'Replace moves existing notes aside before extracting.'),
        )
        dialog.add_response('cancel', _('Cancel'))
        dialog.add_response('replace', _('Replace'))
        dialog.add_response('merge', _('Merge'))
        dialog.set_response_appearance('merge', Adw.ResponseAppearance.SUGGESTED)
        dialog.set_response_appearance('replace', Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response('merge')
        dialog.set_close_response('cancel')

        def _on_response(_dialog, response):
            if response == 'cancel':
                return
            self._run_restore(zip_path, merge=response == 'merge')

        dialog.connect('response', _on_response)
        dialog.present(self.app.get_dialog_parent())

    def _run_backup(self, path):
        """Zip the notes behind the shared progress dialog.

        The UI is held back while it runs and the outcome stays on screen until
        the user closes it: services/progress.py does both.
        """
        backup = self.backup

        def work(report):
            count = backup.backup(path, progress=report)
            return _('{count} notes backed up to {name}.').format(
                count=count, name=os.path.basename(path))

        self._run(work, _('Backing up notes'))

    def _run_restore(self, zip_path, merge):
        backup = self.backup

        def work(report):
            count = backup.restore(zip_path, merge=merge, progress=report)
            return _('{count} notes restored from {name}.').format(
                count=count, name=os.path.basename(zip_path))

        self._run(work, _('Restoring notes'),
                  on_close=lambda _ok, _result: self._changed())

    def _run(self, work, title, on_close=None):
        progress = self.app.get_service('progress')
        parent = self.app.get_dialog_parent()
        if not progress.run(work, title=title, parent=parent, on_close=on_close):
            self._toast(_('Another operation is already running'))

    def _toast(self, message: str):
        try:
            self.app.get_service('dialogs').show_toast(message)
        except Exception as error:
            self.log.debug(f"Toast unavailable: {error}")


class PickerRow(GObject.Object):
    """A document, or a project when it has a key."""
    __gtype_name__ = 'MiAZNotesPickerRow'

    def __init__(self, name, project=''):
        super().__init__()
        self.name = name
        self.project = project


class DocumentPicker(Gtk.Box):
    """A searchable list of document names, the likely ones first. With
    `projects`, as (key, title), these come between those and the rest. `hint`
    says why the first ones are first, when it is not for a similar name; then
    none is chosen beforehand."""

    def __init__(self, names, suggested=(), projects=(), hint=''):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6,
                         hexpand=True, vexpand=True)
        self._suggested = set(suggested)
        self._hint = hint or _('Similar name')
        self._words = []
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text(
            _('Search documents and projects') if projects
            else _('Search documents'))
        self.search_entry.connect('search-changed', self._on_search_changed)
        self.append(self.search_entry)

        self._filter = Gtk.CustomFilter.new(self._matches)
        store = Gio.ListStore(item_type=PickerRow)
        rows = [PickerRow(name) for name in names]
        first = len(self._suggested)
        store.splice(0, 0, rows[:first]
                     + [PickerRow(title, key) for key, title in projects]
                     + rows[first:])
        model = Gtk.FilterListModel(model=store, filter=self._filter)
        self.selection = Gtk.SingleSelection(model=model, autoselect=False,
                                             can_unselect=True)
        # With nothing to suggest, choosing is left to the user.
        self.selection.set_selected(
            0 if self._suggested and not hint else Gtk.INVALID_LIST_POSITION)
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self._on_setup)
        factory.connect('bind', self._on_bind)
        view = Gtk.ListView(model=self.selection, factory=factory)
        view.add_css_class('navigation-sidebar')
        scroll = Gtk.ScrolledWindow(hexpand=True, vexpand=True)
        scroll.set_child(view)
        self.append(scroll)

    def _matches(self, item) -> bool:
        name = f'{item.name} {item.project}'.lower()
        return all(word in name for word in self._words)

    def _on_search_changed(self, entry):
        self._words = entry.get_text().lower().split()
        self._filter.changed(Gtk.FilterChange.DIFFERENT)

    @staticmethod
    def _on_setup(_factory, list_item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        name = Gtk.Label(xalign=0.0)
        name.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        box.append(name)
        hint = Gtk.Label(xalign=0.0)
        hint.set_ellipsize(Pango.EllipsizeMode.END)
        hint.add_css_class('caption')
        hint.add_css_class('dim-label')
        box.append(hint)
        list_item.set_child(box)

    def _on_bind(self, _factory, list_item):
        row = list_item.get_item()
        name = list_item.get_child().get_first_child()
        name.set_label(row.name)
        name.set_tooltip_text(row.name)
        hint = list_item.get_child().get_last_child()
        # The key too: two projects may have the same title.
        hint.set_label(_('Project {title}').format(title=row.project)
                       if row.project else self._hint)
        hint.set_visible(bool(row.project) or row.name in self._suggested)

    def has_choice(self) -> bool:
        return self.selection.get_selected_item() is not None

    def get_document(self) -> Optional[str]:
        """The document chosen, or None when it is a project or nothing."""
        item = self.selection.get_selected_item()
        return item.name if item is not None and not item.project else None

    def get_project(self) -> Optional[str]:
        """The key of the project chosen, or None."""
        item = self.selection.get_selected_item()
        return item.project or None if item is not None else None
