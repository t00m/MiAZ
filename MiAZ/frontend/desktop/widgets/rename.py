# File: rename.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Rename widget for single items

import os
from gettext import gettext as _
from gettext import ngettext


def N_(message):
    """Mark a string for translation without translating it yet."""
    return message


from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GObject
from gi.repository import Gtk
from gi.repository import GLib
from gi.repository import Pango

from MiAZ.env import ENV
from MiAZ.backend.icons import resource_icon
from MiAZ.backend.log import MiAZLog
from MiAZ.backend.tasks import run_in_background
from MiAZ.backend.util import UNKNOWN_DATE, date_is_valid, humanize_value
from MiAZ.backend.models import MiAZItem, Group, Country, Purpose, Concept, SentBy, SentTo
from MiAZ.frontend.desktop.services.dialogs import MiAZDialogAdd
from MiAZ.frontend.desktop.widgets.configview import (MiAZCountries, MiAZGroups,
                                                      MiAZPeopleSentBy, MiAZPeopleSentTo,
                                                      MiAZPurposes)
from MiAZ.frontend.desktop.widgets.dateentry import MiAZDateEntry
from MiAZ.frontend.desktop.widgets.views import MiAZColumnViewConcept
from MiAZ.frontend.desktop.widgets.views import MiAZColumnViewSuggestion
# Highlights in the filename line: a field that changed, and a field whose
# value is not usable yet. Translucent, so they read on light and dark themes;
# the palette has the reasoning.
from MiAZ.frontend.desktop.widgets.palette import SEGMENT_CHANGED, SEGMENT_PROBLEM


# The first entry of every vocabulary list in the rename dialog: choosing it
# opens the dialog that adds a value, instead of a "+" button beside the list.
# First, not last: in a long list the way to add one must not need a scroll.
NEW_VALUE_ID = '__miaz_new_value__'
NEW_VALUE_LABELS = {
    'Country': N_('New country…'),
    'Group': N_('New group…'),
    'SentBy': N_('New sender…'),
    'Purpose': N_('New purpose…'),
    'SentTo': N_('New recipient…'),
}


_CSS_INSTALLED = False


def _install_css():
    """The rename dialog's own styles, installed once per process."""
    global _CSS_INSTALLED
    if _CSS_INSTALLED:
        return
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(
        '.miaz-filename-line { font-size: 1.15em; padding: 6px 0; }'
        '.miaz-field-problem { font-size: 0.85em; }')
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _CSS_INSTALLED = True


def filename_line_markup(fields, original, problems, extension):
    """Pango markup for the new filename, one segment per field.

    `fields` are the seven new values, `original` the seven values of the
    current name, `problems` seven booleans. A changed field is tinted in the
    accent colour and a field with a problem in amber, so the line says at a
    glance what the rename will do and what is still missing.
    """
    parts = []
    for index, value in enumerate(fields):
        text = GLib.markup_escape_text(value or '?')
        if problems[index]:
            parts.append(f'<span {SEGMENT_PROBLEM}>{text}</span>')
        elif value != original[index]:
            parts.append(f'<span {SEGMENT_CHANGED}>{text}</span>')
        else:
            parts.append(text)
    separator = '<span alpha="55%">-</span>'
    tail = f'<span alpha="55%">.{GLib.markup_escape_text(extension)}</span>' if extension else ''
    return separator.join(parts) + tail


def changed_fields(fields, original) -> int:
    """How many of the seven fields differ from the current name."""
    return sum(1 for new, old in zip(fields, original) if new != old)


