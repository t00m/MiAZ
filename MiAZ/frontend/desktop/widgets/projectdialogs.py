# pylint: disable=E1101

# File: projectdialogs.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The forms of a project: details, tasks, copy, export

import os
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.icons import PROJECT_ICONS, project_icon
from MiAZ.backend.projectexport import export_project
from MiAZ.backend.projectnotes import without_ocr
from MiAZ.backend.projects import (ARCHIVED, DONE, OPEN, WAITING, Project,
                                   new_from, shift_title)
from MiAZ.backend.util import date_is_valid
from MiAZ.frontend.desktop.widgets.dateentry import MiAZDateEntry

STATUS_LABELS = {
    OPEN: _('Open'),
    WAITING: _('Waiting'),
    DONE: _('Done'),
    ARCHIVED: _('Archived'),
}


def deadline_text(days) -> str:
    """The deadline, the way a person counts it."""
    if days is None:
        return ''
    if days == 0:
        return _('due today')
    if days > 0:
        return ngettext('{count} day left', '{count} days left', days).format(count=days)
    return ngettext('{count} day late', '{count} days late', -days).format(count=-days)


# From this many days before, a date asks for attention.
SOON_DAYS = 14

WIDTH = 480


def show_date(service, value) -> str:
    return service.util.filename_date_human_simple(value) or value


def show_range(service, since, until) -> str:
    if since and until:
        return _('{since} to {until}').format(
            since=show_date(service, since), until=show_date(service, until))
    if since:
        return _('from {date}').format(date=show_date(service, since))
    if until:
        return _('until {date}').format(date=show_date(service, until))
    return ''


def _present(service, dialog, widget_name):
    service.app.add_widget(widget_name, dialog)
    dialog.present(service.app.get_dialog_parent())
    return dialog


def _scrolled(*children):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                  margin_start=6, margin_end=6, margin_top=6, margin_bottom=6)
    for child in children:
        box.append(child)
    scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_child(box)
    return scroll


class DateRow(Adw.ActionRow):
    """A date that may be left empty."""

    def __init__(self, service, title, value='', on_changed=None):
        super().__init__(title=title)
        self.entry = MiAZDateEntry(service.app, show_label=False)
        self.entry.set_valign(Gtk.Align.CENTER)
        self.entry.set_text(value)
        self.add_suffix(self.entry)
        self._on_changed = on_changed
        self.entry.connect('date-changed', self._changed)

    def _changed(self, *_args):
        if self.is_valid():
            self.remove_css_class('error')
        elif len(self.entry.get_text()) == 8:
            self.add_css_class('error')
        if self._on_changed is not None:
            self._on_changed()

    def get(self) -> str:
        return self.entry.get_text().strip()

    def is_valid(self) -> bool:
        return not self.get() or date_is_valid(self.get())


