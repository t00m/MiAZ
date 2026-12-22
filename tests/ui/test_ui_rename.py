#!/usr/bin/python3

"""UI: the rename dialog. Checklist sections 4 and 11."""

import os
import pytest

from MiAZ.frontend.desktop.widgets.configview import MiAZCountries

from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.util import UNKNOWN_DATE

DOCUMENT = '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf'
# Its sender is not in the configuration, which is what makes the dialog open
# invalid, as it does for a real document that needs review.
UNKNOWN_DOCUMENT = '20260401-ES-FIN-STRANGER-INV-unknown-JOHNDOE.pdf'


@pytest.fixture
def rename_dialog(clean_view):
    """Open the real rename dialog, and close it however the test ends."""
    actions = clean_view.service('actions')
    actions._document_rename_single(DOCUMENT)
    clean_view.wait_until(lambda: clean_view.widget('dialog-rename') is not None,
                          message='the rename dialog')
    dialog = clean_view.widget('dialog-rename')
    widget = clean_view.widget('rename-widget')
    clean_view.pump(0.3)
    yield clean_view, dialog, widget
    dialog.emit('response', 'cancel')
    clean_view.pump(0.3)


def rename_button(dialog):
    return dialog._buttons['apply']


def test_the_dialog_opens_with_the_fields_filled(rename_dialog):
    """4.1."""
    _driver, _dialog, widget = rename_dialog
    assert widget.entry_date.get_text() == '20260612'
    assert widget.entry_concept.get_text().upper().startswith('MORTGAGE')


def test_rename_is_insensitive_while_values_are_unknown(clean_view):
    """4.2: an unknown sender leaves that dropdown on Any, so the name cannot
    be built and the button must not pretend otherwise."""
    actions = clean_view.service('actions')
    actions._document_rename_single(UNKNOWN_DOCUMENT)
    clean_view.wait_until(
        lambda: clean_view.widget('dialog-rename') is not None,
        message='the rename dialog')
    dialog = clean_view.widget('dialog-rename')
    widget = clean_view.widget('rename-widget')
    clean_view.pump(0.4)
    try:
        assert widget.is_valid() is False
        assert rename_button(dialog).get_sensitive() is False
    finally:
        dialog.emit('response', 'cancel')
        clean_view.pump(0.3)


def test_the_dialog_opens_on_a_name_that_is_not_normalized(clean_view):
    """A name with one field ('Druckansicht.pdf') used to raise IndexError in
    set_data. It opens with the name as the concept and the rest empty."""
    actions = clean_view.service('actions')
    actions._document_rename_single('Druckansicht.pdf')
    clean_view.wait_until(
        lambda: clean_view.widget('dialog-rename') is not None,
        message='the rename dialog')
    dialog = clean_view.widget('dialog-rename')
    widget = clean_view.widget('rename-widget')
    clean_view.pump(0.3)
    try:
        assert widget.entry_concept.get_text().upper() == 'DRUCKANSICHT'
        assert widget.is_valid() is False
    finally:
        dialog.emit('response', 'cancel')
        clean_view.pump(0.3)


def test_rename_becomes_sensitive_once_the_fields_are_valid(rename_dialog):
    """4.3."""
    driver, dialog, widget = rename_dialog
    fill_required(driver, widget)
    assert widget.is_valid() is True
    assert rename_button(dialog).get_sensitive() is True


def test_rename_goes_insensitive_again_when_the_concept_is_cleared(rename_dialog):
    """4.4."""
    driver, dialog, widget = rename_dialog
    fill_required(driver, widget)
    widget.entry_concept.set_text('')
    driver.pump(0.3)
    assert rename_button(dialog).get_sensitive() is False


def test_group_and_purpose_do_not_block(rename_dialog):
    """4.5: they are advisory, and the button must not wait for them."""
    driver, dialog, widget = rename_dialog
    fill_required(driver, widget)
    widget.dpdGroup.set_selected(0)
    widget.dpdPurpose.set_selected(0)
    driver.pump(0.3)
    assert rename_button(dialog).get_sensitive() is True


def test_the_preview_follows_the_fields(rename_dialog):
    """4.10."""
    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('somethingelse')
    driver.pump(0.3)
    assert 'SOMETHINGELSE' in widget.lblFilenameNew.get_text().upper()


