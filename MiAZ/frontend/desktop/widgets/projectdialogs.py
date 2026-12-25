# pylint: disable=E1101

# File: projectdialogs.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The forms of a project: details, rules, expected documents, copy, export

import os
from dataclasses import replace
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.icons import PROJECT_ICONS, project_icon
from MiAZ.backend.projectexport import export_project
from MiAZ.backend.projectnotes import without_ocr
from MiAZ.backend.projects import (ARCHIVED, DONE, NOT_NEEDED, OPEN, WAITING,
                                   Expected, Project, ProjectError,
                                   clause_from_query, clause_like, concept_words,
                                   expected_id, label_like, new_from,
                                   rule_matches, shift_title)
from MiAZ.backend.query import DATE_ALL, DATE_NONE, DATE_RANGE
from MiAZ.backend.util import date_is_valid
from MiAZ.frontend.desktop.widgets.dateentry import MiAZDateEntry

# Clause field, the vocabulary its values come from, and what it is called.
VOCABULARY_FIELDS = (
    ('sentby', 'SentBy', _('Sent by')),
    ('sentto', 'SentTo', _('Sent to')),
    ('purpose', 'Purpose', _('Purpose')),
    ('group', 'Group', _('Group')),
    ('country', 'Country', _('Country')),
)

# Where a document keeps the value of a clause field.
ITEM_FIELDS = {'sentby': 'sentby_id', 'sentto': 'sentto_id',
               'purpose': 'purpose', 'group': 'group', 'country': 'country'}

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


SHIFTS = (
    (12, _('One year later')),
    (6, _('Six months later')),
    (3, _('Three months later')),
    (1, _('One month later')),
    (0, _('The same dates')),
)

# The same steps, as how often a project comes back.
REPEATS = (
    (0, _('Never')),
    (12, _('Every year')),
    (6, _('Every six months')),
    (3, _('Every three months')),
    (1, _('Every month')),
)

# From this many days before, a date asks for attention.
SOON_DAYS = 14

WIDTH = 480

# Names listed under a form. The rest are counted.
MAX_NAMES = 50


def due_text(expected, days) -> str:
    """A date to meet: the deadline, or an expected document by its name."""
    left = deadline_text(days)
    if expected is None:
        return left
    return _('{label}: {left}').format(label=expected.label, left=left)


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


def describe_clause(service, clause) -> str:
    """A clause in words: every part of it has to be true."""
    parts = []
    for name, config_name, label in VOCABULARY_FIELDS:
        value = clause.get(name)
        if value:
            known = service.app.get_config(config_name).load_used()
            parts.append(f'{label}: {known.get(value) or value}')
    if clause.get('concept'):
        parts.append(_('Concept has “{text}”').format(text=clause['concept']))
    if clause.get('search'):
        parts.append(_('Any field has “{text}”').format(text=clause['search']))
    if clause.get('date_mode') == DATE_NONE:
        parts.append(_('No date'))
    elif clause.get('date_mode', DATE_ALL) == DATE_RANGE:
        parts.append(show_range(service, clause.get('date_since'),
                                clause.get('date_until')))
    return ' · '.join(part for part in parts if part)


def _present(service, dialog, widget_name):
    service.app.add_widget(widget_name, dialog)
    dialog.present(service.app.get_dialog_parent())
    return dialog


def _scrolled(*children, footer=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18,
                  margin_start=6, margin_end=6, margin_top=6, margin_bottom=6)
    for child in children:
        box.append(child)
    scroll = Gtk.ScrolledWindow(vexpand=True, hexpand=True)
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_child(box)
    if footer is None:
        return scroll
    # Always in sight: it answers what the form is being filled for.
    outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    outer.append(scroll)
    outer.append(footer)
    return outer


