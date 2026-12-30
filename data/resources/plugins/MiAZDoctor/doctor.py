# pylint: disable=E1101

"""
# File: doctor.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Run every repository health check in one pass and repair the vocabulary
"""

import os
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import Pango
from gi.repository import Gtk

from MiAZ.backend.doctor import (
    NOTE, PROBLEM, WARNING, REASON_ALPHABETICAL, REASON_BAD_NAME,
    REASON_NO_NOTES, REASON_NUMBERED_COPY, REASON_UNKNOWN_VALUE,
    build_report, documents_for, summarise)
from MiAZ.backend.duplicates import find_duplicates
from MiAZ.backend.tasks import run_in_background
from MiAZ.backend.vocabhealth import FIELD_POSITION, is_unnamed
from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
    'Module':        'doctor',
    'Name':          'MiAZDoctor',
    'Loader':        'python',
    'Description':   _('Run every repository health check in one pass and repair the vocabulary'),
    'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
    'Copyright':     'Copyright © 2026 Tomás Vírseda',
    'Website':       'http://github.com/t00m/MiAZ',
    'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-doctor',
    'Category':      'Repository',
    'Subcategory':   'Health',
    'MenuEntries':   [
        ('run', _('Run repository health check')),
    ]
}

# How each severity is shown, and what it means.
SEVERITY = {
    PROBLEM: (_('Problems'), 'error',
              _('These stop documents being filed or found.')),
    WARNING: (_('Worth cleaning'), 'warning',
              _('Nothing is broken, but the repository is drifting.')),
    NOTE: (_('Notes'), 'dim-label',
           _('Tidying, whenever it suits.')),
}

# How many offenders to list under a finding before saying "and N more".
# Vocabulary findings are not capped: each value listed can be fixed in place.
SHOWN = 12

# Why another copy was not suggested, as the user reads it.
REASONS = {
    REASON_BAD_NAME: _('Its name is not seven fields starting with a date, so MiAZ cannot file it.'),
    REASON_UNKNOWN_VALUE: _('It uses a value missing from the vocabulary, so it would stay in Review.'),
    REASON_NO_NOTES: _('It has no notes, and the suggested copy has.'),
    REASON_NUMBERED_COPY: _('It is a numbered copy, made when an import found the name already taken.'),
    REASON_ALPHABETICAL: _('Nothing in the names decided it, so the first one in alphabetical order was chosen. Check which name is right before deleting.'),
}

# The checks whose items are vocabulary values, and so can be repaired here.
VOCABULARY_CHECKS = ('unknown-codes', 'undescribed-codes', 'unused-codes')