def test_the_suggest_button_needs_two_characters(rename_dialog):
    """4.18."""
    driver, _dialog, widget = rename_dialog
    button = driver.widget('rename-button-suggest')
    if button is None:
        pytest.skip('the Suggest button is not registered under a widget name')
    widget.entry_concept.set_text('a')
    driver.pump(0.3)
    assert button.get_sensitive() is False
    widget.entry_concept.set_text('ab')
    driver.pump(0.3)
    assert button.get_sensitive() is True


def test_cancel_writes_nothing(rename_dialog, sandbox):
    """4.16."""
    import os
    driver, dialog, widget = rename_dialog
    fill_required(driver, widget)
    widget.entry_concept.set_text('cancelled')
    driver.pump(0.2)
    dialog.emit('response', 'cancel')
    driver.pump(0.4)
    assert os.path.exists(os.path.join(sandbox['Alpha'], DOCUMENT))


def fill_required(driver, widget):
    """Set the five fields that block a rename, as a user would."""
    widget.entry_date.set_text('20260612')
    for dropdown in (widget.dpdCountry, widget.dpdSentBy, widget.dpdSentTo):
        pick_first_real_value(dropdown)
    widget.entry_concept.set_text('mortgage')
    driver.pump(0.4)


def pick_first_real_value(dropdown):
    model = dropdown.get_model()
    for position in range(len(model)):
        if model.get_item(position).id != 'Any':
            dropdown.set_selected(position)
            return
    raise AssertionError('the dropdown offers no real value')


# ---------------------------------------------------------------------------
# 4.6: the date field
# ---------------------------------------------------------------------------

def leave_date_field(driver, widget):
    """Move the focus off the date entry, which is when the verdict is shown."""
    widget.entry_concept.grab_focus()
    driver.pump(0.3)


def test_an_impossible_date_is_refused_and_kept(rename_dialog):
    """4.6: 20261301 has no month 13.

    Refused means the field keeps what was typed, so the user can see and fix
    it, and Rename stays insensitive. Replacing it with a valid date is the
    one thing that must not happen: the dialog would then be ready to rename
    the document to a date nobody chose.
    """
    driver, dialog, widget = rename_dialog

    widget.entry_date.grab_focus()
    widget.entry_date.set_text('20261301')
    driver.pump(0.4)

    assert widget.entry_date.get_text() == '20261301'
    assert widget.has_valid_date() is False
    assert rename_button(dialog).get_sensitive() is False

    leave_date_field(driver, widget)
    # Nothing next to the field may still read as a real date.
    assert 'not a date' in widget.date_entry.label.get_text()


def test_a_valid_date_typed_by_hand_is_accepted(rename_dialog):
    driver, dialog, widget = rename_dialog

    widget.entry_date.grab_focus()
    widget.entry_date.set_text('20260301')
    driver.pump(0.4)

    assert widget.entry_date.get_text() == '20260301'
    assert rename_button(dialog).get_sensitive() is True

    leave_date_field(driver, widget)
    # The document opens on 20260612, so a label that merely contains '2026'
    # would pass without the field ever having been read.
    assert widget.date_entry.label.get_text() == 'Sunday, March 01 2026'


def test_the_date_is_not_judged_while_it_is_being_typed(rename_dialog):
    """A date is typed one digit at a time and is wrong for most of them. The
    label used to follow every keystroke, so it flickered through readings the
    user never asked for."""
    driver, dialog, widget = rename_dialog

    widget.entry_date.set_text('20260301')
    driver.pump(0.3)
    leave_date_field(driver, widget)
    settled = widget.date_entry.label.get_text()
    assert '2026' in settled

    widget.entry_date.grab_focus()
    for text in ('2026030', '202603', '20260', '2026'):
        widget.entry_date.set_text(text)
        driver.pump(0.15)
        assert widget.date_entry.label.get_text() == settled, (
            f"the label moved while '{text}' was on its way in")


def test_leaving_the_date_field_shows_the_verdict(rename_dialog):
    """The other half of the same rule: once the user is done with the field,
    they have to be told."""
    driver, dialog, widget = rename_dialog

    widget.entry_date.grab_focus()
    widget.entry_date.set_text('2026')
    driver.pump(0.3)

    leave_date_field(driver, widget)
    assert 'not a date' in widget.date_entry.label.get_text()