def _position(choices, months) -> int:
    """Where a number of months is in a list of (months, label)."""
    return next((index for index, (value, _label) in enumerate(choices)
                 if value == months), 0)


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
    """Title, icon, period, deadline, how often it comes back, description."""

    def __init__(self, service, project, on_changed, start_from=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, vexpand=True)
        self._on_changed = on_changed
        self.icon = project_icon(project.icon)

        first = Adw.PreferencesGroup()
        self.row_title = Adw.EntryRow(title=_('Title'), text=project.title)
        self.row_title.connect('changed', self._changed)
        self.row_title.set_activates_default(True)
        self.row_title.add_prefix(self._build_icon_button())
        first.add(self.row_title)
        self.row_start = None
        if start_from:
            self.row_start = Adw.ComboRow(
                title=_('Start from'),
                subtitle=_('Its rule and its expected documents, not its documents'),
                model=Gtk.StringList.new([_('Nothing')] + start_from))
            self.row_start.connect('notify::selected', self._changed)
            first.add(self.row_start)

        dates = Adw.PreferencesGroup(title=_('Dates'),
                                     description=_('All of them can stay empty.'))
        self.row_from = DateRow(service, _('Period from'), project.period_from, self._changed)
        self.row_to = DateRow(service, _('Period to'), project.period_to, self._changed)
        self.row_deadline = DateRow(service, _('Deadline'), project.deadline, self._changed)
        for row in (self.row_from, self.row_to, self.row_deadline):
            dates.add(row)
        self.row_repeat = Adw.ComboRow(
            title=_('Repeats'),
            subtitle=_('MiAZ offers the next one when this one is done'),
            model=Gtk.StringList.new([label for _months, label in REPEATS]))
        self._repeat = project.repeat
        self.row_repeat.set_selected(_position(REPEATS, project.repeat))
        self.row_repeat.connect('notify::selected', self._on_repeat)
        dates.add(self.row_repeat)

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

    def _on_icon(self, _button, name, popover):
        self.icon = name
        self.icon_button.set_icon_name(name)
        popover.popdown()

    def _on_repeat(self, row, _pspec):
        self._repeat = REPEATS[row.get_selected()][0]
        self._changed()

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
                'period_from': self.row_from.get(), 'period_to': self.row_to.get(),
                'deadline': self.row_deadline.get(), 'repeat': self._repeat,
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
            fields['rule'], fields['expected'] = template.rule, template.expected
            if fields['icon'] == PROJECT_ICONS[0]:
                fields['icon'] = template.icon
            for name in ('period_from', 'period_to', 'deadline', 'repeat'):
                fields[name] = fields[name] or getattr(template, name)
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


# Rules

class NameList(Gtk.ScrolledWindow):
    """The documents a form is about, by name. A number alone hides that a
    description is too wide."""

    def __init__(self):
        super().__init__(max_content_height=96, propagate_natural_height=True,
                         visible=False)
        self.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.names = []
        self._box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.set_child(self._box)

    def fill(self, names):
        names = sorted(names, reverse=True)
        if names == self.names:
            return
        self.names = names
        while (child := self._box.get_first_child()) is not None:
            self._box.remove(child)
        for name in names[:MAX_NAMES]:
            self._append(name, tooltip=name)
        more = len(names) - MAX_NAMES
        if more > 0:
            self._append(ngettext('and {count} more', 'and {count} more',
                                  more).format(count=more))
        self.set_visible(bool(names))

    def _append(self, text, tooltip=None):
        label = Gtk.Label(label=text, xalign=0.0, tooltip_text=tooltip,
                          ellipsize=Pango.EllipsizeMode.MIDDLE)
        label.add_css_class('caption')
        self._box.append(label)


def _footer(label, names):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.append(label)
    box.append(names)
    return box


def _document_button(service, on_chosen):
    """Fills a form from a document of the repository."""
    button = Gtk.Button(label=_('Start from a document…'), halign=Gtk.Align.START)
    button.connect('clicked', lambda *_a: ask_document(
        service, _('Start from a document'), on_chosen))
    return button