class Doctor(MiAZExtension):
    """Every repository health check in one pass, and the means to fix what
    can be fixed in place.

    The checks exist separately: duplicates in the review column, names in
    whether a document reaches the view at all. Running them one at a time
    answers "is this value described"; running them together answers "is
    this repository in good order", which is the question actually worth
    asking. The vocabulary is the part that can be repaired without leaving
    the report: a value nobody described gets a name here, a value nothing
    uses is removed here.
    """
    __gtype_name__ = 'MiAZDoctorPlugin'
    plugin = None

    def do_activate(self):
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')
        self.repository = self.app.get_service('repo')
        self._autorun_in_flight = False
        self._run_in_flight = False

        self.plugin.install_settings_group(self.build_settings)

        # Connected either way, and not only when the workspace is still
        # loading: the signal fires again on every repository switch, which is
        # what lets each repository be checked with its own setting.
        self.workspace = self.app.get_widget('workspace')
        self._startup_handler = self.workspace.connect('workspace-loaded',
                                                       self.startup)
        if self.workspace.is_loaded():
            self.startup()

    def do_deactivate(self):
        window = self.app.get_widget('doctor-dialog')
        if window is not None:
            window.close()
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        self.plugin.set_started(False)

    def startup(self, *args):
        if not self.plugin.started():
            self.plugin.install_menu_entries({'run': self.run})
            self.plugin.set_started(started=True)
        self.autorun()

    def build_settings(self):
        """The one thing there is to configure: check on opening, or not."""
        group = Adw.PreferencesGroup(
            title=_('Repository health'),
            description=_('What happens when this repository is opened'))
        row = Adw.SwitchRow(
            title=_('Check the repository when it opens'),
            subtitle=_('The check runs in the background. The report opens by '
                       'itself only when something is wrong.'))
        row.set_active(bool(self.plugin.get_config_key('autorun')))
        row.connect('notify::active', self._on_autorun_setting)
        group.add(row)
        return group

    def _on_autorun_setting(self, row, gparam):
        self.plugin.set_config_key('autorun', row.get_active())

    def autorun(self, *args):
        """Run the check the repository asked for when it was opened.

        The setting lives with the repository, so a switch reads the answer of
        the repository being opened rather than the one being left.
        """
        if not self.plugin.get_config_key('autorun'):
            return
        if self._autorun_in_flight:
            # A switch while the previous repository was still being examined.
            # That answer is about to be discarded, so this one waits for it.
            return
        self._autorun_in_flight = True
        run_in_background(self.examine,
                          on_done=self._on_autorun_examined,
                          on_error=self._on_autorun_failed,
                          name='doctor-autorun')

    def _on_autorun_failed(self, error):
        self._autorun_in_flight = False
        # Nobody asked for this one, so it does not get to raise a dialog.
        self.log.error(f"Startup health check failed: {error}")

    def _on_autorun_examined(self, report):
        """Show what the startup check found, as loudly as it deserves.

        A problem stops documents being filed or found, so the report opens.
        Anything else is drift worth cleaning whenever it suits, which is a
        toast and a button rather than a window in the way of the workspace.
        """
        self._autorun_in_flight = False
        if not report:
            self._remember_problems(report)
            self.srvdlg.show_toast(_('The repository is in good order'))
            return
        # The report opens by itself only for problems that are new since the
        # last check. Documents waiting in Review are a normal state, and a
        # window in front of the workspace on every launch for the same ones
        # taught people to close it unread.
        try:
            before = int(self.plugin.get_config_key('last-problems') or 0)
        except (TypeError, ValueError):
            before = 0
        self._remember_problems(report)
        if summarise(report)[PROBLEM] and self._problem_count(report) > before:
            self._show_report(report)
            return
        self.srvdlg.show_toast(
            self._verdict(report), timeout=6, button_label=_('Open'),
            on_button=lambda: self._show_report(report))

    def examine(self):
        """Read the repository and answer every check. Safe off the main loop.

        Hashing a thousand documents takes seconds, so nothing here touches a
        widget: the caller shows what comes back.
        """
        paths = self.util.get_files(self.repository.docs)
        filenames = [os.path.basename(path) for path in paths]

        empty, unreadable = [], []
        for path in paths:
            try:
                if os.path.getsize(path) == 0:
                    empty.append(os.path.basename(path))
            except OSError:
                unreadable.append(os.path.basename(path))

        vocabularies = {}
        for field in FIELD_POSITION:
            config = self.app.get_config(field)
            if config is not None:
                vocabularies[field] = config.load_used()

        # The scan reads every file in any same size group, so it never runs
        # on a remote repository. This path does not go through the workspace,
        # which has its own gate: find_duplicates is called here directly.
        repository = self.app.get_service('repo')
        remote = repository is not None and repository.remote
        duplicates = []
        if not remote:
            # find_duplicates answers per path, listing that path's twins. One
            # group of three would otherwise be reported three times, so the
            # paths are folded back into groups by their membership.
            twins = find_duplicates(paths)
            groups, seen = [], set()
            for path in sorted(twins):
                if path in seen:
                    continue
                group = sorted([path] + twins[path])
                seen.update(group)
                groups.append([os.path.basename(member) for member in group])
            duplicates = groups
        return build_report(filenames, vocabularies, duplicates=duplicates,
                            unreadable=unreadable, empty=empty,
                            duplicates_checked=not remote,
                            preferred=self._documents_with_notes(duplicates))

    def _documents_with_notes(self, groups):
        """The copies that have notes attached, so the suggestion keeps them.

        A note belongs to one name. Deleting the copy that carries it leaves
        the note behind, attached to nothing on screen.
        """
        notes = self.app.get_service('notes')
        store = getattr(notes, 'store', None)
        if store is None:
            return set()
        found = set()
        for group in groups:
            for name in group:
                try:
                    if store.has_notes(name):
                        found.add(name)
                except Exception as error:
                    self.log.debug(f"Could not read the notes of {name}: {error}")
        return found

    def run(self, *args):
        if self._run_in_flight:
            # A second click while the first check is still reading: one
            # report is coming, not two.
            return
        self._run_in_flight = True
        self.srvdlg.show_toast(_('Examining the repository…'))
        run_in_background(self.examine,
                          on_done=self._on_examined,
                          on_error=self._on_failed,
                          name='doctor',
                          label=_('Checking the repository'))

    def _on_failed(self, error):
        self._run_in_flight = False
        self.log.error(f"Health check failed: {error}")
        self.srvdlg.show_error(
            title=_('Health check failed'),
            body=GLib.markup_escape_text(str(error)))

    def _on_examined(self, report):
        self._run_in_flight = False
        self._remember_problems(report)
        window = self.app.get_widget('doctor-dialog')
        if not report and not (window is not None and window.get_visible()):
            self.srvdlg.show_toast(_('The repository is in good order'))
            return
        self._show_report(report)

    @staticmethod
    def _problem_count(report):
        return sum(finding.count for finding in report
                   if finding.severity == PROBLEM)

    def _remember_problems(self, report):
        self.plugin.set_config_key('last-problems', self._problem_count(report))

    def _show_report(self, report):
        """Put the report in a window of its own, beside the workspace.

        It used to be a dialog of fixed size in front of everything: Show
        closed it, and after any repair the counts were stale until the whole
        check ran again from the menu. The window stays open, Show leaves it
        there, and Check again reads the repository afresh.
        """
        window = self.app.get_widget('doctor-dialog')
        if window is None or not window.get_visible():
            window = self._build_window()
        self._fill_window(window, report)
        window.present()

    def _build_window(self):
        window = Adw.Window(application=self.app)
        window.set_title(_('Repository health'))
        window.set_default_size(820, 680)
        window.set_transient_for(self.app.get_widget('window'))
        window.set_hide_on_close(False)
        toolbar = Adw.ToolbarView()
        header = Adw.HeaderBar()
        title = Adw.WindowTitle(title=_('Repository health'))
        header.set_title_widget(title)
        again = Gtk.Button(label=_('Check Again'))
        again.set_tooltip_text(_('Read the repository again and update the report'))
        again.connect('clicked', self._on_check_again)
        header.pack_start(again)
        toolbar.add_top_bar(header)
        window.set_content(toolbar)
        window.miaz_title = title
        window.miaz_toolbar = toolbar
        window.miaz_again = again
        self.plugin.register_widget('doctor-dialog', window)
        self.plugin.register_widget('doctor-check-again', again)
        return window

    def _fill_window(self, window, report):
        window.miaz_title.set_subtitle(
            self._verdict(report) or _('The repository is in good order'))
        if report:
            content = self._build_page(report)
        else:
            content = Adw.StatusPage(
                icon_name='io.github.t00m.MiAZ-ok-symbolic',
                title=_('The repository is in good order'))
        window.miaz_toolbar.set_content(content)
        window.miaz_again.set_sensitive(True)

    def _on_check_again(self, button):
        if self._run_in_flight:
            return
        self._run_in_flight = True
        button.set_sensitive(False)
        run_in_background(self.examine,
                          on_done=self._on_examined,
                          on_error=self._on_failed,
                          name='doctor',
                          label=_('Checking the repository'))

    @staticmethod
    def _verdict(report):
        """One line saying what was found, counting the things, not the checks.

        Saying "1 problem" when the one problem is 31 badly named documents
        reads as though there were one document to fix.
        """
        counted = {PROBLEM: 0, WARNING: 0, NOTE: 0}
        for finding in report:
            counted[finding.severity] += finding.count
        parts = []
        if counted[PROBLEM]:
            parts.append(ngettext('{count} problem', '{count} problems',
                                  counted[PROBLEM]).format(count=counted[PROBLEM]))
        if counted[WARNING]:
            parts.append(ngettext('{count} thing worth cleaning',
                                  '{count} things worth cleaning',
                                  counted[WARNING]).format(count=counted[WARNING]))
        if counted[NOTE]:
            parts.append(ngettext('{count} note', '{count} notes',
                                  counted[NOTE]).format(count=counted[NOTE]))
        return ', '.join(parts)

    def _build_page(self, report):
        page = Adw.PreferencesPage()
        page.set_hexpand(True)
        page.set_vexpand(True)
        for severity in (PROBLEM, WARNING, NOTE):
            findings = [finding for finding in report if finding.severity == severity]
            if not findings:
                continue
            title, css, explanation = SEVERITY[severity]
            group = Adw.PreferencesGroup()
            group.set_title(title)
            group.set_description(explanation)
            for finding in findings:
                group.add(self._build_row(finding, css))
            page.add(group)
        return page

    def _build_row(self, finding, css):
        row = Adw.ExpanderRow()
        row.set_title(_(finding.summary))
        row.set_subtitle(_(finding.hint))
        count = Gtk.Label(label=str(finding.count))
        count.add_css_class(css)
        count.add_css_class('title-4')
        count.set_valign(Gtk.Align.CENTER)
        row.add_suffix(count)
        # A report nobody can act on is only half of one. Narrowing the view to
        # what a finding names is what turns it into work that can be done.
        if finding.documents:
            show = Gtk.Button(label=_('Show'))
            show.set_valign(Gtk.Align.CENTER)
            show.set_tooltip_text(
                ngettext('Show this document in the workspace',
                         'Show these {count} documents in the workspace',
                         len(finding.documents)).format(
                             count=len(finding.documents)))
            show.connect('clicked', self._on_show, finding)
            row.add_suffix(show)
        if finding.check in VOCABULARY_CHECKS:
            for field, code, count in finding.items:
                row.add_row(self._build_repair_row(finding.check, field, code, count))
        elif finding.check == 'duplicates':
            total = len(finding.items)
            self._duplicate_states = []
            if total > 1:
                every = Gtk.Button(label=_('Delete All Marked Copies'))
                every.add_css_class('destructive-action')
                every.set_valign(Gtk.Align.CENTER)
                every.set_tooltip_text(_('Delete every copy marked Will be deleted, '
                                         'in every group'))
                every.connect('clicked', self._on_delete_all_marked)
                row.add_suffix(every)
                self.plugin.register_widget('doctor-delete-all', every)
            for number, group in enumerate(finding.items, start=1):
                keep = finding.keep[number - 1] if finding.keep else group[0]
                reasons = finding.reasons[number - 1] if finding.reasons else {}
                for line in self._build_duplicate_group(number, total, group,
                                                        keep, reasons):
                    row.add_row(line)
        else:
            for text in self._describe(finding):
                line = Adw.ActionRow(use_markup=False)
                line.set_title(text)
                line.set_title_lines(1)
                row.add_row(line)
        return row

    def _build_repair_row(self, check, field, code, count):
        """One vocabulary value with what can be done about it: a name for
        a value that has none, removal for a value nothing uses."""
        row = Adw.ActionRow(use_markup=False)
        row.set_title(code)
        row.set_subtitle(ngettext('{field}, used by {count} document',
                                  '{field}, used by {count} documents',
                                  count).format(field=field, count=count)
                         if count else _('{field}, used by none').format(field=field))
        # A value is easier to name, or to judge, with its documents in view:
        # clicking the row shows them in the workspace.
        if count:
            row.set_activatable(True)
            row.set_tooltip_text(ngettext(
                'Show the document using this value',
                'Show the {count} documents using this value',
                count).format(count=count))
            row.connect('activated', self._on_show_value, field, code)
        if check == 'unused-codes':
            button = Gtk.Button(label=_('Remove'))
            button.add_css_class('destructive-action')
            button.set_valign(Gtk.Align.CENTER)
            button.connect('clicked', self._on_remove, field, code, row)
            row.add_suffix(button)
            return row
        entry = Gtk.Entry()
        entry.set_placeholder_text(_('Describe this value'))
        entry.set_valign(Gtk.Align.CENTER)
        entry.set_width_chars(28)
        description = self._description_of(field, code)
        if not is_unnamed(code, description):
            entry.set_text(description)
        button = Gtk.Button(label=_('Save'))
        button.set_valign(Gtk.Align.CENTER)
        button.connect('clicked', self._on_save, field, code, entry, row)
        entry.connect('activate', lambda *_: button.emit('clicked'))
        row.add_suffix(entry)
        row.add_suffix(button)
        return row

    def _build_duplicate_group(self, number, total, group, suggested, reasons=None):
        """One group of identical copies, as rows: a heading with the delete
        button, then one row per copy with a choice of which one stays.

        The finding used to be one line per group, the names joined with
        commas and cut to the width of the dialog, with "keep one and delete
        the rest" as the only guidance and nowhere to do it. Here each copy is
        on a line of its own, one is already chosen (the suggestion), every
        line says what will happen to that copy, and Open shows a copy before
        anything is deleted.
        """
        heading = Adw.ActionRow()
        heading.set_title(_('Group {number} of {total}').format(
            number=number, total=total))
        heading.set_subtitle(ngettext(
            '{count} identical copy', '{count} identical copies',
            len(group)).format(count=len(group)))
        delete = Gtk.Button(label=ngettext(
            'Delete the other copy', 'Delete the other {count} copies',
            len(group) - 1).format(count=len(group) - 1))
        delete.add_css_class('destructive-action')
        delete.set_valign(Gtk.Align.CENTER)
        heading.add_suffix(delete)

        notes = self._documents_with_notes([group])
        state = {'keep': suggested, 'rows': {}}
        leader = None
        for name in group:
            line = Adw.ActionRow()
            line.set_title(GLib.markup_escape_text(name))
            line.set_title_lines(0)
            choice = Gtk.CheckButton()
            choice.set_valign(Gtk.Align.CENTER)
            choice.set_tooltip_text(_('Keep this copy'))
            if leader is None:
                leader = choice
            else:
                choice.set_group(leader)
            choice.set_active(name == suggested)
            choice.connect('toggled', self._on_keep_toggled, name, state)
            line.add_prefix(choice)
            line.set_activatable_widget(choice)
            show = Gtk.Button.new_from_icon_name('document-open-symbolic')
            show.add_css_class('flat')
            show.set_valign(Gtk.Align.CENTER)
            show.set_tooltip_text(_('Open this copy'))
            show.connect('clicked', self._on_open_copy, name)
            # Info goes first so the open buttons stay in one column.
            if name == suggested and reasons:
                line.add_suffix(self._build_reason_button(reasons))
            line.add_suffix(show)
            state['rows'][name] = (line, choice, name == suggested, name in notes)
        self._describe_choice(state)
        delete.connect('clicked', self._on_delete_copies, heading, state)
        state['heading'] = heading
        state['delete'] = delete
        if hasattr(self, '_duplicate_states'):
            self._duplicate_states.append(state)
        return [heading] + [row for row, *_rest in state['rows'].values()]

    @staticmethod
    def _build_reason_button(reasons):
        """An info button that says why this copy was suggested over the others."""
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(12)
        box.set_margin_bottom(12)
        box.set_margin_start(12)
        box.set_margin_end(12)
        title = Gtk.Label(label=_('Why this copy?'), xalign=0)
        title.add_css_class('heading')
        box.append(title)
        for name in sorted(reasons):
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            label = Gtk.Label(label=name, xalign=0, wrap=True)
            label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)  # Long names have no spaces
            label.set_max_width_chars(50)
            label.add_css_class('caption-heading')
            why = Gtk.Label(label=REASONS.get(reasons[name], ''), xalign=0, wrap=True)
            why.set_max_width_chars(50)
            item.append(label)
            item.append(why)
            box.append(item)
        popover = Gtk.Popover()
        popover.set_child(box)
        button = Gtk.MenuButton()
        button.set_icon_name('help-about-symbolic')
        button.add_css_class('flat')
        button.set_valign(Gtk.Align.CENTER)
        button.set_tooltip_text(_('Why this copy was suggested'))
        button.set_popover(popover)
        return button

    @staticmethod
    def _describe_choice(state):
        """Say on every copy what Delete will do to it."""
        for name, (row, _choice, suggested, has_notes) in state['rows'].items():
            if name == state['keep']:
                text = _('Kept') if not suggested else _('Kept (suggested)')
            else:
                text = _('Will be deleted')
            if has_notes:
                text = _('{state}. Has notes').format(state=text)
            row.set_subtitle(text)

    def _on_keep_toggled(self, button, name, state):
        if not button.get_active():
            return
        state['keep'] = name
        self._describe_choice(state)

    def _on_open_copy(self, button, name):
        actions = self.app.get_service('actions')
        if actions is not None:
            actions.document_display(name)

    def _on_delete_copies(self, button, heading, state):
        """Ask, then delete every copy of the group but the one kept."""
        keep = state['keep']
        others = [name for name in state['rows'] if name != keep]
        if not others:
            return
        listing = '\n'.join(GLib.markup_escape_text(name) for name in others)
        body = ngettext(
            'This copy will be moved to the Trash:\n\n{names}\n\n'
            '<b>{keep}</b> stays in the repository.',
            'These copies will be moved to the Trash:\n\n{names}\n\n'
            '<b>{keep}</b> stays in the repository.',
            len(others)).format(names=listing,
                                keep=GLib.markup_escape_text(keep))
        # A note belongs to one name; deleting that copy would leave it
        # attached to nothing. Offer to carry the notes over to the kept copy.
        with_notes = [name for name in others if state['rows'][name][3]]
        move_notes = None
        if with_notes:
            move_notes = Gtk.CheckButton(label=ngettext(
                'Move the notes of the deleted copy to the kept one',
                'Move the notes of the deleted copies to the kept one',
                len(with_notes)))
            move_notes.set_active(True)
            self.app.add_widget('doctor-move-notes', move_notes)
        dialog = self.srvdlg.show_confirmation(
            title=ngettext('Delete {count} copy?', 'Delete {count} copies?',
                           len(others)).format(count=len(others)),
            body=body, widget=move_notes, confirm_label=_('Delete'))
        dialog.connect('response', self._on_delete_copies_response,
                       heading, state, others, with_notes, move_notes)
        self.app.add_widget('doctor-delete-dialog', dialog)
        # Over the health window, where the button is, not the main window
        # behind it: there the question is hidden and easy to miss.
        dialog.present(button.get_root() or self.app.get_dialog_parent())

    def _on_delete_all_marked(self, button):
        """One confirmation for every group, instead of one per group."""
        plan = []
        for state in getattr(self, '_duplicate_states', []):
            if not state['delete'].get_sensitive():
                continue
            others = [name for name in state['rows'] if name != state['keep']]
            if others:
                plan.append((state, others))
        count = sum(len(others) for _state, others in plan)
        if not count:
            return
        with_notes = [name for state, others in plan for name in others
                      if state['rows'][name][3]]
        move_notes = None
        if with_notes:
            move_notes = Gtk.CheckButton(label=ngettext(
                'Move the notes of the deleted copy to the kept one',
                'Move the notes of the deleted copies to the kept ones',
                len(with_notes)))
            move_notes.set_active(True)
            self.app.add_widget('doctor-move-notes', move_notes)
        dialog = self.srvdlg.show_confirmation(
            title=ngettext('Delete {count} copy?', 'Delete {count} copies?',
                           count).format(count=count),
            body=ngettext('One copy from {groups} groups will be moved to the Trash. '
                          'The copy marked to keep stays in each group.',
                          '{count} copies from {groups} groups will be moved to the Trash. '
                          'The copy marked to keep stays in each group.',
                          count).format(count=count, groups=len(plan)),
            widget=move_notes, confirm_label=_('Delete'))
        dialog.connect('response', self._on_delete_all_response, plan, move_notes)
        self.app.add_widget('doctor-delete-dialog', dialog)
        dialog.present(button.get_root() or self.app.get_dialog_parent())

    def _on_delete_all_response(self, _dialog, response, plan, move_notes):
        if response != 'apply':
            return
        docs = self.repository.docs
        notes = self.app.get_service('notes')
        paths = set()
        for state, others in plan:
            for name in others:
                if (move_notes is not None and move_notes.get_active()
                        and state['rows'][name][3] and notes is not None):
                    notes.move_notes(name, state['keep'])
                paths.add(os.path.join(docs, name))

        def done(removed):
            for state, _others in plan:
                self._show_deleted(state['heading'], state, removed)

        self.app.get_service('actions').delete_documents(paths, on_done=done)

    def _on_delete_copies_response(self, dialog, response, heading, state, others,
                                   with_notes=(), move_notes=None):
        if response != 'apply':
            return
        if with_notes and move_notes is not None and move_notes.get_active():
            notes = self.app.get_service('notes')
            for name in with_notes:
                notes.move_notes(name, state['keep'])
        docs = self.repository.docs
        paths = {os.path.join(docs, name) for name in others}
        actions = self.app.get_service('actions')
        actions.delete_documents(
            paths, on_done=lambda removed: self._show_deleted(heading, state, removed))

    def _show_deleted(self, heading, state, removed):
        """Mark the copies that are really gone; leave the others as they were."""
        gone = {os.path.basename(path) for path in removed}
        for name, (row, choice, _suggested, _notes) in state['rows'].items():
            if name in gone:
                row.set_subtitle(_('Moved to the Trash'))
                row.set_sensitive(False)
        left = [name for name in state['rows']
                if name not in gone and name != state['keep']]
        if left:
            return
        for _row, choice, _suggested, _notes in state['rows'].values():
            choice.set_sensitive(False)
        state['delete'].set_sensitive(False)
        heading.set_subtitle(_('Done: one copy left'))

    def _description_of(self, field, code):
        config = self.app.get_config(field)
        if config is None:
            return ''
        return config.load_used().get(code, '') or ''

    def _on_save(self, button, field, code, entry, row):
        """Name a value, adding it to the vocabulary when it was not there."""
        description = entry.get_text().strip()
        if not description:
            return
        config = self.app.get_config(field)
        if config is None:
            return
        if not config.exists_available(code):
            config.add_available(code, description)
        if not config.exists_used(code):
            config.add_used(code, description)
        # add_used only adds: it leaves a key that is already there alone, and
        # every value this form is offered for is already there, described by
        # nothing but itself. set_description is the one that writes over it,
        # in every file of the repository that holds the key.
        config.set_description(code, description)
        row.set_subtitle(_('Saved as "{description}"').format(description=description))
        button.set_sensitive(False)
        entry.set_sensitive(False)

    def _on_remove(self, button, field, code, row):
        config = self.app.get_config(field)
        if config is None:
            return
        config.remove_used(code)
        row.set_subtitle(_('Removed from the vocabulary'))
        button.set_sensitive(False)

    def _on_show_value(self, row, field, code):
        """Put the documents using one vocabulary value in front of the user."""
        workspace = self.app.get_widget('workspace')
        index = self.app.get_service('index')
        if workspace is None or index is None:
            return
        filenames = [item.id for item in index.documents()]
        found = documents_for(filenames, [(field, code, 1)])
        workspace.show_documents(sorted(found), label=_('{code} ({field})').format(
            code=code, field=field))

    def _on_show(self, button, finding):
        """Put the documents a finding named in front of the user."""
        workspace = self.app.get_widget('workspace')
        if workspace is None:
            return
        workspace.show_documents(finding.documents, label=_(finding.summary))
        if finding.check == 'duplicates':
            # A list of copies is not usable until the copies are told apart.
            # The workspace has the column that says which document matches
            # which; only this finding is about content, so only this one asks
            # for the scan behind it.
            workspace.show_duplicates()

    @staticmethod
    def _describe(finding):
        """The offenders, as lines of text, capped so a row stays readable."""
        lines = []
        for item in finding.items[:SHOWN]:
            if isinstance(item, tuple) and len(item) == 3:
                field, code, count = item
                lines.append(ngettext('{code} ({field}), {count} document',
                                      '{code} ({field}), {count} documents',
                                      count).format(
                    code=code, field=field, count=count) if count else
                    _('{code} ({field})').format(code=code, field=field))
            elif isinstance(item, (list, tuple)):
                lines.append(', '.join(str(part) for part in item))
            else:
                lines.append(str(item))
        remaining = finding.count - len(lines)
        if remaining > 0:
            lines.append(ngettext('and {count} more', 'and {count} more', remaining).format(count=remaining))
        return lines