def test_applying_with_a_half_typed_date_is_refused(rename_dialog):
    """Ctrl+Enter applies from any field, including one still being typed in,
    so apply is the other moment the date has to be checked."""
    driver, dialog, widget = rename_dialog

    widget.entry_date.grab_focus()
    widget.entry_date.set_text('202613')
    driver.pump(0.3)

    dialog.emit('response', 'apply')
    driver.pump(0.4)

    assert widget.entry_date.get_text() == '202613', 'the date was completed'
    assert 'not a date' in widget.date_entry.label.get_text()


def test_a_half_typed_date_does_not_become_a_real_one(rename_dialog):
    """Typing goes through incomplete states. None of them may be completed
    for the user: '2026' is not 2026-01-01."""
    driver, dialog, widget = rename_dialog

    for text in ('2', '20', '202', '2026', '20261', '202613'):
        widget.entry_date.set_text(text)
        driver.pump(0.15)
        assert widget.entry_date.get_text() == text


# ---------------------------------------------------------------------------
# 4.9: the manage button next to a restricted field
# ---------------------------------------------------------------------------

def open_manage(driver, widget, view, field='Country'):
    """Open a vocabulary's manage window with its button, and return it."""
    driver.app.add_widget('dialog-manage-resource', None)
    driver.widget(f'rename-manage-{field}').emit('clicked')
    driver.wait_until(
        lambda: driver.widget('dialog-manage-resource') is not None,
        message='the manage window')
    driver.pump(0.3)
    return driver.widget('dialog-manage-resource')


def test_the_manage_window_is_populated_every_time(rename_dialog):
    """4.9: it used to come up empty from the second click on.

    The selector was built once, when the button was connected, and the first
    window took ownership of it. The second window packed a widget that was
    already spoken for, so it showed nothing until the rename dialog itself
    was closed and rebuilt.
    """
    driver, _dialog, widget = rename_dialog

    for attempt in ('first', 'second'):
        window = open_manage(driver, widget, MiAZCountries)
        # The window holds the configuration view: it must have rows both times.
        views = [child for child in _walk(window) if hasattr(child, 'get_config_for')]
        assert views, f'{attempt} opening has no configuration view'
        view = views[0]
        assert len(view.viewSl.get_model_filter()) > 0, \
            f'{attempt} opening shows an empty list'
        window.close()
        driver.pump(0.3)


@pytest.mark.parametrize('field', ['Country', 'Group', 'SentBy', 'Purpose', 'SentTo'])
def test_every_vocabulary_field_has_its_manage_button(rename_dialog, field):
    """The buttons came back: the way to enable a value that exists in the
    repository but is not enabled for this field."""
    driver, _dialog, widget = rename_dialog
    button = driver.widget(f'rename-manage-{field}')
    assert button is not None and button.get_root() is _dialog
    window = open_manage(driver, widget, None, field)
    try:
        views = [child for child in _walk(window) if hasattr(child, 'get_config_for')]
        assert views and views[0].get_config_for() == widget.config[field].config_for
    finally:
        window.close()
        driver.pump(0.3)


def test_a_sender_enabled_as_recipient_reaches_the_list(rename_dialog):
    """The case that brought the buttons back: a sender wanted as recipient.
    Enabling it in the manager refills the Sent to list of the open dialog."""
    driver, _dialog, widget = rename_dialog
    sentto = driver.app.get_config('SentTo')
    assert not sentto.exists_used('BANKX')

    def ids():
        return [item.id for item in widget.dpdSentTo.get_model()]

    assert 'BANKX' not in ids()
    try:
        sentto.add_used('BANKX', 'Bank X')
        driver.pump(0.4)
        assert 'BANKX' in ids()
    finally:
        sentto.remove_used('BANKX')
        driver.pump(0.3)


def _walk(widget):
    """Every widget under this one, itself included."""
    yield widget
    child = widget.get_first_child() if hasattr(widget, 'get_first_child') else None
    while child is not None:
        yield from _walk(child)
        child = child.get_next_sibling()


# ---------------------------------------------------------------------------
# Detect date (checklist 4.7b, 4.7c). Called directly: the menu that triggers
# it is built and owned by MiAZActions, not by this widget.
# ---------------------------------------------------------------------------