class MiAZRenameDialog(Gtk.Box):
    __gtype_name__ = 'MiAZRenameDialog'
    __gsignals__ = {
        # Any filename field changed. Carries nothing: what a receiver needs is
        # is_valid(), which reads the fields anyway.
        'fields-changed': (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, app) -> Gtk.Widget:
        super(MiAZRenameDialog, self).__init__(orientation=Gtk.Orientation.VERTICAL, spacing=3, hexpand=True, vexpand=True)
        self.app = app
        self.factory = self.app.get_service('factory')
        self.actions = self.app.get_service('actions')
        self.icons = self.app.get_service('icons')
        self.repository = self.app.get_service('repo')
        self.config = self.app.get_config_dict()
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')
        self.log = MiAZLog('Miaz.Rename')
        self.result = ''
        self.doc = None
        self.new_values = []
        self.dropdown = {}
        self._cfg_country = self.app.get_config('Country')
        self._cfg_group = self.app.get_config('Group')
        self._cfg_sentby = self.app.get_config('SentBy')
        self._cfg_purpose = self.app.get_config('Purpose')
        self._cfg_sentto = self.app.get_config('SentTo')

        _install_css()
        self._last_selected = {}
        # True while a list is being refilled: its selection moves on its own
        # then, and must not be read as the user choosing "New …".
        self._populating = False

        # Box to be inserted as contents
        self.boxMain = Gtk.ListBox.new()
        self.boxMain.set_selection_mode(Gtk.SelectionMode.NONE)
        self.boxMain.add_css_class('boxed-list')
        self.boxMain.set_valign(Gtk.Align.START)
        self.boxMain.set_hexpand(True)

        # Filename format: {timestamp}-{country}-{group}-{sentby}-{purpose}-{concept}-{sentto}.{extension}
        self.__create_field_0_date() # Field 0. Date
        self.__create_field_1_country() # Field 1. Country
        self.__create_field_2_group() # Field 2. Group
        self.__create_field_4_sentby() # Field 4. Sent by
        self.__create_field_5_purpose() # Field 5. Purpose
        self.__create_field_6_concept() # Field 6. Concept
        self.__create_field_7_sentto() # Field 7. Sent to
        # The extension is not a field you choose: it closes the filename line.
        self.lblExt = Gtk.Label()

        frmMain = Gtk.ScrolledWindow()
        frmMain.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        # As tall as the fields, so the dialog opens at the size of its
        # content instead of a fixed height with empty space under the list.
        frmMain.set_propagate_natural_height(True)
        frmMain.set_vexpand(True)
        fields_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        fields_box.set_margin_top(6)
        fields_box.set_margin_bottom(12)
        fields_box.set_margin_start(12)
        fields_box.set_margin_end(12)
        fields_box.append(self.boxMain)
        frmMain.set_child(fields_box)

        # The new filename is what the dialog produces, so it comes first and
        # stays visible whatever tab is open.
        self.__create_filename_header()

        # The fields are the first page of a view stack. Plugins contribute the
        # rest through the 'document-tabs' registry; with none registered the
        # switcher is never installed and the dialog looks as it always did.
        self.stack = Adw.ViewStack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        page = self.stack.add_titled(frmMain, 'fields', _('Fields'))
        # Plugin tabs carry their plugin's icon, so the first page needs one too
        # or the switcher shows a bare label next to icons.
        page.set_icon_name('io.github.t00m.MiAZ-rename-symbolic')
        self.append(self.stack)
        self.plugin_tabs = []
        self.switcher = None
        self._page_action = None
        self._page_label = None
        self.__create_plugin_tabs()

        repository = self.app.get_service('repo')
        self._signal_handler_ids = [
            (self.config['Country'], self.config['Country'].connect('used-updated', self.update_dropdown, Country)),
            (self.config['Group'], self.config['Group'].connect('used-updated', self.update_dropdown, Group)),
            (self.config['SentBy'], self.config['SentBy'].connect('used-updated', self.update_dropdown, SentBy)),
            (self.config['Purpose'], self.config['Purpose'].connect('used-updated', self.update_dropdown, Purpose)),
            (self.config['SentTo'], self.config['SentTo'].connect('used-updated', self.update_dropdown, SentTo)),
            (repository, repository.connect('repository-switched', self._update_dropdowns)),
        ]

    def dispose(self):
        for emitter, handler_id in self._signal_handler_ids:
            try:
                emitter.disconnect(handler_id)
            except Exception:
                pass
        self._signal_handler_ids.clear()

    def _update_dropdowns(self, *args):
        for item_type in [Country, Group, SentBy, Purpose, SentTo]:
            i_type = item_type.__gtype_name__
            config = self.config[i_type]
            self._populate(config, self.dropdown[i_type], item_type, False, False)

    def update_dropdown(self, config, changed, item_type):
        # 'changed' is the key set the config signal carries. Repopulating reads
        # the whole file, so it is not needed here.
        title = item_type.__gtype_name__
        self._populate(config, self.dropdown[title], item_type)
        self._on_changed_entry()

    def _populate(self, config, dropdown, item_type, any_value=True, none_value=False):
        """Fill a vocabulary list, with its "New …" entry on top.

        The value that was selected stays selected, and the list never ends up
        on "New …", which would open the add dialog by itself.
        """
        previous = self._dropdown_get_id(dropdown) if dropdown.get_selected_item() is not None else None
        self._populating = True
        try:
            self.actions.dropdown_populate(config, dropdown, item_type, any_value, none_value)
            label = NEW_VALUE_LABELS.get(item_type.__gtype_name__)
            if label is not None:
                model = dropdown.get_model().get_model().get_model()
                model.insert(0, item_type(id=NEW_VALUE_ID, title=_(label)))
            self._select_id_or_first(dropdown, previous)
        finally:
            self._populating = False

    @staticmethod
    def _select_id_or_first(dropdown, key):
        """Select `key`, or the first real value when it is not in the list."""
        first = None
        for position, item in enumerate(dropdown.get_model()):
            if item.id == NEW_VALUE_ID:
                continue
            if first is None:
                first = position
            if key is not None and item.id == key:
                dropdown.set_selected(position)
                return
        dropdown.set_selected(first if first is not None else 0)

    def _on_dropdown_selected(self, dropdown, _pspec, item_type, conf_obj):
        """Open the add dialog when "New …" is chosen; remember anything else."""
        if self._populating:
            return
        key = item_type.__gtype_name__
        item = dropdown.get_selected_item()
        if item is None or item.id != NEW_VALUE_ID:
            if item is not None:
                self._last_selected[key] = item.id
            return
        # Never leave "New …" selected: go back to what was there, then ask.
        self._populating = True
        try:
            self._select_id_or_first(dropdown, self._last_selected.get(key))
        finally:
            self._populating = False
        self._on_changed_entry()
        GLib.idle_add(self._open_inline_add, item_type, conf_obj)

    def _open_inline_add(self, item_type, conf_obj):
        self._on_inline_add_value(None, item_type, conf_obj)
        return GLib.SOURCE_REMOVE

    def set_data(self, doc):
        self.doc = doc
        self.filepath = doc
        name, self.extension = self.util.filename_details(doc)
        filepath = os.path.join(self.repository.docs, doc)
        self.suggested = self.util.get_fields(self.doc)
        # A name that is not normalized yet has fewer than seven fields (one,
        # for 'Druckansicht.pdf'). Pad it so every field reads as empty, and
        # keep the whole name as the concept, which is where it belongs.
        if len(self.suggested) < 7:
            concept = self.util.valid_key(name) if len(self.suggested) == 1 else ''
            self.suggested = (self.suggested + [''] * 7)[:7]
            if concept:
                self.suggested[0] = ''
                self.suggested[5] = concept
        if len(self.suggested[0]) == 0:
            adate = self.guess_date_if_empty(self.suggested[5], filepath)
            self.entry_date.set_text(adate)
        else:
            self.entry_date.set_text(self.suggested[0])
        self._set_suggestion(self.dpdCountry, self.suggested[1])
        self._set_suggestion(self.dpdGroup, self.suggested[2])
        self._set_suggestion(self.dpdSentBy, self.suggested[3])
        self._set_suggestion(self.dpdPurpose, self.suggested[4])
        if len(self.suggested[5]) > 0:
            self._set_concept_text(self.suggested[5])
        self._set_suggestion(self.dpdSentTo, self.suggested[6])
        self.lblExt.set_text(self.extension)
        self.lblFilenameCur.set_text(os.path.basename(self.doc))
        self.lblFilenameCur.set_tooltip_text(os.path.basename(self.doc))
        self._original_fields = (self.util.get_fields(self.doc) + [''] * 7)[:7]
        self._on_changed_entry()
        # The dialog opens showing what it thinks of the date it was given.
        self.validate_date(self.entry_date.get_text())
        for _name, _result in self._each_tab('set_document', os.path.basename(doc)):
            pass

    def is_valid(self) -> bool:
        """True when the required fields form a valid filename. Group and
        Purpose are advisory (warnings in the live preview) and do not block;
        Date, Country, Sent by, Concept and Sent to must be valid."""
        return (
            self.has_valid_date()
            and self._cfg_country.exists_used(self._dropdown_get_id(self.dpdCountry))
            and self._cfg_sentby.exists_used(self._dropdown_get_id(self.dpdSentBy))
            and len(self.util.valid_key(self.entry_concept.get_text().upper())) > 0
            and self._cfg_sentto.exists_used(self._dropdown_get_id(self.dpdSentTo))
        )

    def focus_first_field(self, *args):
        """Focus the first field that needs attention (empty or invalid) in
        filename order; if all are valid, focus the concept entry. Returns False
        so it can be used directly as a 'map' signal handler."""
        checks = [
            (self.validate_date(self.entry_date.get_text()), self.entry_date),
            (self._cfg_country.exists_used(self._dropdown_get_id(self.dpdCountry)), self.dpdCountry),
            (self._cfg_group.exists_used(self._dropdown_get_id(self.dpdGroup)), self.dpdGroup),
            (self._cfg_sentby.exists_used(self._dropdown_get_id(self.dpdSentBy)), self.dpdSentBy),
            (self._cfg_purpose.exists_used(self._dropdown_get_id(self.dpdPurpose)), self.dpdPurpose),
            (len(self.util.valid_key(self.entry_concept.get_text().upper())) > 0, self.entry_concept),
            (self._cfg_sentto.exists_used(self._dropdown_get_id(self.dpdSentTo)), self.dpdSentTo),
        ]
        for valid, widget in checks:
            if not valid:
                widget.grab_focus()
                return False
        self.entry_concept.grab_focus()
        return False

    def get_filename_widget(self):
        return self.lblFilenameCur

    def __create_box_value(self) -> Gtk.Box:
        box = Gtk.Box.new(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        box.set_hexpand(False)
        box.set_valign(Gtk.Align.CENTER)
        return box

    def __setup_button_suggest_concept(self) -> Gtk.Box:
        def choose_concept(button, view, rename_widget):
            window = rename_widget.get_root()
            body = ''
            dialog = self.srvdlg.show_question(title=_('Choose a concept'), body=body, widget=view, width=600, height=480)
            dialog.connect('response', dialog_response, view)
            dialog.present(window)

        def dialog_response(dialog, response, widget):
            if response == 'apply':
                view = self.app.get_widget('window-rename-view-concepts')
                try:
                    item = view.get_selected()
                    self._set_concept_text(item.title)
                except IndexError as error:
                    self.log.error(error)

        def on_filter_concepts_view(*args):
            view = self.app.get_widget('window-rename-view-concepts')
            view.refilter()

        def do_filter_view(item, filter_list_model):
            left = searchentry.get_text()
            return left.upper() in item.title.upper()


        widget = self.factory.create_box_vertical(hexpand=True, vexpand=True)
        searchentry = Gtk.SearchEntry()
        self.app.add_widget('window-rename-searchentry-concepts', searchentry)
        searchentry.connect('changed', on_filter_concepts_view)
        frame = Gtk.Frame()
        view = MiAZColumnViewConcept(self.app)
        self.app.add_widget('window-rename-view-concepts', view)
        view.set_filter(do_filter_view)
        view.column_id.set_visible(False)
        view.column_title.set_expand(True)
        frame.set_child(view)
        button = self.factory.create_button(title='Use concept')
        widget.append(searchentry)
        widget.append(frame)

        items = []
        for concept in ENV['CACHE']['CONCEPTS']['ACTIVE']:
            items.append(Concept(id='', title=concept))
        view.update(items)

        button = self.factory.create_button(icon_name='io.github.t00m.MiAZ-edit-paste-symbolic',
                                            tooltip=_('Reuse a concept for this document')
                                            )
        button.connect('clicked', choose_concept, widget, self)
        return button

    def _field_row(self, title, icon_name, suffix):
        """One field: icon, name, the control on the right, a problem line.

        The problem line stays hidden while the value is fine. The name is
        plain text: a field name is not a link, and colouring the whole row
        made every valid field look like one.
        """
        row = Gtk.ListBoxRow()
        row.set_activatable(False)
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        box.set_margin_top(8)
        box.set_margin_bottom(8)
        box.set_margin_start(12)
        box.set_margin_end(12)
        icon = self.icons.get_image_by_name(name=icon_name)
        icon.add_css_class('dim-label')
        icon.set_valign(Gtk.Align.CENTER)
        box.append(icon)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        texts.set_hexpand(True)
        texts.set_valign(Gtk.Align.CENTER)
        label = Gtk.Label(label=title, xalign=0)
        texts.append(label)
        problem = Gtk.Label(xalign=0, wrap=True)
        problem.add_css_class('warning')
        problem.add_css_class('miaz-field-problem')
        problem.set_visible(False)
        texts.append(problem)
        box.append(texts)
        suffix.set_valign(Gtk.Align.CENTER)
        box.append(suffix)
        row.set_child(box)
        row.problem_label = problem
        self.boxMain.append(row)
        return row

    def _set_filename_line(self, markup):
        """Show the filename line: plain text plus colour ranges, set apart.

        set_markup on this label drew the colour ranges of the previous call
        over the new text, so a changed field was only tinted one change
        later. Parsing the markup here and handing the label its text and its
        attributes separately renders each update as it is.
        """
        _ok, attributes, text, _accel = Pango.parse_markup(markup, -1, '\0')
        self.lblFilenameNew.set_attributes(None)
        self.lblFilenameNew.set_text(text)
        self.lblFilenameNew.set_attributes(attributes)

    @staticmethod
    def _show_problem(row, message):
        """Show `message` under the field, or hide the line when it is None."""
        label = getattr(row, 'problem_label', None)
        if label is None:
            return
        label.set_text(message or '')
        label.set_visible(bool(message))

    # The vocabulary manager each field's button opens.
    MANAGERS = {
        'Country': MiAZCountries,
        'Group': MiAZGroups,
        'SentBy': MiAZPeopleSentBy,
        'Purpose': MiAZPurposes,
        'SentTo': MiAZPeopleSentTo,
    }

    def __create_actionrow(self, title, item_type, conf, conf_obj=None) -> Gtk.Widget:
        icon_name = resource_icon(item_type.__config_name__)
        boxValue = self.__create_box_value()
        dropdown = self.factory.create_dropdown_generic(item_type, ellipsize=False)
        dropdown.set_size_request(260, -1)
        self._populate(conf, dropdown, item_type)
        if conf_obj is not None:
            dropdown.connect('notify::selected-item', self._on_dropdown_selected,
                             item_type, conf_obj)
        boxValue.append(dropdown)
        # Beside the list, the manager of its vocabulary: where a value that
        # exists but is not enabled for this field (a sender wanted as a
        # recipient) is switched on. Enabling one there refills the list,
        # through the config's used-updated signal.
        manager = self.MANAGERS.get(item_type.__gtype_name__)
        if manager is not None:
            plural = _(item_type.__title_plural__).lower()
            button = self.factory.create_button(
                icon_name=icon_name,
                tooltip=_('Manage {item}').format(item=plural))
            button.connect('clicked', self.actions.manage_resource, manager)
            self.app.add_widget(f'rename-manage-{item_type.__gtype_name__}', button)
            boxValue.append(button)
        row = self._field_row(title, icon_name, boxValue)
        return row, dropdown

    def _set_suggestion(self, dropdown, suggestion):
        self._select_id_or_first(dropdown, suggestion or None)

    # Suggest metadata from documents sharing the typed concept
    def _collect_metadata_suggestions(self, concept_text):
        """Return one representative MiAZItem per distinct metadata combination
        (country, group, purpose, sentby, sentto) among every document in the
        repository whose concept contains the typed text.

        The whole repository is scanned directly (not the workspace view, which
        may be filtered). Matching is done on the canonical concept token:
        valid_key turns spaces and hyphens into underscores, the same transform
        the filename uses, so typing "RNR 31046" matches "RNR_31046_...".
        """
        needle = self.util.valid_key(concept_text or '').upper()
        if not needle:
            return []
        try:
            docs = self.util.get_files(self.repository.docs)
        except (KeyError, OSError):
            docs = []

        cfg = {
            1: self._cfg_country,
            2: self._cfg_group,
            3: self._cfg_sentby,
            4: self._cfg_purpose,
            6: self._cfg_sentto,
        }

        suggestions = []
        seen = set()
        for filename in docs:
            fields = self.util.get_fields(filename)
            if len(fields) < 7:
                continue
            if needle not in fields[5].upper():
                continue
            combo = (fields[1], fields[2], fields[4], fields[3], fields[6])
            if combo in seen:
                continue
            seen.add(combo)

            idx_field = {1: 'Country', 2: 'Group', 3: 'SentBy', 4: 'Purpose', 6: 'SentTo'}

            def describe(idx):
                key = fields[idx]
                if not key:
                    return ''
                description = cfg[idx].get(key)
                description = description if description is not None else key
                return humanize_value(idx_field.get(idx, ''), description)

            suggestions.append(MiAZItem(
                id=os.path.basename(filename),
                country=fields[1], country_dsc=describe(1),
                group=fields[2], group_dsc=describe(2),
                sentby_id=fields[3], sentby_dsc=describe(3),
                purpose=fields[4], purpose_dsc=describe(4),
                sentto_id=fields[6], sentto_dsc=describe(6),
                title=os.path.basename(filename),
                subtitle=fields[5].replace('_', ' '),
            ))
        return suggestions

    def on_suggest_metadata(self):
        items = self._collect_metadata_suggestions(self.entry_concept.get_text())
        if not items:
            self.srvdlg.show_info(
                title=_('No suggestions'),
                body=_('No other documents share this concept yet.'),
                parent=self.get_root())
            return
        view = MiAZColumnViewSuggestion(self.app)
        self.app.add_widget('rename-view-suggestions', view)
        view.update(items)
        dialog = self.srvdlg.show_question(
            title=_('Suggested metadata'), body='', widget=view, width=720, height=480)
        dialog.connect('response', self._on_suggestion_response)
        dialog.present(self.get_root())

    def _on_suggestion_response(self, dialog, response):
        if response != 'apply':
            return
        view = self.app.get_widget('rename-view-suggestions')
        item = view.get_selected()
        if item is None:
            return
        self._set_suggestion(self.dpdCountry, item.country)
        self._set_suggestion(self.dpdGroup, item.group)
        self._set_suggestion(self.dpdSentBy, item.sentby_id)
        self._set_suggestion(self.dpdPurpose, item.purpose)
        self._set_suggestion(self.dpdSentTo, item.sentto_id)
        self._on_changed_entry()

    def __create_field_0_date(self):
        """Field 0. Date"""
        boxValue = self.__create_box_value()
        boxValue.set_hexpand(False)
        self.rowDate = self._field_row(_('Date'), 'io.github.t00m.MiAZ-res-date-symbolic', boxValue)
        self.date_entry = MiAZDateEntry(self.app)
        # Kept as attributes: many call sites and the UI tests read them.
        self.entry_date = self.date_entry.entry
        self.calendar = self.date_entry.calendar
        boxValue.append(self.date_entry)
        self.entry_date.connect('changed', self._on_changed_entry)
        self.date_entry.connect('date-validated', self._on_date_validated)

    def _on_date_validated(self, widget, valid):
        self._show_problem(self.rowDate, None if valid else
                           _('Type the date as YYYYMMDD, or pick it in the calendar.'))

    def guess_date_if_empty(self, concept: str, filepath: str):
        return self.util.filename_guess_date(filepath, concept_hint=concept)

    def detect_date(self, *args):
        """Read the date again, on demand.

        set_data only reads it when the document arrives with an empty date
        field, which left no way to ask for it afterwards: not for a document
        already filed under a wrong date, and not after editing the concept,
        which is where the original filename is kept and where the date is
        usually written.
        """
        if self.doc is None:
            return
        filepath = os.path.join(self.repository.docs, os.path.basename(self.doc))
        adate = self.util.filename_guess_date(
            filepath, concept_hint=self.entry_concept.get_text())
        self.entry_date.set_text(adate)
        # MiAZ chose this date, the user did not type it, so there is nothing
        # half finished to wait for.
        self.validate_date(adate)

    # Field detection (OCR/text extraction, no AI). 'Detect date' above needs
    # none of this: filename_guess_date reads metadata directly and the
    # concept hint, no pdftotext/tesseract involved. Country/SentBy/SentTo
    # match the document's extracted text against this repository's used
    # vocabulary (backend.extract.match_vocab); Group, Purpose and Concept
    # are open vocabulary and are not guessed here; a wrong guess there would
    # be harder to notice than a missing one.
    _DETECTORS = {
        'country': ('dpdCountry', '_cfg_country'),
        'sentby':  ('dpdSentBy',  '_cfg_sentby'),
        'sentto':  ('dpdSentTo',  '_cfg_sentto'),
    }

    def _busy_target(self):
        """The dialog this widget sits in, when it has a busy indicator."""
        dialog = self.app.get_widget('dialog-rename')
        return dialog if hasattr(dialog, 'set_busy') else None

    def _detection_message(self, fields):
        """What the spinner says. One field is named; the whole set is not
        listed, since it would not fit and 'all fields' is what it means."""
        if len(fields) > 1:
            return _('Detecting all fields')
        titles = {
            'country': _(Country.__title__),
            'sentby': _(SentBy.__title__),
            'sentto': _(SentTo.__title__),
        }
        return _('Detecting {field}').format(
            field=titles.get(fields[0], fields[0]).lower())

    def detect_country(self, *args):
        self._extract_and_apply(['country'])

    def detect_sentby(self, *args):
        self._extract_and_apply(['sentby'])

    def detect_sentto(self, *args):
        self._extract_and_apply(['sentto'])

    def detect_all(self, *args):
        """Every field at once. A real date already in the field is kept:
        only "Detect date", asked on its own, replaces one."""
        current = self.entry_date.get_text().strip()
        if not date_is_valid(current) or current == UNKNOWN_DATE:
            self.detect_date()
        self._extract_and_apply(list(self._DETECTORS))

    def _extract_and_apply(self, fields):
        """Extract the document's text once (pdftotext, falling back to OCR)
        and match it against the vocabulary of each field in `fields`."""
        if self.doc is None:
            return
        from MiAZ.backend.extract import missing_tools
        missing = missing_tools()
        if missing:
            self._notify_missing_tools(missing)
            return
        filepath = os.path.join(self.repository.docs, os.path.basename(self.doc))
        known_text, lang = self._ocr_context(os.path.basename(self.doc))

        def _run():
            from MiAZ.backend.extract import extract, match_vocab
            result = extract(filepath, lang=lang, known_text=known_text)
            text = result.text if result.is_useful else ''
            found = {}
            for field_name in fields:
                _dropdown_attr, cfg_attr = self._DETECTORS[field_name]
                cfg = getattr(self, cfg_attr)
                found[field_name] = match_vocab(text, cfg.load_used())
            return found, bool(text)

        dialog = self._busy_target()
        if dialog is not None:
            dialog.set_busy(self._detection_message(fields))

        def _done(answer):
            found, readable = answer
            if dialog is not None:
                dialog.clear_busy()
            any_found = False
            for field_name, key in found.items():
                if not key:
                    continue
                any_found = True
                dropdown_attr, _cfg_attr = self._DETECTORS[field_name]
                self._set_suggestion(getattr(self, dropdown_attr), key)
            if any_found:
                self._on_changed_entry()
            elif not readable:
                self.srvdlg.show_toast(_('The document text could not be read. '
                                         'If it is a scan, run OCR on it first.'),
                                       timeout=5)
            else:
                self.srvdlg.show_toast(_('No known country, sender or recipient '
                                         'in the document text'), timeout=5)

        def _failed(error):
            # Cleared here too: a spinner left turning after a failure says the
            # dialog is still working when it has given up.
            if dialog is not None:
                dialog.clear_busy()
            self.log.error(f"Field detection failed: {error}")
            self.srvdlg.show_toast(_('Field detection failed'))

        run_in_background(_run, on_done=_done, on_error=_failed, name='rename-detect')

    # The note category MiAZOCR files its text under.
    OCR_NOTE_CATEGORY = 'OCR'

    def _ocr_context(self, document_id):
        """(text MiAZOCR already read, its language) for this document.

        Detect used to OCR again in English whatever MiAZOCR had done: a note
        holding the text made it read the scan twice, and a Spanish letter was
        read as English.
        """
        text = ''
        notes = self.app.get_service('notes')
        store = getattr(notes, 'store', None)
        if store is not None:
            try:
                text = store.latest_body(document_id, self.OCR_NOTE_CATEGORY)
            except Exception as error:
                self.log.debug(f"No OCR note read for '{document_id}': {error}")
        lang = 'eng'
        plugin_system = self.app.get_service('plugin-system')
        if plugin_system is not None:
            extension = plugin_system.get_extension('ocr')
            plugin = getattr(extension, 'plugin', None)
            if plugin is not None:
                lang = plugin.get_config_key('lang') or lang
        return text, lang

    def _notify_missing_tools(self, missing):
        title = _('OCR tools not installed')
        body = _(
            'Detecting fields needs the following command line tool(s), which '
            'are not installed:\n\n<b>{tools}</b>\n\nInstall them and try '
            'again:\n\n'
            '• Fedora: <tt>sudo dnf install poppler-utils tesseract tesseract-langpack-eng</tt>\n'
            '• Debian/Ubuntu: <tt>sudo apt install poppler-utils tesseract-ocr tesseract-ocr-eng</tt>\n'
            '• Arch: <tt>sudo pacman -S poppler tesseract tesseract-data-eng</tt>'
        ).format(tools=', '.join(missing))
        self.srvdlg.show_error(title=title, body=body, parent=self.get_root())

    def __create_field_1_country(self):
        self.rowCountry, self.dpdCountry = self.__create_actionrow(_(Country.__title__), Country, 'countries', self._cfg_country)
        self.dropdown['Country'] = self.dpdCountry
        self.dpdCountry.connect("notify::selected-item", self._on_changed_entry)

    def __create_field_2_group(self):
        self.rowGroup, self.dpdGroup = self.__create_actionrow(_(Group.__title__), Group, 'groups', self._cfg_group)
        self.dropdown['Group'] = self.dpdGroup
        self.dpdGroup.connect("notify::selected-item", self._on_changed_entry)

    def __create_field_4_sentby(self):
        self.rowSentBy, self.dpdSentBy = self.__create_actionrow(_(SentBy.__title__), SentBy, 'Sentby', self._cfg_sentby)
        self.dropdown['SentBy'] = self.dpdSentBy
        self.dpdSentBy.connect("notify::selected-item", self._on_changed_entry)

    def __create_field_5_purpose(self):
        self.rowPurpose, self.dpdPurpose = self.__create_actionrow(_(Purpose.__title__), Purpose, 'purposes', self._cfg_purpose)
        self.dropdown['Purpose'] = self.dpdPurpose
        self.dpdPurpose.connect("notify::selected-item", self._on_changed_entry)

    def __create_field_6_concept(self):
        """Field 6. Concept"""
        boxValue = self.__create_box_value()
        self.rowConcept = self._field_row(_(Concept.__title__), 'io.github.t00m.MiAZ-res-concept-symbolic', boxValue)
        button = self.__setup_button_suggest_concept()
        self.entry_concept = Gtk.Entry()
        self.entry_concept.set_activates_default(True)
        self.entry_concept.set_width_chars(41)
        self.entry_concept.set_placeholder_text(_('Type to filter existing concepts…'))
        boxValue.append(self.entry_concept)
        boxValue.append(button)

        # Autocomplete popover anchored to the concept entry.
        # autohide=False keeps the entry focused while the popover is up
        # (otherwise the popover would steal keystrokes). Closing paths
        # are explicit: pick a row, press Escape, leave focus, clear entry.
        self._concept_popover = Gtk.Popover()
        self._concept_popover.set_parent(self.entry_concept)
        self._concept_popover.set_autohide(False)
        self._concept_popover.set_has_arrow(False)
        self._concept_popover.set_position(Gtk.PositionType.BOTTOM)
        self._concept_list_store = Gio.ListStore(item_type=Concept)
        self._concept_selection = Gtk.SingleSelection.new(self._concept_list_store)
        self._concept_list_view = Gtk.ListView(model=self._concept_selection)
        self._concept_list_view.set_single_click_activate(True)
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self._concept_factory_setup)
        factory.connect('bind', self._concept_factory_bind)
        self._concept_list_view.set_factory(factory)
        self._concept_list_view.connect('activate', self._on_concept_picked)

        scroll = Gtk.ScrolledWindow()
        scroll.set_min_content_width(300)
        scroll.set_min_content_height(200)
        scroll.set_child(self._concept_list_view)
        self._concept_popover.set_child(scroll)

        self._concept_throttle_id = 0
        self._concept_popdown_id = 0
        self._concept_loading = False
        # Both concept timers touch the popover and its store. Closing the
        # dialog inside their window left them armed and they ran on widgets
        # that were already gone.
        self.connect('unmap', self._on_concept_unmap)
        self.entry_concept.connect('changed', self._on_concept_entry_changed)
        self.entry_concept.connect('changed', self._on_changed_entry)

        # Escape closes the popover; Enter picks the highlighted concept when
        # the popover is open. Capture phase so this runs before the entry's
        # internal GtkText, which otherwise consumes Return for its own
        # activate (firing the dialog default) before it can reach us.
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect('key-pressed', self._on_concept_key_pressed)
        self.entry_concept.add_controller(key_ctrl)

        # Focus-leave closes it too, with a small grace period so that
        # clicks landing on a popover row register first.
        focus_ctrl = Gtk.EventControllerFocus()
        focus_ctrl.connect('leave', self._on_concept_focus_leave)
        self.entry_concept.add_controller(focus_ctrl)

    def __create_field_7_sentto(self):
        self.rowSentTo, self.dpdSentTo = self.__create_actionrow(_(SentTo.__title__), SentTo, 'SentTo', self._cfg_sentto)
        self.dropdown['SentTo'] = self.dpdSentTo
        self.dpdSentTo.connect("notify::selected-item", self._on_changed_entry)

    def __create_filename_header(self):
        """The new name and the current name, one line each, filename first.

        "<new name>  (new name)" with its segments tinted: blue where a field
        changed, amber where one still needs a value. Under it
        "<current name>  (current name, N fields changed)". This replaced a
        "Current filename" row in red and a "New filename" row in green, which
        read as an error and a success whatever the fields held.
        """
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.set_margin_top(12)
        box.set_margin_start(18)
        box.set_margin_end(18)
        box.set_margin_bottom(6)

        def name_line(name_label, tag_label):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            name_label.set_xalign(0)
            name_label.set_selectable(True)
            name_label.add_css_class('monospace')
            name_label.add_css_class('miaz-filename-line')
            name_label.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            name_label.set_hexpand(False)
            line.append(name_label)
            tag_label.set_xalign(0)
            tag_label.set_valign(Gtk.Align.CENTER)
            tag_label.add_css_class('caption')
            tag_label.add_css_class('dim-label')
            line.append(tag_label)
            box.append(line)

        self.lblFilenameNew = Gtk.Label()
        self.lblNewTag = Gtk.Label(label='(' + _('new name') + ')')
        name_line(self.lblFilenameNew, self.lblNewTag)
        self.app.add_widget('rename-filename-line', self.lblFilenameNew)

        self.lblFilenameCur = Gtk.Label()
        self.lblFilenameCur.add_css_class('dim-label')
        self.lblChanges = Gtk.Label()
        name_line(self.lblFilenameCur, self.lblChanges)
        self.append(box)

    # Plugin tabs
    def __create_plugin_tabs(self):
        """Build one widget per registered tab and add it to the stack.

        A plugin whose factory raises is skipped with a log line: a broken tab
        must not stop the user from renaming a document.
        """
        registry = self.app.get_service('document-tabs')
        if registry is None:
            return
        for registration in registry.get_registrations():
            name = registration['name']
            try:
                widget = registration['factory'](self.app)
            except Exception as error:
                self.log.error(f"Document tab '{name}' could not be built: {error}")
                continue
            if widget is None:
                continue
            page = self.stack.add_titled(widget, name, registration['title'])
            if registration.get('icon_name'):
                page.set_icon_name(registration['icon_name'])
            self.plugin_tabs.append((name, widget))

        if self.plugin_tabs:
            self.switcher = self._build_page_selector()

    def _build_page_selector(self):
        """A menu button naming the current page, in place of a row of tabs.

        Adw.ViewSwitcher puts one tab in the header per page, so every plugin
        that contributes a tab makes the header wider: Fields, Projects and
        Periodicity already sat there side by side. A menu grows downwards
        instead, so the dialog stays the same width whatever is installed.

        Fields is first because the stack has it first; the rest follow in the
        order the document-tabs registry gave them.
        """
        action = Gio.SimpleAction.new_stateful(
            'rename-page', GLib.VariantType.new('s'),
            GLib.Variant('s', self.stack.get_visible_child_name() or 'fields'))
        action.connect('activate', self._on_page_chosen)
        self.app.add_action(action)
        self._page_action = action

        menu = Gio.Menu.new()
        page = None
        for child in self.stack.get_pages():
            menu.append(child.get_title(), f'app.rename-page::{child.get_name()}')
            if page is None:
                page = child

        button = Gtk.MenuButton()
        self._page_label = Gtk.Label()
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        content.append(self._page_label)
        content.append(Gtk.Image.new_from_icon_name('pan-down-symbolic'))
        button.set_child(content)
        button.set_menu_model(menu)
        button.add_css_class('flat')

        # A plugin can change the page without the menu, so the label follows
        # the stack rather than the click.
        self.stack.connect('notify::visible-child', self._on_page_changed)
        self._on_page_changed()
        return button

    def _on_page_chosen(self, action, param):
        name = param.get_string()
        self.stack.set_visible_child_name(name)
        action.set_state(param)

    def _on_page_changed(self, *args):
        name = self.stack.get_visible_child_name()
        if name is None:
            return
        page = self.stack.get_page(self.stack.get_visible_child())
        self._page_label.set_text(page.get_title() or name)
        if self._page_action is not None:
            self._page_action.set_state(GLib.Variant('s', name))

    def get_switcher(self):
        """The header-bar page selector, or None when no plugin contributed a
        tab: with only Fields there is nothing to switch between."""
        return self.switcher

    def _each_tab(self, method, *args):
        """Call a method on every plugin tab that implements it.

        Errors are logged and swallowed: whatever a plugin does here, renaming
        the document has to keep working.
        """
        for name, widget in self.plugin_tabs:
            handler = getattr(widget, method, None)
            if handler is None:
                continue
            try:
                yield name, handler(*args)
            except Exception as error:
                self.log.error(f"Document tab '{name}': {method} failed: {error}")

    def tabs_valid(self):
        """(True, None) when every tab accepts the rename, else (False, name)."""
        for name, valid in self._each_tab('is_valid'):
            if valid is False:
                return False, name
        return True, None

    def focus_tab(self, name):
        page = self.stack.get_child_by_name(name)
        if page is not None:
            self.stack.set_visible_child(page)

    def commit_tabs(self, old_id, new_id):
        """Write the tab edits, once the rename itself succeeded.

        Returns True when at least one tab reported that it changed something,
        so the caller can tell an empty apply from a real one.
        """
        changed = False
        for _name, result in self._each_tab('apply', old_id, new_id):
            changed = changed or bool(result)
        return changed

    def discard_tabs(self):
        for _name, _result in self._each_tab('discard'):
            pass

    @staticmethod
    def _dropdown_get_id(dropdown):
        item = dropdown.get_selected_item()
        return item.id if item is not None else 'Any'

    def _on_changed_entry(self, *args):
        try:
            adate = self.entry_date.get_text()
            acountry = self._dropdown_get_id(self.dpdCountry)
            agroup = self._dropdown_get_id(self.dpdGroup)
            asentby = self._dropdown_get_id(self.dpdSentBy)
            apurpose = self._dropdown_get_id(self.dpdPurpose)
            aconcept = self.util.valid_key(self.entry_concept.get_text().upper())
            asentto = self._dropdown_get_id(self.dpdSentTo)
            aextension = self.lblExt.get_text()

            self.result = f"{adate}-{acountry}-{agroup}-{asentby}-{apurpose}-{aconcept}-{asentto}.{aextension}"

            # Asks without showing: the label waits until the field is left.
            # The Rename button still needs the answer.
            v_date = date_is_valid(adate)
            v_group = self._cfg_group.exists_used(agroup)
            v_cty = self._cfg_country.exists_used(acountry)
            v_sentby = self._cfg_sentby.exists_used(asentby)
            v_purp = self._cfg_purpose.exists_used(apurpose)
            v_cnpt = len(aconcept) > 0
            v_sentto = self._cfg_sentto.exists_used(asentto)

            required = _('Choose one from the list, or add a new one. Rename waits for it.')
            advisory = _('Not set. The document will wait in Review until it is.')
            self._show_problem(self.rowCountry, None if v_cty else required)
            self._show_problem(self.rowGroup, None if v_group else advisory)
            self._show_problem(self.rowSentBy, None if v_sentby else required)
            self._show_problem(self.rowPurpose, None if v_purp else advisory)
            self._show_problem(self.rowConcept, None if v_cnpt else _('Type a few words that say what the document is.'))
            self._show_problem(self.rowSentTo, None if v_sentto else required)

            fields = [adate, acountry, agroup, asentby, apurpose, aconcept, asentto]
            problems = [not v_date, not v_cty, not v_group, not v_sentby,
                        not v_purp, not v_cnpt, not v_sentto]
            original = getattr(self, '_original_fields', fields)
            # Markup built from escaped values: '&', '<' and '>' are common in
            # AI-suggested values and would break a plain set_markup.
            self._set_filename_line(
                filename_line_markup(fields, original, problems, aextension))
            self.lblFilenameNew.set_tooltip_text(self.result)
            count = changed_fields(fields, original)
            self.lblChanges.set_text('(' + ngettext(
                'current name, {count} field changed',
                'current name, {count} fields changed',
                count).format(count=count) + ')')
        except Exception as error:
            # Never re-raise from the live-preview handler: it is driven by
            # signals and by the AI suggestion flow, and a crash here left the
            # dialog broken and the preview frozen.
            self.log.error(error)
            self.result = ''
        # Outside the try: a failed preview is still a change, and the Rename
        # button has to go insensitive rather than stay on a stale verdict.
        self.emit('fields-changed')

    # Inline "+ Add" for restricted-vocabulary rows
    def _on_inline_add_value(self, _button, item_type, conf_obj):
        i_title = _(item_type.__title__)
        parent = self.get_root()
        helper = MiAZDialogAdd(self.app)
        title = _('Add {title}').format(title=i_title.lower())
        key1 = _('{title} key').format(title=i_title.title())
        key2 = _('Description')
        dialog = helper.create(parent=parent, title=title, key1=key1, key2=key2, action_label=_('Add'))
        dialog.connect('response', self._on_inline_add_response,
                       helper, item_type, conf_obj)
        dialog.present(parent)

    def _on_inline_add_response(self, _dialog, response, helper, item_type, conf_obj):
        if response != 'apply':
            return
        # Sanitize the key: strip characters not valid in a filename field.
        key = self.util.valid_key(helper.get_value1()).upper()
        value = helper.get_value2().strip()
        if not key or not value:
            return
        conf_obj.add_available(key, value)
        conf_obj.add_used(key, value)
        # Re-populate is triggered automatically by the 'used-updated' signal
        # (connected in __init__). It just needs to select the new value.
        self._select_value(item_type, key)
        self._on_changed_entry()

    def _select_value(self, item_type, key):
        dropdown = self.dropdown.get(item_type.__gtype_name__)
        if dropdown is None:
            return
        model = dropdown.get_model()
        for n, item in enumerate(model):
            if item.id == key:
                dropdown.set_selected(n)
                return

    # Concept autocomplete
    @staticmethod
    def _concept_factory_setup(_factory, list_item):
        label = Gtk.Label(xalign=0.0)
        label.set_margin_start(6)
        label.set_margin_end(6)
        list_item.set_child(label)

    @staticmethod
    def _concept_factory_bind(_factory, list_item):
        label = list_item.get_child()
        item = list_item.get_item()
        label.set_label(item.title if item is not None else '')

    def _set_concept_text(self, text):
        """Set the concept entry without opening the autocomplete popover.

        set_text() emits 'changed' synchronously, so _concept_loading is read
        before this returns. Used for programmatic fills (window opening, or
        reusing an existing concept) so completions appear only while typing.
        """
        self._concept_loading = True
        if self._concept_throttle_id:
            GLib.source_remove(self._concept_throttle_id)
            self._concept_throttle_id = 0
        self.entry_concept.set_text(text)
        self._concept_loading = False

    def _on_concept_entry_changed(self, entry):
        # Only react to keystrokes typed by the user, not programmatic fills.
        if self._concept_loading:
            return
        if self._concept_throttle_id:
            GLib.source_remove(self._concept_throttle_id)
        self._concept_throttle_id = GLib.timeout_add(
            150, self._refilter_concepts, entry.get_text())

    def _refilter_concepts(self, query):
        self._concept_throttle_id = 0
        self._concept_list_store.remove_all()
        query_u = (query or '').strip().upper()
        if not query_u:
            self._concept_popover.popdown()
            return False
        try:
            vocab = list(ENV['CACHE']['CONCEPTS']['ACTIVE'])
        except Exception:
            vocab = []
        # Show every concept from existing documents that contains the typed text.
        for concept in vocab:
            if query_u in concept.upper():
                self._concept_list_store.append(Concept(id=concept, title=concept))
        if self._concept_list_store.get_n_items() > 0:
            self._concept_popover.popup()
        else:
            self._concept_popover.popdown()
        return False

    def _on_concept_picked(self, _view, position):
        item = self._concept_list_store.get_item(position)
        if item is None:
            return
        self._set_concept_text(item.title)
        self._concept_popover.popdown()

    def _on_concept_key_pressed(self, _ctrl, keyval, _keycode, _state):
        if self._concept_popover.get_visible():
            if keyval == Gdk.KEY_Escape:
                self._concept_popover.popdown()
                return True
            if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                pos = self._concept_selection.get_selected()
                if pos != Gtk.INVALID_LIST_POSITION:
                    self._on_concept_picked(self._concept_list_view, pos)
                else:
                    self._concept_popover.popdown()
                return True
        return False

    def _on_concept_focus_leave(self, _ctrl):
        # Closing the dialog takes the focus off the entry too, and that leave
        # arrives after the unmap, so cancelling there is not enough on its
        # own: without this the close arms a fresh timer on the way out.
        # get_mapped() goes back to True if the dialog is opened again, so the
        # guard needs no resetting.
        if not self.get_mapped():
            return
        # Defer so that clicks landing on a popover row register first.
        # Closing the dialog cancels it, see _on_concept_unmap.
        if self._concept_popdown_id:
            GLib.source_remove(self._concept_popdown_id)
        self._concept_popdown_id = GLib.timeout_add(
            120, self._popdown_concept_popover)

    def _popdown_concept_popover(self):
        self._concept_popdown_id = 0
        self._concept_popover.popdown()
        return False

    def _on_concept_unmap(self, *_args):
        """Drop both concept timers when the dialog closes.

        Leaving the entry arms a popdown 120 ms out, and typing arms a refilter
        150 ms out. Closing the dialog inside either window ran the callback
        against a popover and a store that no longer had a widget behind them.
        """
        for attribute in ('_concept_popdown_id', '_concept_throttle_id'):
            source_id = getattr(self, attribute, 0)
            if source_id:
                GLib.source_remove(source_id)
                setattr(self, attribute, 0)

    def has_valid_date(self) -> bool:
        """Whether the date field holds a date, without saying so anywhere.

        No label, no calendar, no row styling, so it is safe to ask on every
        keystroke. Telling the user is validate_date's job.
        """
        return date_is_valid(self.entry_date.get_text())

    def validate_date(self, sdate: str) -> bool:
        """Show the verdict for the date field. The widget owns the verdict.

        Called when the user is done with the field, not while they are in it:
        on focus leave, when apply refuses, and when MiAZ writes the date
        itself. sdate is already in the entry at every call site, so it is the
        widget that is asked, not the argument.
        """
        return self.date_entry.validate()

    def get_filepath_source(self) -> str:
        return self.filepath

    def get_filepath_target(self) -> str:
        return self.result

    def name_changes(self) -> bool:
        """True when applying would really rename the file.

        A document can be opened here only to edit what a plugin tab holds, with
        every filename field left alone. In that case there is nothing to rename
        and the tab edits still have to be written, so the caller needs to tell
        the two situations apart. The target is compared after the same
        uppercasing filename_rename applies.
        """
        return self.util.filename_rename_needed(
            os.path.basename(self.get_filepath_source()),
            os.path.basename(self.get_filepath_target()))

    def on_rename_cancel(self, *args):
        self.log.info("Rename canceled by user")

    def _on_document_display(self, *args):
        doc = self.get_filepath_source()
        self.actions.document_display(doc)

    def on_answer_question_delete(self, dialog, response):
        filepath = self.get_filepath_source()
        if response == 'apply':
            # Through the actions service: it moves the file to the Trash,
            # emits 'filename-deleted' and reports what went wrong.
            self.actions.delete_documents({filepath})
        else:
            self.actions.show_stack_page_by_name('workspace')
