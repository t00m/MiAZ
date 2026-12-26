# pylint: disable=E1101

# File: projectview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: One project: its tasks, its documents, its notes

from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.icons import filetype_family, filetype_icon
from MiAZ.backend.notes import label_of, suggest_documents
from MiAZ.backend.projectnotes import without_ocr
from MiAZ.backend.projects import STATUSES
from MiAZ.frontend.desktop.widgets import projectdialogs as dialogs

# Rows are widgets, not a list view. A project is 10 to 40 documents; more are
# seen on the Documents page.
MAX_ROWS = 100


class TaskDrag(GObject.Object):
    """A task being dragged. A type of its own, so that no text or file from
    elsewhere can be dropped among the tasks."""

    __gtype_name__ = 'MiAZTaskDrag'

    def __init__(self, project_key='', task_id=''):
        super().__init__()
        self.project_key = project_key
        self.task_id = task_id


class MiAZProjectView(Adw.NavigationPage):
    """The project chosen in the list, as one page to scroll."""

    __gtype_name__ = 'MiAZProjectView'

    def __init__(self, service):
        super().__init__(title=_('Project'))
        self.service = service
        self.app = service.app
        self.srvnotes = self.app.get_service('notes')
        self.key = None
        self._filling = False
        self._show_ocr = False
        self._install_actions()
        self._build()

    # Actions
    def _install_actions(self):
        self.actions = Gio.SimpleActionGroup()
        for name, handler in (
                ('edit', lambda project: dialogs.ask_details(self.service, project)),
                ('copy', lambda project: dialogs.ask_copy(self.service, project, self._select)),
                ('template', lambda project: dialogs.ask_template(self.service, project)),
                ('export', lambda project: dialogs.ask_export(self.service, project)),
                ('delete', lambda project: dialogs.ask_delete(self.service, project)),
                ('show', lambda project: self.service.show_documents_of(project.key)),
                ('work', self._on_work),
                ('add-document', self._on_add_document),
                ('add-note', lambda project: self.srvnotes.open_project_notes(
                    project, start_new=True)),
                ('show-notes', lambda project: self.srvnotes.show_page(project.key))):
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', self._run, handler)
            self.actions.add_action(action)
        # These say which row they are about.
        for name, handler in (
                ('doc-open', lambda _p, name: self.app.get_service('actions').document_display(name)),
                ('doc-show', lambda _p, name: self.service.workspace.reveal_documents([name])),
                ('doc-rename', lambda _p, name: self.app.get_service('actions').document_rename_name(name)),
                ('doc-remove', self._on_remove_document),
                ('note-open', self._on_open_note),
                ('note-delete', self._on_delete_note),
                ('lost-find', self._on_find_lost),
                ('lost-forget', self._on_forget_lost),
                ('task-edit', self._on_edit_task),
                ('task-up', lambda project, task: self._on_move_task(project, task, -1)),
                ('task-down', lambda project, task: self._on_move_task(project, task, 1)),
                ('task-delete', self._on_delete_task)):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new('s'))
            action.connect('activate', self._run, handler)
            self.actions.add_action(action)
        self.insert_action_group('project', self.actions)

    def _run(self, _action, parameter, handler):
        project = self.service.get(self.key)
        if project is None:
            return
        if parameter is None:
            handler(project)
        else:
            handler(project, parameter.get_string())

    def _select(self, key):
        self.service.page.select(key)

    def _on_work(self, project):
        if self.service.active_key == project.key:
            self.service.stop_working()
        else:
            self.service.work_on(project.key)

    def _on_add_document(self, project):
        dialogs.ask_document(
            self.service, _('Add a document'),
            lambda name: self.service.store.add(project.key, [name]))

    def _on_remove_document(self, project, name):
        self.service.store.remove(project.key, [name])
        self.service.srvdlg.show_toast(
            _('Removed from the project'), timeout=6, button_label=_('Undo'),
            on_button=lambda: self.service.store.add(project.key, [name]))

    def _on_open_note(self, project, path):
        """In the window every note is read and written in."""
        if self.srvnotes.project_notes.key_of(path) is not None:
            self.srvnotes.open_project_notes(project, select_note=path)
        else:
            self.srvnotes.open_document_note(
                self.srvnotes.store.document_id_of(path), path)

    def _on_delete_note(self, _project, path):
        dialog = self.service.srvdlg.show_confirmation(
            title=_('Delete this note?'), body=_('This cannot be undone.'))

        def on_response(_dialog, response):
            if response == 'apply':
                self.srvnotes.delete_note(path)
        dialog.connect('response', on_response)
        self.app.add_widget('project-note-delete-dialog', dialog)
        dialog.present(self.app.get_dialog_parent(self))

    def _on_find_lost(self, project, name):
        suggested = suggest_documents(
            name, [item.id for item in self.service.index.documents()])
        dialogs.ask_document(
            self.service, _('Which document is it now?'),
            lambda found: self.service.store.replace_member(project.key, name, found),
            suggested)

    def _on_forget_lost(self, project, name):
        self.service.store.replace_member(project.key, name, None)

    def _on_add_task(self, entry):
        text = entry.get_text().strip()
        project = self.service.get(self.key)
        if text and project is not None:
            project.add_task(text)
            entry.set_text('')
            self.service.store.save(project)

    def _on_tick(self, check, task_id):
        project = self.service.get(self.key)
        task = project.get_task(task_id) if project is not None else None
        if self._filling or task is None:
            return
        task.done = check.get_active()
        self.service.store.save(project)

    def _on_edit_task(self, project, task_id):
        task = project.get_task(task_id)
        if task is not None:
            dialogs.ask_task(self.service, project, task)

    def _on_move_task(self, project, task_id, steps):
        if not steps or not project.move_task(task_id, steps):
            return
        self.service.store.save(project)
        # The rows are new ones: the same button of the same task keeps the
        # keyboard, or the other one when the task is at an end.
        buttons = self.move_buttons.get(task_id)
        if buttons is not None:
            up, down = buttons
            wanted, other = (up, down) if steps < 0 else (down, up)
            (wanted if wanted.get_sensitive() else other).grab_focus()

    # Dragging a task
    def _add_drag(self, handle, row, task_id):
        source = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        source.connect('prepare', lambda *_a: Gdk.ContentProvider.new_for_value(
            TaskDrag(self.key, task_id)))

        def begin(_source, _drag):
            source.set_icon(Gtk.WidgetPaintable.new(row), 0, row.get_height() // 2)
            row.set_opacity(0.5)
        source.connect('drag-begin', begin)
        source.connect('drag-end', lambda *_a: row.set_opacity(1))
        handle.add_controller(source)

    def _drop_position(self, y):
        """Above which task a drop at this height lands. After the last one it
        is their number."""
        total = len(self.checks)
        for position in range(total):
            row = self.tasks_list.get_row_at_index(position)
            known, bounds = row.compute_bounds(self.tasks_list)
            if known and y < bounds.get_y() + bounds.get_height() / 2:
                return position
        return total

    def _mark_drop(self, position=None):
        """A line where the task would land, or none."""
        if self._drop_mark is not None:
            row, css = self._drop_mark
            row.remove_css_class(css)
            self._drop_mark = None
        if position is None or not self.checks:
            return
        last = position == len(self.checks)
        row = self.tasks_list.get_row_at_index(position - 1 if last else position)
        css = 'miaz-drop-below' if last else 'miaz-drop-above'
        row.add_css_class(css)
        self._drop_mark = (row, css)

    def _on_drag_over(self, _target, _x, y):
        self._mark_drop(self._drop_position(y))
        return Gdk.DragAction.MOVE

    def _on_drop_task(self, _target, dragged, _x, y):
        position = self._drop_position(y)
        self._mark_drop()
        project = self.service.get(self.key)
        task = project.get_task(dragged.task_id) if project is not None else None
        if task is None or dragged.project_key != self.key:
            return False
        start = project.tasks.index(task)
        # Taking the task out moves up those after it.
        steps = position - start - (1 if position > start else 0)

        def move():
            self._on_move_task(project, task.id, steps)
            return GLib.SOURCE_REMOVE
        # Moving makes the rows again, and the drag still needs its own.
        GLib.idle_add(move)
        return True

    def _on_delete_task(self, project, task_id):
        task = project.get_task(task_id)
        if task is None:
            return
        position = project.tasks.index(task)
        project.tasks.remove(task)
        self.service.store.save(project)

        def undo():
            current = self.service.get(project.key)
            if current is not None and current.get_task(task_id) is None:
                current.tasks.insert(position, task)
                self.service.store.save(current)
        self.service.srvdlg.show_toast(
            _('Task deleted'), timeout=6, button_label=_('Undo'), on_button=undo)

    # The page
    def _build(self):
        self.header = Adw.HeaderBar()
        self.header.set_show_start_title_buttons(False)
        self.header.set_show_end_title_buttons(False)
        self.window_title = Adw.WindowTitle()
        self.header.set_title_widget(self.window_title)

        menu = Gio.Menu()
        section = Gio.Menu()
        section.append(_('Edit…'), 'project.edit')
        section.append(_('Copy as new project…'), 'project.copy')
        section.append(_('Save as template…'), 'project.template')
        menu.append_section(None, section)
        section = Gio.Menu()
        section.append(_('Export…'), 'project.export')
        menu.append_section(None, section)
        section = Gio.Menu()
        section.append(_('Delete…'), 'project.delete')
        menu.append_section(None, section)
        self.menu_button = Gtk.MenuButton(
            icon_name='view-more-symbolic', menu_model=menu,
            tooltip_text=_('More actions'))
        self.header.pack_end(self.menu_button)

        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24,
                           margin_start=12, margin_end=12, margin_top=12,
                           margin_bottom=24)
        clamp = Adw.Clamp(maximum_size=820, child=self.box)
        self.scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_child(clamp)

        self.box.append(self._build_top())
        self.tasks_list, self.tasks_group = self._add_group(_('Tasks'))
        # Stays while the rows above it are made again, with what is typed.
        self.task_entry = Adw.EntryRow(title=_('Add a task'))
        self.task_entry.set_show_apply_button(True)
        self.task_entry.connect('apply', self._on_add_task)
        self.tasks_list.append(self.task_entry)
        # Task id to its check button, and what the rows were made from.
        self.checks = {}
        self._tasks_shown = None
        # Task id to its two buttons, and the row with the drop line.
        self.move_buttons = {}
        self._drop_mark = None
        self.task_drop = Gtk.DropTarget.new(TaskDrag, Gdk.DragAction.MOVE)
        self.task_drop.connect('enter', self._on_drag_over)
        self.task_drop.connect('motion', self._on_drag_over)
        self.task_drop.connect('leave', lambda *_a: self._mark_drop())
        self.task_drop.connect('drop', self._on_drop_task)
        self.tasks_list.add_controller(self.task_drop)
        self.documents_list, self.documents_group = self._add_group(
            _('Documents'), _('Add…'), 'project.add-document')
        self.notes_list, self.notes_group = self._add_group(
            _('Notes'), _('Add…'), 'project.add-note')
        self.notes_group.append(self._build_notes_footer())
        self.money_list, self.money_group = self._add_group(_('Income and expenses'))

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.header)
        toolbar.set_content(self.scroll)
        self.set_child(toolbar)

    def _build_top(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.description = Gtk.Label(xalign=0.0, wrap=True, selectable=True,
                                     wrap_mode=Pango.WrapMode.WORD_CHAR)
        box.append(self.description)

        buttons = Adw.WrapBox(child_spacing=6, line_spacing=6)
        self.button_work = Gtk.Button(action_name='project.work')
        self.button_work.set_tooltip_text(
            _('Show its documents, and put the ones you add in it'))
        self.button_show = Gtk.Button(label=_('Show documents'),
                                      action_name='project.show')
        self.status = Gtk.DropDown.new_from_strings(
            [self._status_label(status) for status in STATUSES])
        self.status.set_tooltip_text(_('Status'))
        self.status.connect('notify::selected', self._on_status)
        for child in (self.button_work, self.button_show, self.status):
            buttons.append(child)
        box.append(buttons)
        return box

    def _build_notes_footer(self):
        box = Adw.WrapBox(child_spacing=6, line_spacing=6)
        self.button_ocr = Gtk.ToggleButton()
        self.button_ocr.set_tooltip_text(
            _('The text OCR read from the documents is kept as notes too'))
        self.button_ocr.connect('toggled', self._on_show_ocr)
        self.button_notes = Gtk.Button(label=_('Show in Notes'),
                                       action_name='project.show-notes')
        for button in (self.button_ocr, self.button_notes):
            button.add_css_class('flat')
            box.append(button)
        return box

    def _on_show_ocr(self, button):
        self._show_ocr = button.get_active()
        project = self.service.get(self.key)
        if not self._filling and project is not None:
            self._fill_notes(project)

    @staticmethod
    def _status_label(status):
        return dialogs.STATUS_LABELS[status]

    def _add_group(self, title, button_label=None, action=None):
        """A titled list, and the box around it. Title and description are the
        first child, so a widget can go between them and the list."""
        group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True,
                        valign=Gtk.Align.CENTER)
        label = Gtk.Label(label=title, xalign=0.0, wrap=True)
        label.add_css_class('heading')
        texts.append(label)
        group.description = Gtk.Label(xalign=0.0, wrap=True, visible=False)
        group.description.add_css_class('dim-label')
        group.description.add_css_class('caption')
        texts.append(group.description)
        head.append(texts)
        if button_label is not None:
            button = Gtk.Button(label=button_label, action_name=action,
                                valign=Gtk.Align.CENTER)
            button.add_css_class('flat')
            button.update_property([Gtk.AccessibleProperty.LABEL],
                                   [f'{title}: {button_label}'])
            head.append(button)
        group.append(head)
        listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        listbox.add_css_class('boxed-list')
        group.append(listbox)
        self.box.append(group)
        return listbox, group

    @staticmethod
    def _describe(group, text):
        group.description.set_label(text)
        group.description.set_visible(bool(text))

    # Filling it
    def show_project(self, key):
        """Fill the page with this project. The same one keeps its place."""
        moved = key != self.key
        if moved:
            self.task_entry.set_text('')
        self.key = key
        project = self.service.get(key)
        self.set_visible(project is not None)
        if project is None:
            return
        position = self.scroll.get_vadjustment().get_value()
        self._filling = True
        try:
            self._fill(project)
        finally:
            self._filling = False
        GLib.idle_add(self._scroll_back, 0 if moved else position)

    def _scroll_back(self, position):
        self.scroll.get_vadjustment().set_value(position)
        return GLib.SOURCE_REMOVE

    def _fill(self, project):
        items = self.service.index.documents()
        members = project.documents(items)

        self.set_title(project.title)
        self.window_title.set_title(project.title)
        facts = []
        if project.period_from or project.period_to:
            facts.append(dialogs.show_range(self.service, project.period_from,
                                            project.period_to))
        if project.deadline:
            facts.append(_('Deadline {date}, {left}').format(
                date=dialogs.show_date(self.service, project.deadline),
                left=dialogs.deadline_text(project.days_left())))
        self.window_title.set_subtitle(' · '.join(facts))
        self.description.set_text(project.notes)
        self.description.set_visible(bool(project.notes))

        working = self.service.active_key == project.key
        self.button_work.set_label(_('Stop working on it') if working
                                   else _('Work on this project'))
        if working:
            self.button_work.remove_css_class('suggested-action')
        else:
            self.button_work.add_css_class('suggested-action')
        self.button_show.set_sensitive(bool(members))
        self.status.set_selected(STATUSES.index(project.status)
                                 if project.status in STATUSES else 0)

        self._fill_tasks(project)
        self._fill_documents(project, members, items)
        self._fill_notes(project)
        self._fill_money(members)

    @staticmethod
    def _clear(listbox):
        while (row := listbox.get_row_at_index(0)) is not None:
            listbox.remove(row)

    def _fill_tasks(self, project):
        total = len(project.tasks)
        self._describe(self.tasks_group, ngettext(
            '{done} of {count} done', '{done} of {count} done', total).format(
                done=project.tasks_done, count=total) if total else _(
                    'Write what this project needs and tick it when you have it.'))
        shown = (project.key, [(task.id, task.text) for task in project.tasks])
        if shown != self._tasks_shown:
            self._tasks_shown = shown
            self._mark_drop()
            while (row := self.tasks_list.get_row_at_index(0)) is not self.task_entry:
                self.tasks_list.remove(row)
            self.checks, self.move_buttons = {}, {}
            for position, task in enumerate(project.tasks):
                self.tasks_list.insert(
                    self._task_row(task, position, total), position)
        # A tick alone keeps the rows, and with them the keyboard focus.
        for position, task in enumerate(project.tasks):
            self.checks[task.id].set_active(task.done)
            row = self.tasks_list.get_row_at_index(position)
            if task.done:
                row.add_css_class('dim-label')
            else:
                row.remove_css_class('dim-label')

    def _task_row(self, task, position, total):
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER)
        check.connect('toggled', self._on_tick, task.id)
        row = Adw.ActionRow(title=GLib.markup_escape_text(task.text))
        row.add_prefix(check)
        row.set_activatable_widget(check)
        self.checks[task.id] = check
        if total > 1:
            handle = Gtk.Image.new_from_icon_name(
                'io.github.t00m.MiAZ-drag-handle-symbolic')
            handle.add_css_class('dim-label')
            handle.set_tooltip_text(_('Drag to move the task'))
            handle.set_cursor(Gdk.Cursor.new_from_name('grab'))
            row.add_prefix(handle)
            self._add_drag(handle, row, task.id)
            self._add_move_buttons(row, task, position, total)
        move = []
        if position > 0:
            move.append((_('Move up'), 'task-up', task.id))
        if position < total - 1:
            move.append((_('Move down'), 'task-down', task.id))
        self._add_menu(row, [[(_('Edit…'), 'task-edit', task.id)], move,
                             [(_('Delete'), 'task-delete', task.id)]])
        return row

    def _add_move_buttons(self, row, task, position, total):
        buttons = []
        for icon, label, action, possible in (
                ('move-up', _('Move up'), 'task-up', position > 0),
                ('move-down', _('Move down'), 'task-down', position < total - 1)):
            button = Gtk.Button(icon_name=f'io.github.t00m.MiAZ-{icon}-symbolic',
                                tooltip_text=label, valign=Gtk.Align.CENTER,
                                sensitive=possible)
            button.add_css_class('flat')
            # Not an action name: that would turn the button on by itself.
            button.connect('clicked', lambda _b, name=action:
                           self.actions.activate_action(
                               name, GLib.Variant('s', task.id)))
            buttons.append(button)
        box = Gtk.Box(valign=Gtk.Align.CENTER)
        for button in buttons:
            box.append(button)
        row.add_suffix(box)
        self.move_buttons[task.id] = tuple(buttons)

    def _fill_documents(self, project, members, items):
        self._clear(self.documents_list)
        lost = project.lost(items)
        if members:
            text = ngettext('{count} document', '{count} documents',
                            len(members)).format(count=len(members))
        else:
            text = _('Add documents here, or from the Documents page with Ctrl+P.')
        self._describe(self.documents_group, text)
        for name in lost:
            row = self._row(name, _('Not in the repository any more: renamed or '
                                    'deleted outside MiAZ'),
                            'io.github.t00m.MiAZ-dialog-warning-symbolic', 'warning')
            self._add_menu(row, [[(_('Find it…'), 'lost-find', name),
                                  (_('Forget it'), 'lost-forget', name)]])
            self._activate_with(row, 'lost-find', name)
            self.documents_list.append(row)
        for item in members[:MAX_ROWS]:
            self.documents_list.append(self._document_row(item))
        if len(members) > MAX_ROWS:
            row = Adw.ActionRow(title=_('Show all of them in Documents'))
            row.set_activatable(True)
            row.set_action_name('project.show')
            self.documents_list.append(row)
        self.documents_list.set_visible(bool(members or lost))

    def _document_row(self, item):
        parts = [item.date_dsc or item.date, item.sentby_dsc or item.sentby_id,
                 item.purpose_dsc or item.purpose]
        row = self._row(item.subtitle or item.id,
                        ' · '.join(part for part in parts if part),
                        filetype_icon(filetype_family(item.extension)), None)
        row.set_tooltip_text(item.id)
        entries = [[(_('Open document'), 'doc-open', item.id),
                    (_('Show in Documents'), 'doc-show', item.id),
                    (_('Rename…'), 'doc-rename', item.id)],
                   [(_('Remove from the project'), 'doc-remove', item.id)]]
        self._add_menu(row, entries)
        self._activate_with(row, 'doc-open', item.id)
        return row

    def _fill_notes(self, project):
        """The project's own notes, then those of its documents."""
        self._clear(self.notes_list)
        own, others = self.service.notes(project)
        written = without_ocr(others)
        hidden = len(others) - len(written)
        self.button_ocr.set_visible(hidden > 0)
        self.button_ocr.set_label(
            ngettext('Show {count} OCR text', 'Show {count} OCR texts',
                     hidden).format(count=hidden))
        if not self._show_ocr:
            others = written
        self.button_notes.set_visible(bool(own or others))
        if own or others:
            parts = []
            if own:
                parts.append(ngettext('{count} on the project',
                                      '{count} on the project',
                                      len(own)).format(count=len(own)))
            if others:
                parts.append(ngettext('{count} on its documents',
                                      '{count} on its documents',
                                      len(others)).format(count=len(others)))
            text = ', '.join(parts)
        else:
            text = _('Write here what concerns the whole project. The notes of '
                     'its documents are listed too.')
        self._describe(self.notes_group, text)
        for note in (own + others)[:MAX_ROWS]:
            self.notes_list.append(self._note_row(note))
        if len(own) + len(others) > MAX_ROWS:
            row = Adw.ActionRow(title=_('Show all of them in Notes'))
            row.set_activatable(True)
            row.set_action_name('project.show-notes')
            self.notes_list.append(row)
        self.notes_list.set_visible(bool(own or others))

    def _note_row(self, note):
        parts = [self.service.util.filename_date_human_simple(
            note.date[:10].replace('-', '')) or note.date[:10],
                 label_of(note.category), label_of(note.priority),
                 label_of(note.status)]
        if note.document_id:
            item = self.service.item_of(note.document_id)
            parts.insert(0, _('On {document}').format(
                document=item.subtitle or item.id))
        row = self._row(note.summary or _('(empty note)'),
                        ' · '.join(part for part in parts if part),
                        'io.github.t00m.MiAZ-view-pin-symbolic' if note.document_id
                        else 'io.github.t00m.MiAZ-project-symbolic', None)
        row.set_title_lines(2)
        row.set_tooltip_text(note.about)
        entries = [[(_('Open note'), 'note-open', note.path)],
                   [(_('Delete…'), 'note-delete', note.path)]]
        if note.document_id:
            entries.insert(1, [
                (_('Open document'), 'doc-open', note.document_id),
                (_('Show in Documents'), 'doc-show', note.document_id)])
        self._add_menu(row, entries)
        self._activate_with(row, 'note-open', note.path)
        return row

    def _fill_money(self, members):
        self._clear(self.money_list)
        totals = self.service.totals(members)
        for currency, income, expense, net in totals:
            row = Adw.ActionRow(title=GLib.markup_escape_text(net), subtitle=GLib.markup_escape_text(
                _('Income {income}, expenses {expense}').format(
                    income=income, expense=expense)))
            row.add_prefix(Gtk.Label(label=currency))
            self.money_list.append(row)
        self.money_group.set_visible(bool(totals))

    # Rows
    @staticmethod
    def _detailed(action, value):
        return Gio.Action.print_detailed_name(f'project.{action}',
                                              GLib.Variant('s', value))

    @staticmethod
    def _row(title, subtitle, icon, css):
        row = Adw.ActionRow(title=GLib.markup_escape_text(title),
                            subtitle=GLib.markup_escape_text(subtitle))
        row.set_subtitle_lines(2)
        image = Gtk.Image.new_from_icon_name(icon)
        if css:
            image.add_css_class(css)
        row.add_prefix(image)
        return row

    def _activate_with(self, row, action, value):
        row.set_activatable(True)
        row.set_detailed_action_name(self._detailed(action, value))

    def _add_menu(self, row, sections):
        """The actions of a row: behind its button, and on a right click."""
        menu = Gio.Menu()
        for entries in sections:
            section = Gio.Menu()
            for label, action, value in entries:
                section.append(label, self._detailed(action, value))
            menu.append_section(None, section)
        button = Gtk.MenuButton(icon_name='view-more-symbolic', menu_model=menu,
                                valign=Gtk.Align.CENTER,
                                tooltip_text=_('More actions'))
        button.add_css_class('flat')
        row.add_suffix(button)
        click = Gtk.GestureClick(button=Gdk.BUTTON_SECONDARY)
        click.connect('pressed', lambda *_a: button.popup())
        row.add_controller(click)

    def _on_status(self, dropdown, _pspec):
        project = self.service.get(self.key)
        if self._filling or project is None:
            return
        project.status = STATUSES[dropdown.get_selected()]
        self.service.store.save(project)