def test_detect_reads_the_date_out_of_the_concept(rename_dialog):
    """4.7b: the date can be asked for at any point, not only when the document
    arrives without one. Here the field already holds a date and detect must
    still replace it."""
    driver, _dialog, widget = rename_dialog
    assert widget.entry_date.get_text() == '20260612'
    widget.entry_concept.set_text('FACTURA_15_03_2024')
    driver.pump(0.3)
    widget.detect_date()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == '20240315'


def test_detect_reads_the_concept_as_it_stands_now(rename_dialog):
    """4.7c: the concept is where the original filename is kept, and the user
    may have just corrected it. Detect must read the entry, not the name the
    file still has on disk."""
    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('IMG20231114093000')
    driver.pump(0.3)
    widget.detect_date()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == '20231114'


def test_every_field_keeps_a_date_already_set(rename_dialog, monkeypatch):
    """Detecting every field must not overwrite a real date with whatever
    the file says, or with the unknown date when it says nothing."""
    driver, _dialog, widget = rename_dialog
    monkeypatch.setattr(widget, '_extract_and_apply', lambda fields: None)
    widget.entry_concept.set_text('FACTURA_15_03_2024')
    driver.pump(0.3)
    widget.detect_all()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == '20260612'

    widget.entry_date.set_text(UNKNOWN_DATE)
    widget.detect_all()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == '20240315', 'the unknown date is replaced'


def test_nothing_detected_says_why(rename_dialog, monkeypatch):
    """An unreadable document and a readable one with no known name are told
    apart, and the first points to OCR."""
    driver, _dialog, widget = rename_dialog
    from MiAZ.backend import extract as extract_module
    toasts = []
    monkeypatch.setattr(widget.srvdlg, 'show_toast',
                        lambda message, **kwargs: toasts.append(message))
    monkeypatch.setattr(extract_module, 'missing_tools', lambda: [])

    monkeypatch.setattr(extract_module, 'extract',
                        lambda path, **kwargs: extract_module.ExtractResult('', 'none'))
    widget.detect_country()
    driver.wait_until(lambda: toasts, message='a toast')
    assert 'OCR' in toasts[-1]

    text = 'A long letter from nobody this repository knows. ' * 10
    monkeypatch.setattr(extract_module, 'extract',
                        lambda path, **kwargs: extract_module.ExtractResult(text, 'pdftotext'))
    widget.detect_country()
    driver.wait_until(lambda: len(toasts) > 1, message='a second toast')
    assert 'No known' in toasts[-1]


def test_detect_says_it_does_not_know_rather_than_guessing(rename_dialog):
    """No date in the concept and none in the file metadata. The old code
    answered with the file mtime, which for a document imported today read as
    today; the answer now is the unknown date."""
    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('MORTGAGE')
    driver.pump(0.3)
    widget.detect_date()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == UNKNOWN_DATE
    # It is still a valid date, so the rename is not blocked by it.
    assert widget.validate_date(UNKNOWN_DATE) is True


def test_detect_declines_an_ambiguous_date(rename_dialog):
    """03/04/2024 is 3 April or 4 March depending on where the document came
    from, and the name does not say. Reporting the unknown date is right; both
    readings would be wrong half the time."""
    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('FACTURA_03_04_2024')
    driver.pump(0.3)
    widget.detect_date()
    driver.pump(0.3)
    assert widget.entry_date.get_text() == UNKNOWN_DATE


def test_detect_reads_the_date_out_of_the_pdf_metadata(rename_dialog):
    """4.7d: the concept holds an invoice number, so the answer has to come from
    the document's own metadata. This is the case that was silently broken: the
    PDF probe sat behind `except ImportError` on a library MiAZ does not depend
    on, so it never ran and the date fell through to the file mtime."""
    driver, _dialog, widget = rename_dialog
    repository = driver.service('repo')
    path = os.path.join(repository.docs, DOCUMENT)
    with open(path, 'rb') as handler:
        original = handler.read()
    try:
        with open(path, 'wb') as handler:
            handler.write(b"%PDF-1.4\n<< /Title (invoice) "
                          b"/CreationDate (D:20250116042015+01'00') >>\n%%EOF\n")
        widget.entry_concept.set_text('RG990011223344')
        driver.pump(0.3)
        widget.detect_date()
        driver.pump(0.3)
        assert widget.entry_date.get_text() == '20250116'
    finally:
        with open(path, 'wb') as handler:
            handler.write(original)
        driver.pump(0.3)