class ClauseForm(Gtk.Box):
    """What a document has to be like. Used for the rule of a project and for
    an expected document."""

    def __init__(self, service, clause, on_changed, dates=True):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.service = service
        self._on_changed = on_changed
        self._muted = False
        # Parts of the clause the form has no row for are kept as they are.
        self._kept = {}
        self.group = Adw.PreferencesGroup()
        self._combos = {}
        self._example = None
        # The value the example document has, one click away.
        self.buttons = {}
        # Its words, as switches for the text of the concept.
        self.words = {}
        for name, config_name, label in VOCABULARY_FIELDS:
            known = service.app.get_config(config_name).load_used()
            codes = [''] + sorted(known, key=lambda code, known=known: (
                known[code] or code).casefold())
            row = Adw.ComboRow(title=label)
            row.set_expression(Gtk.PropertyExpression.new(
                Gtk.StringObject, None, 'string'))
            row.set_enable_search(True)
            row.set_search_match_mode(Gtk.StringFilterMatchMode.SUBSTRING)
            self._combos[name] = [row, codes, known]
            self._fill_combo(name)
            row.connect('notify::selected', self._changed)
            button = Gtk.Button(label=_('Use'), valign=Gtk.Align.CENTER, visible=False)
            button.add_css_class('flat')
            button.connect('clicked', self._on_use, name)
            row.add_suffix(button)
            self.buttons[name] = button
            self.group.add(row)
        self.row_concept = Adw.EntryRow(title=_('Concept has this text'))
        self.row_search = Adw.EntryRow(title=_('Any field has this text'))
        for row in (self.row_concept, self.row_search):
            row.connect('changed', self._changed)
            self.group.add(row)
        self.row_since = self.row_until = None
        if dates:
            self.row_since = DateRow(service, _('Dated from'), '', self._changed)
            self.row_until = DateRow(service, _('Dated until'), '', self._changed)
            self.group.add(self.row_since)
            self.group.add(self.row_until)
        self.words_label = Gtk.Label(
            label=_('Words of its concept. Press one to ask for it:'),
            xalign=0.0, wrap=True, visible=False)
        self.words_label.add_css_class('dim-label')
        self.words_box = Adw.WrapBox(child_spacing=6, line_spacing=6, visible=False)
        self.append(self.words_label)
        self.append(self.words_box)
        self.append(self.group)
        self.set(clause)

    def _fill_combo(self, name):
        row, codes, known = self._combos[name]
        row.set_model(Gtk.StringList.new(
            [_('Any')] + [known.get(code) or code for code in codes[1:]]))

    def combo(self, name):
        return self._combos[name][0]

    def _choose(self, name, value):
        row, codes, _known = self._combos[name]
        if value not in codes:
            codes.append(value)
            self._fill_combo(name)
        row.set_selected(codes.index(value))

    def set_example(self, item, dated=True):
        """Show what this document has, beside what is asked."""
        self._example = item
        for name, (row, _codes, known) in self._combos.items():
            value = getattr(item, ITEM_FIELDS[name])
            row.set_subtitle(GLib.markup_escape_text(
                _('This document: {value}').format(value=known.get(value) or value)
                if value else ''))
        self.words = {}
        self.words_box.remove_all()
        for word in concept_words(item, dated):
            button = Gtk.ToggleButton(label=word)
            button.connect('toggled', self._on_word, word)
            self.words[word] = button
            self.words_box.append(button)
        self.words_label.set_visible(bool(self.words))
        self.words_box.set_visible(bool(self.words))
        self._sync_example()

    def _on_use(self, _button, name):
        self._choose(name, getattr(self._example, ITEM_FIELDS[name]))

    def _on_word(self, button, word):
        if self._muted:
            return
        self.row_concept.set_text(word if button.get_active() else '')

    def _sync_example(self):
        """The buttons follow the form, however it was changed."""
        if self._example is None:
            return
        for name, button in self.buttons.items():
            row, codes, _known = self._combos[name]
            value = getattr(self._example, ITEM_FIELDS[name])
            selected = row.get_selected()
            chosen = codes[selected] if selected < len(codes) else ''
            button.set_visible(bool(value) and chosen != value)
        muted, self._muted = self._muted, True
        text = self.row_concept.get_text().strip().upper()
        for word, button in self.words.items():
            button.set_active(word.upper() == text)
        self._muted = muted

    def set(self, clause):
        self._muted = True
        try:
            for name in self._combos:
                self._choose(name, clause.get(name, ''))
            self.row_concept.set_text(clause.get('concept', ''))
            self.row_search.set_text(clause.get('search', ''))
            if self.row_since is not None:
                self.row_since.entry.set_text(clause.get('date_since') or '')
                self.row_until.entry.set_text(clause.get('date_until') or '')
            shown = {'concept', 'search', 'date_mode', 'date_since', 'date_until',
                     *self._combos}
            self._kept = {key: value for key, value in clause.items()
                          if key not in shown}
            if clause.get('date_mode') == DATE_NONE:
                self._kept['date_mode'] = DATE_NONE
        finally:
            self._muted = False
        self._changed()

    def _changed(self, *_args):
        if not self._muted:
            self._sync_example()
            self._on_changed()

    def is_valid(self) -> bool:
        if self.row_since is None:
            return True
        since, until = self.row_since.get(), self.row_until.get()
        return (self.row_since.is_valid() and self.row_until.is_valid()
                and not (since and until and since > until))

    def get(self) -> dict:
        """The clause, {} when nothing is asked."""
        clause = dict(self._kept)
        for name, (row, codes, _known) in self._combos.items():
            if row.get_selected() != Gtk.INVALID_LIST_POSITION and codes[row.get_selected()]:
                clause[name] = codes[row.get_selected()]
        for name, row in (('concept', self.row_concept), ('search', self.row_search)):
            if row.get_text().strip():
                clause[name] = row.get_text().strip()
        if self.row_since is not None and (self.row_since.get() or self.row_until.get()):
            clause['date_mode'] = DATE_RANGE
            for name, row in (('date_since', self.row_since), ('date_until', self.row_until)):
                if row.get():
                    clause[name] = row.get()
        return clause