class DetailsForm(Gtk.Box):
    """Title, icon, category, period, deadline, description."""

    def __init__(self, service, project, on_changed, start_from=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        self._on_changed = on_changed
        self._store = service.store
        self.icon = project_icon(project.icon)

        first = Adw.PreferencesGroup()
        self.row_title = Adw.EntryRow(title=_('Title'), text=project.title)
        self.row_title.connect('changed', self._changed)
        self.row_title.set_activates_default(True)
        self.row_title.add_prefix(self._build_icon_button())
        first.add(self.row_title)
        self.row_category = Adw.EntryRow(title=_('Category'), text=project.category)
        self.row_category.set_activates_default(True)
        known = self._store.categories()
        if known:
            self.row_category.add_suffix(self._build_category_button(known))
        first.add(self.row_category)
        self.row_start = None
        if start_from:
            self.row_start = Adw.ComboRow(
                title=_('Start from'),
                subtitle=_('A template you saved'),
                model=Gtk.StringList.new([_('Nothing')] + start_from))
            self.row_start.connect('notify::selected', self._changed)
            first.add(self.row_start)

        dates = Adw.PreferencesGroup(title=_('Dates'),
                                     description=_('All of them can stay empty.'))
        self.row_from = DateRow(service, _('Start'), project.period_from, self._changed)
        self.row_to = DateRow(service, _('End'), project.period_to, self._changed)
        self.row_deadline = DateRow(service, _('Deadline'), project.deadline, self._changed)
        for row in (self.row_from, self.row_to, self.row_deadline):
            dates.add(row)

        # `notes` in the file, from before a project could have real ones.
        text = Adw.PreferencesGroup(title=_('Description'))
        self.description = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                  top_margin=9, bottom_margin=9,
                                  left_margin=9, right_margin=9)
        self.description.get_buffer().set_text(project.notes)
        self.description.update_property([Gtk.AccessibleProperty.LABEL],
                                         [_('Description')])
        frame = Gtk.Frame(child=self.description)
        self.description.set_size_request(-1, 90)
        text.add(frame)
        self.append(_scrolled(first, dates, text))

    def _build_icon_button(self):
        self.icon_button = Gtk.MenuButton(icon_name=self.icon, valign=Gtk.Align.CENTER,
                                          tooltip_text=_('Choose an icon'))
        self.icon_button.add_css_class('flat')
        flow = Gtk.FlowBox(max_children_per_line=5, min_children_per_line=5,
                           selection_mode=Gtk.SelectionMode.NONE)
        popover = Gtk.Popover(child=flow)
        for name in PROJECT_ICONS:
            button = Gtk.Button(icon_name=name)
            button.add_css_class('flat')
            button.connect('clicked', self._on_icon, name, popover)
            flow.append(button)
        self.icon_button.set_popover(popover)
        return self.icon_button

    def _build_category_button(self, known):
        """The categories there are already, to choose instead of typing."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        popover = Gtk.Popover(child=Gtk.ScrolledWindow(
            child=box, hscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_height=True, propagate_natural_width=True,
            max_content_height=240))
        for name in known:
            button = Gtk.Button(child=Gtk.Label(label=name, xalign=0.0))
            button.add_css_class('flat')
            button.connect('clicked', self._on_category, name, popover)
            box.append(button)
        self.category_choices = box
        button = Gtk.MenuButton(icon_name='pan-down-symbolic', popover=popover,
                                valign=Gtk.Align.CENTER,
                                tooltip_text=_('Choose a category'))
        button.add_css_class('flat')
        return button

    def _on_category(self, _button, name, popover):
        self.row_category.set_text(name)
        popover.popdown()

    def _on_icon(self, _button, name, popover):
        self.icon = name
        self.icon_button.set_icon_name(name)
        popover.popdown()

    def _changed(self, *_args):
        self._on_changed()

    def is_valid(self) -> bool:
        since, until = self.row_from.get(), self.row_to.get()
        return (bool(self.row_title.get_text().strip())
                and all(row.is_valid() for row in (self.row_from, self.row_to,
                                                   self.row_deadline))
                and not (since and until and since > until))

    def values(self) -> dict:
        buffer = self.description.get_buffer()
        return {'title': self.row_title.get_text().strip(), 'icon': self.icon,
                'category': self._store.spell_category(self.row_category.get_text()),
                'period_from': self.row_from.get(), 'period_to': self.row_to.get(),
                'deadline': self.row_deadline.get(),
                'notes': buffer.get_text(*buffer.get_bounds(), False).strip()}


def ask_new(service, on_created=None):
    """Create a project, blank or with the shape of a template."""
    templates = service.templates.all()
    form = DetailsForm(service, Project(key=''), lambda: sync(),
                       start_from=[item.title for item in templates])
    dialog = service.srvdlg.show_action(title=_('New project'), widget=form,
                                        width=WIDTH, height=600)
    dialog.set_response_label('apply', _('Create'))
    dialog.form = form

    def sync():
        dialog.set_response_enabled('apply', form.is_valid())

    def on_response(_dialog, response):
        if response != 'apply':
            return
        fields = form.values()
        chosen = form.row_start.get_selected() if form.row_start is not None else 0
        if chosen:
            template = new_from(templates[chosen - 1], '', '')
            fields['tasks'] = template.tasks
            for name in ('notes', 'category'):
                fields[name] = fields[name] or getattr(template, name)
            if fields['icon'] == PROJECT_ICONS[0]:
                fields['icon'] = template.icon
        project = service.store.create(**fields)
        if project is None:
            _not_saved(service)
        elif on_created is not None:
            on_created(project.key)
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-new-dialog')


def ask_details(service, project):
    form = DetailsForm(service, project, lambda: sync())
    dialog = service.srvdlg.show_action(title=_('Edit project'), widget=form,
                                        width=WIDTH, height=600)
    dialog.set_response_label('apply', _('Save'))
    dialog.form = form

    def sync():
        dialog.set_response_enabled('apply', form.is_valid())

    def on_response(_dialog, response):
        if response == 'apply':
            for name, value in form.values().items():
                setattr(project, name, value)
            if not service.store.save(project):
                _not_saved(service)
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-details-dialog')


def _not_saved(service):
    service.srvdlg.show_error(
        title=_('The project could not be saved'),
        body=_('Check that the repository folder can be written to.'))


def ask_task(service, project, task):
    """Change the text of a task."""
    entry = Adw.EntryRow(title=_('Task'), text=task.text)
    entry.set_activates_default(True)
    group = Adw.PreferencesGroup()
    group.add(entry)
    dialog = service.srvdlg.show_action(title=_('Edit task'), widget=group,
                                        width=WIDTH)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry = entry
    entry.connect('changed', lambda *_a: dialog.set_response_enabled(
        'apply', bool(entry.get_text().strip())))

    def on_response(_dialog, response):
        text = entry.get_text().strip()
        if response == 'apply' and text:
            task.text = text
            service.store.save(project)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-task-dialog')


def ask_category_name(service, name):
    """Rename a category in all its projects."""
    entry = Adw.EntryRow(title=_('Category'), text=name)
    entry.set_activates_default(True)
    group = Adw.PreferencesGroup()
    group.add(entry)
    count = len(service.store.in_category(name))
    dialog = service.srvdlg.show_action(
        title=_('Rename category'),
        body=ngettext('It changes in {count} project. The name of another '
                      'category joins both.',
                      'It changes in {count} projects. The name of another '
                      'category joins both.', count).format(count=count),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry = entry
    entry.connect('changed', lambda *_a: dialog.set_response_enabled(
        'apply', bool(entry.get_text().strip())))

    def on_response(_dialog, response):
        if response == 'apply':
            service.store.rename_category(name, entry.get_text())
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-category-dialog')


def ask_category_projects(service, category=''):
    """Tick the projects of a category. Without one, name a new one too."""
    projects = sorted(service.store.all(), key=lambda project: (
        not category or project.category != category, bool(project.category),
        project.category.casefold(), project.title.casefold()))
    before = {project.key for project in projects
              if category and project.category == category}
    entry = Adw.EntryRow(title=_('Category'), text=category)
    listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE,
                          valign=Gtk.Align.START)
    listbox.add_css_class('boxed-list')
    checks = {}
    for project in projects:
        # Its own category goes without saying.
        parts = [project.category if project.key not in before else '',
                 STATUS_LABELS[ARCHIVED] if project.status == ARCHIVED else '']
        check = Gtk.CheckButton(valign=Gtk.Align.CENTER, active=project.key in before)
        row = Adw.ActionRow(
            title=GLib.markup_escape_text(project.title),
            subtitle=GLib.markup_escape_text(' · '.join(filter(None, parts))))
        row.add_prefix(check)
        row.set_activatable_widget(check)
        listbox.append(row)
        checks[project.key] = check
    children = [listbox]
    if not category:
        entry.set_activates_default(True)
        group = Adw.PreferencesGroup()
        group.add(entry)
        children.insert(0, group)
    dialog = service.srvdlg.show_action(
        title=(_('Projects in {category}').format(category=category)
               if category else _('New category')),
        body=_('A project has one category. Ticking one that is in another '
               'category moves it here.'),
        widget=_scrolled(*children), width=WIDTH, height=600)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry, dialog.checks = entry, checks

    def ticked():
        return {key for key, check in checks.items() if check.get_active()}

    def sync(*_args):
        # A category exists only while a project has it.
        dialog.set_response_enabled('apply', bool(category) or bool(
            entry.get_text().strip() and ticked()))
    entry.connect('changed', sync)
    for check in checks.values():
        check.connect('toggled', sync)

    def on_response(_dialog, response):
        if response != 'apply':
            return
        # Only what was changed here: the rest is left as it is.
        chosen = ticked()
        if not service.store.choose_category(entry.get_text(), chosen - before,
                                             leaving=before - chosen):
            _not_saved(service)
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-category-projects-dialog')


def ask_document(service, title, on_chosen, suggested=(), hint='', action=''):
    """Pick one document of the repository, the `suggested` ones first."""
    from MiAZ.frontend.desktop.widgets.notesallview import DocumentPicker
    suggested = list(suggested)
    names = suggested + sorted(
        (item.id for item in service.index.documents() if item.id not in suggested),
        reverse=True)
    picker = DocumentPicker(names, suggested, hint=hint)
    dialog = service.srvdlg.show_action(title=title, widget=picker,
                                        width=640, height=520)
    dialog.set_response_label('apply', action or _('Choose'))
    dialog.picker = picker

    def sync(*_args):
        dialog.set_response_enabled('apply', picker.get_document() is not None)
    picker.selection.connect('notify::selected', sync)

    def on_response(_dialog, response):
        document = picker.get_document()
        if response == 'apply' and document is not None:
            on_chosen(document)
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-document-dialog')


# A whole project

def ask_copy(service, project, on_created=None):
    """The next one like this: same tasks, no documents."""
    group = Adw.PreferencesGroup()
    later = Adw.SwitchRow(
        title=_('One year later'),
        subtitle=_('Moves the dates, and the years in the title and the tasks'))
    dated = any((project.period_from, project.period_to, project.deadline))
    later.set_active(dated or shift_title(project.title, 12) != project.title)

    def months():
        return 12 if later.get_active() else 0
    title = Adw.EntryRow(title=_('Title'), text=shift_title(project.title, months()))
    title.set_activates_default(True)
    group.add(title)
    group.add(later)
    dialog = service.srvdlg.show_action(
        title=_('Copy as new project'),
        body=_('The new project has the same description and tasks, none of '
               'them done, and no documents or notes.'),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Create'))
    dialog.rows = (title, later)

    later.connect('notify::active', lambda *_a: title.set_text(
        shift_title(project.title, months())))
    title.connect('changed', lambda *_a: dialog.set_response_enabled(
        'apply', bool(title.get_text().strip())))

    def on_response(_dialog, response):
        if response != 'apply':
            return
        copy = new_from(project, '', '', months())
        created = service.store.create(
            title.get_text().strip(), icon=copy.icon, category=copy.category,
            notes=copy.notes,
            period_from=copy.period_from, period_to=copy.period_to,
            deadline=copy.deadline, tasks=copy.tasks)
        if created is None:
            _not_saved(service)
        elif on_created is not None:
            on_created(created.key)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-copy-dialog')


def ask_template(service, project):
    entry = Adw.EntryRow(title=_('Name of the template'), text=project.title)
    entry.set_activates_default(True)
    group = Adw.PreferencesGroup()
    group.add(entry)
    dialog = service.srvdlg.show_action(
        title=_('Save as template'),
        body=_('Its description and its tasks, without dates, documents or notes. '
               'New project offers it in every repository.'),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry = entry
    entry.connect('changed', lambda *_a: dialog.set_response_enabled(
        'apply', bool(entry.get_text().strip())))

    def save(title):
        if service.templates.add_template(project, title):
            service.srvdlg.show_toast(_('Template saved'))
        else:
            _template_not_saved(service)

    def on_response(_dialog, response):
        title = entry.get_text().strip()
        if response != 'apply' or not title:
            return
        known = service.templates.named(title)
        if known is None:
            save(title)
        else:
            _ask_replace_template(service, known, lambda: save(title))
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-template-dialog')


def _template_not_saved(service):
    service.srvdlg.show_error(
        title=_('The template could not be saved'),
        body=_('Check that the MiAZ folder in your home can be written to.'))


def _ask_replace_template(service, template, on_replace):
    dialog = service.srvdlg.show_confirmation(
        title=_('Replace template {title}?').format(
            title=GLib.markup_escape_text(template.title)),
        body=_('There is a template with this name already. The projects made '
               'from it do not change.'),
        confirm_label=_('Replace'))
    dialog.connect('response', lambda _dialog, response: (
        on_replace() if response == 'apply' else None))
    return _present(service, dialog, 'project-template-replace-dialog')


class TemplateList(Adw.Bin):
    """Every template, each with a way to rename it and to delete it."""

    def __init__(self, service):
        super().__init__(vexpand=True)
        self.service = service
        self.rows = {}
        self.listbox = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE,
                                   valign=Gtk.Align.START)
        self.listbox.add_css_class('boxed-list')
        empty = Adw.StatusPage(
            title=_('No templates yet'),
            description=_('Choose Save as template… in the menu of a project.'))
        empty.add_css_class('compact')
        self.stack = Gtk.Stack()
        self.stack.add_named(_scrolled(self.listbox), 'list')
        self.stack.add_named(empty, 'empty')
        # Its own messages: those of the window are behind the dialog.
        self.overlay = Adw.ToastOverlay(child=self.stack)
        self.set_child(self.overlay)
        self.refresh()

    def refresh(self, focus=None):
        """List them again. `focus` is the position that gets the keyboard."""
        self.listbox.remove_all()
        self.rows = {}
        for template in self.service.templates.all():
            row = self._build_row(template)
            self.listbox.append(row)
            self.rows[template.key] = row
        self.stack.set_visible_child_name('list' if self.rows else 'empty')
        if focus is not None and self.rows:
            rows = list(self.rows.values())
            rows[min(focus, len(rows) - 1)].button_rename.grab_focus()

    def _build_row(self, template):
        count = len(template.tasks)
        parts = [template.category, ngettext('{count} task', '{count} tasks',
                                             count).format(count=count)]
        row = Adw.ActionRow(
            title=GLib.markup_escape_text(template.title),
            subtitle=GLib.markup_escape_text(' · '.join(filter(None, parts))))
        row.add_prefix(Gtk.Image.new_from_icon_name(project_icon(template.icon)))
        for name, icon, label, handler in (
                ('button_rename', 'document-edit', _('Rename…'), self._on_rename),
                ('button_delete', 'user-trash', _('Delete'), self._on_delete)):
            button = Gtk.Button(icon_name=f'io.github.t00m.MiAZ-{icon}-symbolic',
                                tooltip_text=label, valign=Gtk.Align.CENTER)
            button.add_css_class('flat')
            button.connect('clicked', lambda _b, run=handler: run(template))
            row.add_suffix(button)
            setattr(row, name, button)
        return row

    def _position(self, template):
        return list(self.rows).index(template.key)

    def _on_rename(self, template):
        ask_template_name(self.service, template, on_renamed=lambda: self.refresh(
            [one.key for one in self.service.templates.all()].index(template.key)))

    def _on_delete(self, template):
        position = self._position(template)
        if not self.service.templates.delete(template.key):
            _template_not_saved(self.service)
            return
        self.refresh(position)

        def undo(*_args):
            if self.service.templates.save(template):
                self.refresh(position)
            else:
                _template_not_saved(self.service)
        toast = Adw.Toast(title=_('Template deleted'), timeout=6,
                          button_label=_('Undo'))
        toast.connect('button-clicked', undo)
        self.overlay.add_toast(toast)
        self.toast = toast


def ask_template_name(service, template, on_renamed):
    entry = Adw.EntryRow(title=_('Name of the template'), text=template.title)
    entry.set_activates_default(True)
    group = Adw.PreferencesGroup()
    group.add(entry)
    dialog = service.srvdlg.show_action(title=_('Rename template'), widget=group,
                                        width=WIDTH)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry = entry

    def sync(*_args):
        taken = service.templates.named(entry.get_text()) not in (None, template)
        group.set_description(_('Another template has this name') if taken else None)
        dialog.set_response_enabled(
            'apply', bool(entry.get_text().strip()) and not taken)
    entry.connect('changed', sync)

    def on_response(_dialog, response):
        if response != 'apply':
            return
        if service.templates.rename(template.key, entry.get_text()):
            on_renamed()
        else:
            _template_not_saved(service)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-template-name-dialog')


def manage_templates(service):
    """The templates, to rename or delete them."""
    templates = TemplateList(service)
    dialog = service.srvdlg.show_noop(
        title=_('Project templates'),
        body=_('New project offers them under Start from, in every repository.'),
        widget=templates, width=WIDTH, height=480)
    dialog.templates = templates
    return _present(service, dialog, 'project-templates-dialog')


def ask_delete(service, project):
    count = len(service.documents(project))
    srvnotes = service.app.get_service('notes')
    notes = srvnotes.project_notes.count(project.key)
    # Kept unless the user says otherwise, as when a document is deleted.
    tick = None
    if notes:
        tick = Gtk.CheckButton(label=ngettext(
            'Also delete its {count} note', 'Also delete its {count} notes',
            notes).format(count=notes))
        tick.set_tooltip_text(_('The notes of its documents always stay'))
    dialog = service.srvdlg.show_confirmation(
        title=_('Delete project {title}?').format(
            title=GLib.markup_escape_text(project.title)),
        body=ngettext('Its {count} document stays in the repository. The '
                      'project and its tasks are lost.',
                      'Its {count} documents stay in the repository. The '
                      'project and its tasks are lost.',
                      count).format(count=count), widget=tick)
    dialog.tick = tick

    def on_response(_dialog, response):
        if (response == 'apply' and service.store.delete(project.key)
                and tick is not None and tick.get_active()):
            srvnotes.delete_project_notes(project.key)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-delete-dialog')


def ask_export(service, project):
    """A ZIP file or a folder, with an index."""
    count = len(service.documents(project))
    group = Adw.PreferencesGroup()
    form = Adw.ComboRow(title=_('As'), model=Gtk.StringList.new(
        [_('ZIP file'), _('Folder')]))
    readable = Adw.SwitchRow(title=_('Readable names'),
                             subtitle=_('Instead of the MiAZ filenames'), active=True)
    count_notes = len(_notes_to_export(service, project))
    notes = Adw.SwitchRow(
        title=_('Include notes'),
        subtitle=ngettext('{count} note, on the project or its documents, '
                          'without OCR text',
                          '{count} notes, on the project and its documents, '
                          'without OCR text', count_notes).format(count=count_notes))
    notes.set_visible(count_notes > 0)
    group.add(form)
    group.add(readable)
    group.add(notes)
    dialog = service.srvdlg.show_action(
        title=_('Export project'),
        body=ngettext('{count} document, and an index of them.',
                      '{count} documents, and an index of them.', count).format(count=count),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Export…'))
    dialog.rows = (form, readable, notes)

    def on_response(_dialog, response):
        if response == 'apply':
            _choose_target(service, project, form.get_selected() == 0,
                           readable.get_active(), notes.get_active())
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-export-dialog')


def _notes_to_export(service, project):
    own, others = service.notes(project)
    return without_ocr(own + others)


def _choose_target(service, project, as_zip, readable, with_notes):
    chooser = Gtk.FileDialog(title=_('Export project'), modal=True)
    name = project.title.replace('/', '_')
    chooser.set_initial_name(f'{name}.zip' if as_zip else name)
    if as_zip:
        zips = Gtk.FileFilter(name=_('ZIP files'))
        zips.add_suffix('zip')
        filters = Gio.ListStore(item_type=Gtk.FileFilter)
        filters.append(zips)
        chooser.set_filters(filters)

    def on_chosen(source, result):
        try:
            path = source.save_finish(result).get_path()
        except GLib.Error as error:
            service.log.debug(f'Project export cancelled: {error.message}')
            return
        if path:
            run_export(service, project, path, as_zip, readable, with_notes)
    chooser.save(service.app.get_dialog_parent(), None, on_chosen)


def run_export(service, project, path, as_zip, readable, with_notes=False):
    if as_zip and not path.lower().endswith('.zip'):
        path += '.zip'
    items = service.documents(project)
    docs = service.repository.docs
    notes = _notes_to_export(service, project) if with_notes else ()

    def work(report):
        failed = export_project(project, items, docs, path, readable,
                                report=report, notes=notes)
        done = len(items) - len(failed)
        text = ngettext('{count} document exported to {path}',
                        '{count} documents exported to {path}', done).format(
                            count=done, path=os.path.basename(path))
        if failed:
            text += '\n\n' + _('Could not be read:') + '\n' + '\n'.join(failed)
        return text
    return service.app.get_service('progress').run(work, _('Export project'))
