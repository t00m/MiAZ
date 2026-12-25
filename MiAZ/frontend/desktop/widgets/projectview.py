# pylint: disable=E1101

# File: projectview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: One project: what is missing, what belongs, what is in it

from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.icons import filetype_family, filetype_icon
from MiAZ.backend.notes import label_of, suggest_documents
from MiAZ.backend.projectnotes import without_ocr
from MiAZ.backend.projects import (BY_HAND, BY_RULE, EXPECTED_OPEN, MISSING,
                                   NOT_NEEDED, RECEIVED, STATUSES, SUGGESTED,
                                   days_until, rule_matches)
from MiAZ.frontend.desktop.widgets import projectdialogs as dialogs

# Rows are widgets, not a list view. A project is 10 to 40 documents; a rule
# that takes a thousand is seen on the Documents page.
MAX_ROWS = 100

STATE_ICONS = {
    RECEIVED: ('io.github.t00m.MiAZ-ok-symbolic', 'success', _('Received')),
    SUGGESTED: ('io.github.t00m.MiAZ-dialog-question-symbolic', 'accent', _('Suggested')),
    MISSING: ('io.github.t00m.MiAZ-dialog-warning-symbolic', 'warning', _('Missing')),
    NOT_NEEDED: ('io.github.t00m.MiAZ-list-remove-symbolic', 'dim-label', _('Not needed')),
}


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
                ('add-expected', lambda project: dialogs.ask_expected(self.service, project)),
                ('add-rule', lambda project: dialogs.ask_clause(self.service, project)),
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
                ('doc-keep', lambda project, name: self.service.store.add(project.key, [name])),
                ('doc-remove', self._on_remove_document),
                ('doc-rule', lambda project, name: dialogs.ask_clause(
                    self.service, project, document=name)),
                ('doc-expect', lambda project, name: dialogs.ask_expected(
                    self.service, project, document=name)),
                ('note-open', self._on_open_note),
                ('note-delete', self._on_delete_note),
                ('lost-find', self._on_find_lost),
                ('lost-forget', self._on_forget_lost),
                ('expected-choose', self._on_choose_expected),
                ('expected-accept', self._on_accept),
                ('expected-not-needed', self._with_expected(dialogs.ask_not_needed)),
                ('expected-missing', self._on_missing_again),
                ('expected-edit', self._with_expected(dialogs.ask_expected)),
                ('expected-delete', self._on_delete_expected),
                ('rule-edit', lambda project, index: dialogs.ask_clause(
                    self.service, project, int(index))),
                ('rule-remove', lambda project, index: dialogs.ask_remove_clause(
                    self.service, project, int(index)))):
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

    def _with_expected(self, ask):
        def handler(project, expected_id):
            expected = project.get_expected(expected_id)
            if expected is not None:
                ask(self.service, project, expected)
        return handler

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
        item = self.service.item_of(name)
        by_rule = BY_RULE in project.reasons(item)
        self.service.store.remove(project.key, [item])
        text = (_('Removed. Its rule will not bring it back.') if by_rule
                else _('Removed from the project'))
        self.service.srvdlg.show_toast(
            text, timeout=6, button_label=_('Undo'),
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

    def _on_choose_expected(self, project, expected_id):
        expected = project.get_expected(expected_id)
        if expected is None:
            return
        fits = project.expected_matcher(expected)
        fitting = [item.id for item in self.service.index.documents() if fits(item)]
        dialogs.ask_document(
            self.service, expected.label,
            lambda name: self.service.store.link(project.key, expected_id, name),
            fitting)

    def _on_accept(self, project, expected_id):
        name = project.suggestions(self.service.index.documents()).get(expected_id)
        if name is not None:
            self.service.store.link(project.key, expected_id, name)

    def _on_missing_again(self, project, expected_id):
        expected = project.get_expected(expected_id)
        if expected is not None:
            expected.state, expected.document, expected.reason = EXPECTED_OPEN, '', ''
            self.service.store.save(project)

    def _on_delete_expected(self, project, expected_id):
        expected = project.get_expected(expected_id)
        if expected is None:
            return
        position = project.expected.index(expected)
        project.expected.remove(expected)
        self.service.store.save(project)

        def undo():
            current = self.service.get(project.key)
            if current is not None and current.get_expected(expected_id) is None:
                current.expected.insert(position, expected)
                self.service.store.save(current)
        self.service.srvdlg.show_toast(
            _('{label} is no longer expected').format(label=expected.label),
            timeout=6, button_label=_('Undo'), on_button=undo)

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
        self.expected_list, self.expected_group = self._add_group(
            _('Expected documents'), _('Add…'), 'project.add-expected')
        self.progress = Gtk.ProgressBar(margin_top=6, margin_bottom=6)
        self.progress.update_property([Gtk.AccessibleProperty.LABEL],
                                      [_('Expected documents')])
        self.expected_group.insert_child_after(
            self.progress, self.expected_group.get_first_child())
        self.documents_list, self.documents_group = self._add_group(
            _('Documents'), _('Add…'), 'project.add-document')
        self.notes_list, self.notes_group = self._add_group(
            _('Notes'), _('Add…'), 'project.add-note')
        self.notes_group.append(self._build_notes_footer())
        self.money_list, self.money_group = self._add_group(_('Income and expenses'))
        self.rule_list, self.rule_group = self._add_group(
            _('Rule'), _('Add…'), 'project.add-rule')

        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(self.header)
        self.banner_next = Adw.Banner(
            title=_('This project is over and it repeats.'),
            button_label=_('Create the next one…'))
        self.banner_next.connect('button-clicked', lambda *_a: (
            self.actions.activate_action('copy', None)))
        toolbar.add_top_bar(self.banner_next)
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
        self.banner_next.set_revealed(self.service.store.next_is_due(project))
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

        self._fill_expected(project, items)
        self._fill_documents(project, members, items)
        self._fill_notes(project)
        self._fill_money(members)
        self._fill_rule(project, items)

    @staticmethod
    def _clear(listbox):
        while (row := listbox.get_row_at_index(0)) is not None:
            listbox.remove(row)

    def _fill_expected(self, project, items):
        self._clear(self.expected_list)
        progress = project.progress()
        self.progress.set_visible(progress.total > 0)
        self.progress.set_fraction(progress.fraction)
        if not progress.total:
            self._describe(self.expected_group, _(
                'List what this project needs, and MiAZ says what is missing.'))
            self.expected_list.set_visible(False)
            return
        parts = [ngettext('{received} of {total} received',
                          '{received} of {total} received', progress.total).format(
                              received=progress.received, total=progress.total)]
        if progress.not_needed:
            parts.append(ngettext('{count} not needed', '{count} not needed',
                                  progress.not_needed).format(count=progress.not_needed))
        parts.append(ngettext('{count} missing', '{count} missing',
                              progress.missing).format(count=progress.missing)
                     if progress.missing else _('nothing missing'))
        self._describe(self.expected_group, ', '.join(parts))
        suggestions = project.suggestions(items)
        present = {item.id for item in items}
        for expected in project.expected:
            self.expected_list.append(self._expected_row(
                expected, suggestions.get(expected.id), present))
        self.expected_list.set_visible(True)

    def _expected_row(self, expected, suggestion, present):
        state = expected.state
        if state not in (RECEIVED, NOT_NEEDED):
            state = SUGGESTED if suggestion else MISSING
        icon, css, label = STATE_ICONS[state]
        subtitle = {RECEIVED: expected.document, SUGGESTED: suggestion,
                    NOT_NEEDED: expected.reason}.get(state) or ''
        if state == RECEIVED and expected.document not in present:
            icon, css, label = STATE_ICONS[MISSING]
            label = _('Its document is not in the repository any more')
        if state in (MISSING, SUGGESTED) and expected.due:
            label = _('{state}, needed by {date}, {left}').format(
                state=label, date=dialogs.show_date(self.service, expected.due),
                left=dialogs.deadline_text(days_until(expected.due)))
        row = self._row(expected.label,
                        f'{label}: {subtitle}' if subtitle else label, icon, css)

        document = expected.document if state == RECEIVED else suggestion
        entries = []
        if state == SUGGESTED:
            button = Gtk.Button(label=_('Accept'), valign=Gtk.Align.CENTER)
            button.set_detailed_action_name(
                self._detailed('expected-accept', expected.id))
            row.add_suffix(button)
        if document:
            entries.append([(_('Open document'), 'doc-open', document),
                            (_('Show in Documents'), 'doc-show', document)])
        change = [(_('Choose document…'), 'expected-choose', expected.id)]
        if state != NOT_NEEDED:
            change.append((_('Not needed…'), 'expected-not-needed', expected.id))
        if state in (RECEIVED, NOT_NEEDED):
            change.append((_('Mark as missing'), 'expected-missing', expected.id))
        entries.append(change)
        entries.append([(_('Edit…'), 'expected-edit', expected.id),
                        (_('Remove from the list'), 'expected-delete', expected.id)])
        self._add_menu(row, entries)
        if document:
            self._activate_with(row, 'doc-open', document)
        else:
            self._activate_with(row, 'expected-choose', expected.id)
        return row

    def _fill_documents(self, project, members, items):
        self._clear(self.documents_list)
        lost = project.lost(items)
        reasons = project.matcher()
        if members:
            text = ngettext('{count} document', '{count} documents',
                            len(members)).format(count=len(members))
        else:
            text = _('Add documents here, from the Documents page with Ctrl+P, '
                     'or say below which ones belong.')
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
            self.documents_list.append(
                self._document_row(project, item, reasons(item)))
        if len(members) > MAX_ROWS:
            row = Adw.ActionRow(title=_('Show all of them in Documents'))
            row.set_activatable(True)
            row.set_action_name('project.show')
            self.documents_list.append(row)
        self.documents_list.set_visible(bool(members or lost))

    def _document_row(self, project, item, reasons):
        parts = [item.date_dsc or item.date, item.sentby_dsc or item.sentby_id,
                 item.purpose_dsc or item.purpose]
        expected = project.filled_by(item.id)
        if expected is not None:
            parts.append(_('Expected: {label}').format(label=expected.label))
        row = self._row(item.subtitle or item.id,
                        ' · '.join(part for part in parts if part),
                        filetype_icon(filetype_family(item.extension)), None)
        row.set_tooltip_text(item.id)
        if BY_HAND not in reasons:
            how = Gtk.Label(label=_('By its rule'), valign=Gtk.Align.CENTER)
            how.add_css_class('dim-label')
            how.add_css_class('caption')
            row.add_suffix(how)
        entries = [[(_('Open document'), 'doc-open', item.id),
                    (_('Show in Documents'), 'doc-show', item.id),
                    (_('Rename…'), 'doc-rename', item.id)],
                   [],
                   [(_('Add others like this…'), 'doc-rule', item.id),
                    (_('Expect one like this…'), 'doc-expect', item.id)]]
        if BY_HAND not in reasons:
            entries[1].append((_('Keep in the project whatever its name'),
                               'doc-keep', item.id))
        entries[1].append((_('Remove from the project'), 'doc-remove', item.id))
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

    def _fill_rule(self, project, items):
        self._clear(self.rule_list)
        if project.rule:
            text = _('A document like any of these is in the project, the ones '
                     'you add later too.')
        else:
            text = _('Describe them once, by sender or purpose for instance, and '
                     'MiAZ puts them in the project for you.')
        excluded = len(project.excluded)
        if excluded:
            text += ' ' + ngettext('{count} document was taken out by hand.',
                                   '{count} documents were taken out by hand.',
                                   excluded).format(count=excluded)
        self._describe(self.rule_group, text)
        for position, clause in enumerate(project.rule):
            matching = sum(1 for item in items
                           if rule_matches([clause], item))
            row = self._row(dialogs.describe_clause(self.service, clause),
                            ngettext('{count} document', '{count} documents',
                                     matching).format(count=matching),
                            'io.github.t00m.MiAZ-filter-symbolic', None)
            self._add_menu(row, [[(_('Edit…'), 'rule-edit', str(position)),
                                  (_('Remove…'), 'rule-remove', str(position))]])
            self._activate_with(row, 'rule-edit', str(position))
            self.rule_list.append(row)
        self.rule_list.set_visible(bool(project.rule))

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