# ---------------------------------------------------------------------------
# The header page selector
# ---------------------------------------------------------------------------

def menu_labels(menu):
    return [menu.get_item_attribute_value(i, 'label', None).get_string()
            for i in range(menu.get_n_items())]


def test_the_pages_are_a_menu_not_a_row_of_tabs(rename_dialog):
    """Adw.ViewSwitcher put one tab in the header per page, so every plugin
    that contributed one made the dialog wider. A menu grows downwards."""
    _driver, dialog, widget = rename_dialog
    selector = widget.get_switcher()
    assert selector is not None, 'no page selector with plugin tabs registered'
    assert isinstance(selector, Gtk.MenuButton), type(selector).__name__

    def walk(w):
        child = w.get_first_child()
        while child is not None:
            yield child
            yield from walk(child)
            child = child.get_next_sibling()
    assert not any(type(w).__name__ == 'AdwViewSwitcherButton'
                   for w in walk(dialog.headerbar)), 'the tab row is still there'


def test_fields_comes_first_then_the_plugin_pages(rename_dialog):
    _driver, _dialog, widget = rename_dialog
    labels = menu_labels(widget.get_switcher().get_menu_model())
    assert labels[0] == 'Fields', labels
    assert len(labels) == 1 + len(widget.plugin_tabs), labels


def test_choosing_a_page_switches_the_stack(rename_dialog):
    driver, _dialog, widget = rename_dialog
    name = widget.plugin_tabs[0][0]
    widget._page_action.activate(GLib.Variant('s', name))
    driver.pump(0.3)
    assert widget.stack.get_visible_child_name() == name


def test_the_button_follows_the_stack_however_the_page_changed(rename_dialog):
    """A plugin focuses its own tab when it refuses a rename, without going
    near the menu. The button has to say where the user actually is."""
    driver, _dialog, widget = rename_dialog
    name, _tab = widget.plugin_tabs[0]
    widget.stack.set_visible_child_name(name)
    driver.pump(0.3)
    assert widget._page_label.get_text() != 'Fields'

    widget.stack.set_visible_child_name('fields')
    driver.pump(0.3)
    assert widget._page_label.get_text() == 'Fields'


def test_closing_the_dialog_cancels_the_pending_popover_popdown(clean_view):
    """Leaving the concept entry defers a popdown by 120 ms so a click landing
    on a popover row registers first. Closing the dialog inside that window
    used to leave the timeout armed, and it fired on a popover that was gone.
    """
    actions = clean_view.service('actions')
    actions._document_rename_single(DOCUMENT)
    clean_view.wait_until(lambda: clean_view.widget('dialog-rename') is not None,
                          message='the rename dialog')
    dialog = clean_view.widget('dialog-rename')
    widget = clean_view.widget('rename-widget')
    clean_view.pump(0.3)

    fired = []
    widget._popdown_concept_popover = lambda *_a: fired.append(1) and False

    widget._on_concept_focus_leave(None)
    dialog.emit('response', 'cancel')
    clean_view.pump(0.5)

    assert fired == [], 'the popdown ran after the dialog was closed'


# ---------------------------------------------------------------------------
# Concept 6: the filename line, problem notes and "New …" in each list.
# ---------------------------------------------------------------------------

def test_the_filename_line_marks_what_changed(rename_dialog):
    driver, _dialog, widget = rename_dialog
    driver.pump(0.2)
    # The test document's concept is lower case and a rename writes it in
    # upper case, so the dialog already counts that one change.
    widget.entry_concept.set_text(widget.util.get_fields(DOCUMENT)[5])
    driver.pump(0.2)
    baseline = widget.lblChanges.get_text()

    widget.entry_concept.set_text('somethingelse')
    widget.date_entry.entry.set_text('20200101')
    driver.pump(0.2)
    assert widget.lblChanges.get_text() != baseline
    assert widget.lblChanges.get_text() == '(current name, 2 fields changed)'
    assert widget.lblNewTag.get_text() == '(new name)'
    assert 'SOMETHINGELSE' in widget.lblFilenameNew.get_text()
    assert DOCUMENT.endswith(widget.lblFilenameCur.get_text().split('/')[-1])