def current_filters(service):
    """(clause of the sidebar filters, a remark or ''). The project filter is
    not one of them: a project is not defined by another one."""
    query = service.workspace.get_query() if service.workspace else None
    if query is None:
        return {}, ''
    remark = ''
    try:
        return clause_from_query(query), remark
    except ProjectError as error:
        if error.reason == ProjectError.EMPTY_RULE:
            return {}, _('No filter is set in the sidebar.')
        remark = _('The date filter moves with today, so it was left out. '
                   'Set the dates here if they matter.')
    try:
        return clause_from_query(replace(query, date_mode=DATE_ALL)), remark
    except ProjectError:
        return {}, remark


def ask_clause(service, project, position=None, document=None):
    """Add a clause to the rule, or change the one at this position. A new one
    may start from a document. The dialog says who joins and who leaves before
    anything is written."""
    clause = project.rule[position] if position is not None else {}
    label = Gtk.Label(xalign=0.0, wrap=True)
    remark = Gtk.Label(xalign=0.0, wrap=True, visible=False)
    remark.add_css_class('dim-label')
    names = NameList()
    form = None

    def new_rule():
        rule = list(project.rule)
        if position is None:
            return rule + [form.get()]
        rule[position] = form.get()
        return rule

    def sync():
        if form is None:
            return
        found = form.get()
        ready = bool(found) and form.is_valid()
        dialog.set_response_enabled('apply', ready)
        if not ready:
            label.set_text(_('Say at least one thing about the documents.'))
            names.fill([])
            return
        items = service.index.documents()
        matching = sum(1 for item in items if rule_matches([found], item))
        joining, leaving = compare(project, new_rule(), items)
        label.set_text(' '.join((
            ngettext('{count} document matches.', '{count} documents match.',
                     matching).format(count=matching),
            ngettext('{count} joins the project,', '{count} join the project,',
                     len(joining)).format(count=len(joining)),
            ngettext('{count} leaves it.', '{count} leave it.',
                     len(leaving)).format(count=len(leaving)))))
        names.fill(joining)

    def start_from(name):
        item = service.item_of(name)
        form.set_example(item)
        form.set(clause_like(item, project))
        remark.set_visible(False)

    def use_filters(*_args):
        found, text = current_filters(service)
        if found:
            form.set(found)
        remark.set_text(text)
        remark.set_visible(bool(text))

    button = Gtk.Button(label=_('Use the filters of the sidebar'),
                        halign=Gtk.Align.START)
    button.connect('clicked', use_filters)
    button_document = _document_button(service, start_from)
    starts = Adw.WrapBox(child_spacing=6, line_spacing=6)
    starts.append(button_document)
    starts.append(button)
    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    dialog = service.srvdlg.show_action(
        title=_('Documents that belong'),
        body=_('Every document like this is in the project, the ones you add '
               'later too.'),
        widget=_scrolled(starts, remark, holder, footer=_footer(label, names)), width=WIDTH, height=640)
    dialog.set_response_label('apply', _('Save'))
    form = ClauseForm(service, clause, sync)
    holder.append(form)
    dialog.form = form
    dialog.label = label
    dialog.names = names
    dialog.button_document = button_document
    dialog.use_filters = use_filters
    if document is not None:
        start_from(document)
    elif position is None:
        found, _text = current_filters(service)
        if found:
            use_filters()

    def on_response(_dialog, response):
        if response == 'apply':
            service.store.set_rule(project.key, new_rule())
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-rule-dialog')


def compare(project, rule, items):
    """(names that join, names that leave) when this becomes the rule."""
    before, after = project.matcher(), replace(project, rule=rule).matcher()
    joining, leaving = [], []
    for item in items:
        was, will = bool(before(item)), bool(after(item))
        if will and not was:
            joining.append(item.id)
        elif was and not will:
            leaving.append(item.id)
    return joining, leaving