def test_a_missing_value_says_so_under_its_field(rename_dialog):
    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('')
    driver.pump(0.2)
    assert widget.rowConcept.problem_label.get_visible()
    assert widget.rowConcept.problem_label.get_text()

    widget.entry_concept.set_text('back')
    driver.pump(0.2)
    assert not widget.rowConcept.problem_label.get_visible()
    # The rows are no longer painted as a whole.
    for row in (widget.rowCountry, widget.rowConcept, widget.rowSentTo):
        for css in ('success', 'error', 'warning'):
            assert not row.has_css_class(css)


def test_new_value_is_the_first_entry_and_never_stays_selected(rename_dialog, monkeypatch):
    """First, so a long list does not need a scroll to add a value."""
    from MiAZ.frontend.desktop.widgets.rename import NEW_VALUE_ID

    driver, _dialog, widget = rename_dialog
    dropdown = widget.dpdSentBy
    model = dropdown.get_model()
    assert model.get_item(0).id == NEW_VALUE_ID
    # Opening the dialog never lands on it.
    assert dropdown.get_selected_item().id != NEW_VALUE_ID

    opened = []
    monkeypatch.setattr(widget, '_on_inline_add_value',
                        lambda *args: opened.append(args))
    before = dropdown.get_selected_item().id
    dropdown.set_selected(0)
    driver.pump(0.3)
    assert dropdown.get_selected_item().id == before
    assert opened, 'choosing "New sender…" did not open the add dialog'


def test_refilling_a_list_keeps_its_value_and_opens_nothing(rename_dialog, monkeypatch):
    driver, _dialog, widget = rename_dialog
    opened = []
    monkeypatch.setattr(widget, '_on_inline_add_value',
                        lambda *args: opened.append(args))
    before = widget.dpdCountry.get_selected_item().id
    from MiAZ.backend.models import Country
    widget.update_dropdown(widget.config['Country'], None, Country)
    driver.pump(0.3)
    assert widget.dpdCountry.get_selected_item().id == before
    assert opened == []


def test_today_replaces_an_unknown_date(rename_dialog):
    from datetime import datetime

    driver, _dialog, widget = rename_dialog
    widget.date_entry.set_text('99991231', validate=True)
    driver.pump(0.2)
    # The calendar waits on this month, not on December 9999.
    assert widget.calendar.get_date().get_year() == datetime.now().year

    # Today lives in the calendar popup, not beside the entry.
    assert widget.date_entry.button_today.get_ancestor(Gtk.Popover) is widget.date_entry.popover
    widget.date_entry.button_today.emit('clicked')
    driver.pump(0.2)
    assert widget.entry_date.get_text() == datetime.now().strftime('%Y%m%d')
    assert not widget.rowDate.problem_label.get_visible()


def test_cancel_and_rename_are_in_the_header_bar(rename_dialog):
    driver, dialog, _widget = rename_dialog
    labels = []
    child = dialog.headerbar
    stack = [child]
    while stack:
        widget = stack.pop()
        if isinstance(widget, Gtk.Button):
            labels.append(widget.get_label() or widget.get_tooltip_text() or '')
        nxt = widget.get_first_child()
        while nxt is not None:
            stack.append(nxt)
            nxt = nxt.get_next_sibling()
    assert 'Cancel renaming' in labels and 'Rename' in labels, labels
    assert not dialog._action_bar.get_revealed()


def test_a_change_is_tinted_at_once_over_the_whole_field(rename_dialog):
    """The tint follows the change that made it, not the one before.

    With set_markup the label drew the previous call's colour ranges over the
    new text: one letter tinted, and the right field only after the next edit.
    """
    from gi.repository import Pango

    driver, _dialog, widget = rename_dialog
    widget.entry_concept.set_text('SOMETHING_ELSE')
    driver.pump(0.2)
    text = widget.lblFilenameNew.get_text()
    start = text.encode('utf-8').index(b'SOMETHING_ELSE')
    end = start + len(b'SOMETHING_ELSE')
    ranges = [(a.start_index, a.end_index)
              for a in widget.lblFilenameNew.get_attributes().get_attributes()
              if a.klass.type == Pango.AttrType.BACKGROUND]
    assert (start, end) in ranges, ranges