def ask_remove_clause(service, project, position):
    """Drop a clause. The documents only it brought in can stay by hand."""
    rule = [clause for index, clause in enumerate(project.rule) if index != position]
    _joining, leaving = compare(project, rule, service.index.documents())
    if not leaving:
        service.store.set_rule(project.key, rule)
        return None
    dialog = Adw.AlertDialog(
        heading=_('Remove this rule?'),
        body=ngettext('{count} document is in the project only because of it.',
                      '{count} documents are in the project only because of it.',
                      len(leaving)).format(count=len(leaving)))
    dialog.add_response('cancel', _('Cancel'))
    dialog.add_response('drop', _('Let them leave'))
    dialog.add_response('keep', _('Keep them'))
    dialog.set_response_appearance('keep', Adw.ResponseAppearance.SUGGESTED)
    dialog.set_close_response('cancel')

    def on_response(_dialog, response):
        if response in ('drop', 'keep'):
            service.store.set_rule(project.key, rule,
                                   keep=leaving if response == 'keep' else ())
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-remove-rule-dialog')


# Expected documents

def ask_expected(service, project, expected=None, document=None):
    """Add or change an expected document. A new one may start from a document
    like it, last year's for instance."""
    group = Adw.PreferencesGroup()
    row = Adw.EntryRow(title=_('What it is'), text=expected.label if expected else '')
    row.set_activates_default(True)
    group.add(row)
    due = DateRow(service, _('Needed by'), expected.due if expected else '',
                  lambda: sync())
    group.add(due)
    count = Gtk.Label(xalign=0.0, wrap=True)
    names = NameList()
    form = None
    filled = ''

    def sync(*_args):
        if form is None:
            return
        dialog.set_response_enabled(
            'apply', bool(row.get_text().strip()) and due.is_valid())
        clause = form.get()
        if not clause:
            count.set_text(_('Without a description MiAZ suggests nothing, and '
                             'you choose the document yourself.'))
            names.fill([])
            return
        fits = project.expected_matcher(Expected('', '', [clause]))
        found = [item.id for item in service.index.documents() if fits(item)]
        text = ngettext('{count} document looks like this.',
                        '{count} documents look like this.',
                        len(found)).format(count=len(found))
        if len(found) > 1:
            text += ' ' + _('Only one can be the expected document.')
        count.set_text(text)
        names.fill(found)

    def start_from(name):
        nonlocal filled
        item = service.item_of(name)
        form.set_example(item, dated=False)
        form.set(clause_like(item))
        # A name somebody typed stays.
        if row.get_text().strip() in ('', filled):
            filled = label_like(item)
            row.set_text(filled)

    title = Gtk.Label(label=_('How MiAZ recognises it'), xalign=0.0)
    title.add_css_class('heading')
    hint = Gtk.Label(label=_('Optional. Only documents inside the period of the '
                             'project are suggested.'), xalign=0.0, wrap=True)
    hint.add_css_class('dim-label')
    holder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    button_document = _document_button(service, start_from)
    dialog = service.srvdlg.show_action(
        title=_('Expected document'),
        widget=_scrolled(group, title, hint, button_document, holder,
                         footer=_footer(count, names)), width=WIDTH, height=640)
    dialog.set_response_label('apply', _('Save'))
    row.connect('changed', sync)
    form = ClauseForm(service, expected.rule[0] if expected and expected.rule else {},
                      sync, dates=False)
    holder.append(form)
    dialog.form = form
    dialog.row = row
    dialog.due = due
    dialog.names = names
    dialog.button_document = button_document
    dialog.start_from = start_from
    if document is not None:
        start_from(document)

    def on_response(_dialog, response):
        if response != 'apply':
            return
        clause = form.get()
        # A second clause has no place in the form. It is kept.
        rest = expected.rule[1:] if expected else []
        rule = ([clause] if clause else []) + rest
        label = row.get_text().strip()
        if expected is None:
            used = [item.id for item in project.expected]
            project.expected.append(Expected(expected_id(label, used), label,
                                             rule, due=due.get()))
        else:
            expected.label, expected.rule, expected.due = label, rule, due.get()
        service.store.save(project)
    dialog.connect('response', on_response)
    sync()
    return _present(service, dialog, 'project-expected-dialog')


def ask_not_needed(service, project, expected):
    entry = Adw.EntryRow(title=_('Why (optional)'), text=expected.reason)
    entry.set_activates_default(True)
    group = Adw.PreferencesGroup()
    group.add(entry)
    dialog = service.srvdlg.show_action(
        title=_('Not needed'), body=GLib.markup_escape_text(expected.label),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Not needed'))
    dialog.entry = entry

    def on_response(_dialog, response):
        if response == 'apply':
            expected.state, expected.document = NOT_NEEDED, ''
            expected.reason = entry.get_text().strip()
            service.store.save(project)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-not-needed-dialog')


def ask_document(service, title, on_chosen, suggested=()):
    """Pick one document of the repository."""
    from MiAZ.frontend.desktop.widgets.notesallview import DocumentPicker
    suggested = list(suggested)
    names = suggested + sorted(
        (item.id for item in service.index.documents() if item.id not in suggested),
        reverse=True)
    picker = DocumentPicker(names, suggested)
    dialog = service.srvdlg.show_action(title=title, widget=picker,
                                        width=640, height=520)
    dialog.set_response_label('apply', _('Choose'))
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
    """The next one like this: same rule and expected documents, dates moved."""
    items = service.documents(project)
    group = Adw.PreferencesGroup()
    first = _position(SHIFTS, project.repeat) if project.repeat else 0
    title = Adw.EntryRow(title=_('Title'), text=shift_title(project.title, SHIFTS[first][0]))
    title.set_activates_default(True)
    shift = Adw.ComboRow(title=_('Dates'),
                         subtitle=_('Period, deadline and the dates of its rule'),
                         model=Gtk.StringList.new([label for _months, label in SHIFTS]))
    shift.set_selected(first)
    linked = {expected.document for expected in project.expected}
    loose = [item for item in items if item.id not in linked]
    expect = Adw.SwitchRow(
        title=_('Expect the other documents again'),
        subtitle=ngettext('{count} document that is not in the checklist',
                          '{count} documents that are not in the checklist',
                          len(loose)).format(count=len(loose)))
    # With no checklist yet, this year's documents are the best one there is.
    expect.set_active(not project.expected)
    expect.set_visible(bool(loose))
    for row in (title, shift, expect):
        group.add(row)
    dialog = service.srvdlg.show_action(
        title=_('Copy as new project'),
        body=_('The new project starts without documents, and every expected '
               'one is missing again.'), widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Create'))
    dialog.rows = (title, shift, expect)

    def on_shift(*_args):
        title.set_text(shift_title(project.title, SHIFTS[shift.get_selected()][0]))
    shift.connect('notify::selected', on_shift)
    title.connect('changed', lambda *_a: dialog.set_response_enabled(
        'apply', bool(title.get_text().strip())))

    def on_response(_dialog, response):
        if response != 'apply':
            return
        again = loose if expect.get_visible() and expect.get_active() else ()
        months = SHIFTS[shift.get_selected()][0]
        copy = new_from(project, '', '', months, expect_members=again)
        created = service.store.create(
            title.get_text().strip(), icon=copy.icon, period_from=copy.period_from,
            period_to=copy.period_to, deadline=copy.deadline, rule=copy.rule,
            expected=copy.expected, repeat=copy.repeat)
        if created is None:
            _not_saved(service)
            return
        if months:
            # The next one exists, so it is not offered again.
            project.successor = created.key
            service.store.save(project)
        if on_created is not None:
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
        body=_('Its rule, dates and expected documents, without its documents. '
               'New project offers it in every repository.'),
        widget=group, width=WIDTH)
    dialog.set_response_label('apply', _('Save'))
    dialog.entry = entry

    def on_response(_dialog, response):
        title = entry.get_text().strip()
        if response == 'apply' and title:
            if service.templates.add_template(project, title):
                service.srvdlg.show_toast(_('Template saved'))
            else:
                _not_saved(service)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-template-dialog')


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
                      'project, its rule and its checklist are lost.',
                      'Its {count} documents stay in the repository. The '
                      'project, its rule and its checklist are lost.',
                      count).format(count=count), widget=tick)
    dialog.tick = tick

    def on_response(_dialog, response):
        if (response == 'apply' and service.store.delete(project.key)
                and tick is not None and tick.get_active()):
            srvnotes.delete_project_notes(project.key)
    dialog.connect('response', on_response)
    return _present(service, dialog, 'project-delete-dialog')


def ask_export(service, project):
    """A ZIP file or a folder, with an index of what is in and what is not."""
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
        body=ngettext('{count} document, and an index that also lists what is '
                      'missing.', '{count} documents, and an index that also '
                      'lists what is missing.', count).format(count=count),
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
