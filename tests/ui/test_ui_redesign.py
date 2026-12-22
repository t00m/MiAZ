#!/usr/bin/python3

"""UI: what the 2026 redesign changed, one test per promise.

The findings named here (F-01 and so on) are those of
design/ui-redesign/baseline.md; the steps are those of plan.md.
"""

import os

from gi.repository import GLib

from conftest import ALPHA_DOCS


def _date_preset(driver):
    item = driver.dropdown('Date').get_selected_item()
    return getattr(item, 'preset', None)


# -- Step 1: Clear filters clears them (F-01, F-02, F-16) ---------------------

def test_clear_filters_leaves_every_date(clean_view):
    """Clearing used to pick a narrow date range again; now it shows all."""
    miaz = clean_view
    miaz.select_dropdown_value('Date', 'this-month')
    miaz.workspace.clear_filters()
    miaz.pump(0.5)
    assert _date_preset(miaz) == 'all-documents'
    for doc in ALPHA_DOCS:
        assert doc.upper().rsplit('.', 1)[0] in {
            name.upper().rsplit('.', 1)[0] for name in miaz.displayed()}


def test_no_date_tag_when_every_date_is_shown(clean_view):
    """'All documents' is not a restriction, so it is not shown as one."""
    miaz = clean_view
    miaz.workspace.clear_filters()
    miaz.pump(0.4)
    assert not miaz.workspace.filters_active()


def test_a_narrow_date_counts_as_a_filter(clean_view):
    miaz = clean_view
    miaz.select_dropdown_value('Date', 'this-month')
    assert miaz.workspace.filters_active()


def test_the_empty_page_offers_to_clear(clean_view):
    """A search that matches nothing shows a Clear filters button that works."""
    miaz = clean_view
    miaz.widget('searchentry').set_text('nothingmatchesthisatall')
    miaz.pump(0.8)
    button = miaz.widget('workspace-empty-button-clear')
    assert button is not None
    assert button.get_visible()
    button.emit('clicked')
    miaz.pump(0.8)
    assert miaz.widget('searchentry').get_text() == ''
    assert len(miaz.displayed()) >= len(ALPHA_DOCS)


def test_the_counter_says_what_it_counts():
    from MiAZ.frontend.desktop.widgets.mainwindow import document_count_text
    assert document_count_text(0, 4, 62) == '0 selected · 4 shown · 62 total'
    assert document_count_text(1, 1, 1) == '1 selected · 1 shown · 1 total'


def test_the_settings_button_says_where_it_goes(miaz):
    tooltips = []
    sidebar = miaz.widget('sidebar')
    stack = [sidebar]
    while stack:
        widget = stack.pop()
        if widget is None:
            continue
        text = widget.get_tooltip_text()
        if text:
            tooltips.append(text)
        child = widget.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    assert 'Repository settings' in tooltips
    assert 'Repository management' not in tooltips


# -- Step 2: a calendar year in the Date filter (F-07) ------------------------

def test_the_date_filter_lists_the_years_in_use(clean_view):
    miaz = clean_view
    model = miaz.dropdown('Date').get_model()
    presets = [getattr(model.get_item(i), 'preset', None) for i in range(len(model))]
    assert 'year-2026' in presets
    assert 'year-2024' in presets
    # Newest first, and before "All documents".
    assert presets.index('year-2026') < presets.index('year-2024')
    assert presets.index('year-2024') < presets.index('all-documents')


def test_a_year_shows_that_year_only(clean_view):
    miaz = clean_view
    miaz.select_dropdown_value('Date', 'year-2024')
    shown = miaz.displayed()
    assert shown
    assert all(name.startswith('2024') for name in shown)


# -- Step 3: a new document stays in front of you (F-03, F-20) ----------------

def _write(path):
    with open(path, 'w', encoding='utf-8') as handler:
        handler.write('document')
    return path


def _cleanup(driver, marker):
    docs = driver.service('repo').docs
    for name in os.listdir(docs):
        if marker in name.lower():
            os.unlink(os.path.join(docs, name))
    driver.workspace.clear_documents()
    driver.pump(0.4)


def test_an_added_document_is_shown_and_selected(clean_view, tmp_path):
    miaz = clean_view
    source = _write(os.path.join(str(tmp_path), 'freshlyadded.pdf'))
    try:
        miaz.service('importdoc').import_paths([source])
        miaz.wait_until(lambda: any('FRESHLYADDED' in n for n in miaz.displayed()),
                        message='the new document to be shown')
        shown = miaz.displayed()
        assert len(shown) == 1
        selected = [item.id for item in miaz.workspace.get_selected_items()]
        assert selected == shown
        assert miaz.workspace.get_shown_documents() is not None
    finally:
        _cleanup(miaz, 'freshlyadded')


def test_several_added_documents_are_shown_together(clean_view, tmp_path):
    miaz = clean_view
    sources = [_write(os.path.join(str(tmp_path), f'addedbatch{n}.pdf'))
               for n in range(3)]
    try:
        miaz.service('importdoc').import_paths(sources)
        miaz.wait_until(lambda: len(miaz.displayed()) == 3,
                        message='the three new documents to be shown')
        assert all('ADDEDBATCH' in name for name in miaz.displayed())
        assert len(miaz.workspace.get_selected_items()) == 3
    finally:
        _cleanup(miaz, 'addedbatch')


def test_rename_by_name_refuses_a_missing_document(miaz):
    actions = miaz.service('actions')
    assert actions.document_rename_name('20990101-XX-XX-XX-XX-gone-XX.pdf') is False


# -- Step 4: the pages stay reachable in a narrow window (F-04) ----------------

def test_a_narrow_window_moves_the_page_switcher_to_the_bottom(clean_view):
    miaz = clean_view
    mainwindow = miaz.widget('mainwindow')
    bar = miaz.widget('workspace-view-switcher-bar')
    assert bar is not None
    assert bar.get_stack() is miaz.workspace.get_stack()
    assert bar.get_reveal() is False
    mainwindow.set_property('narrow', True)
    miaz.pump(0.3)
    try:
        assert bar.get_reveal() is True
    finally:
        mainwindow.set_property('narrow', False)
        miaz.pump(0.3)
    assert bar.get_reveal() is False


def test_a_narrow_window_hides_the_preview_toggle(clean_view):
    """Its 44px kept the window from reaching 360px; F8 still works."""
    miaz = clean_view
    mainwindow = miaz.widget('mainwindow')
    button = miaz.widget('headerbar-button-preview')
    assert button.get_visible() is True
    mainwindow.set_property('narrow', True)
    miaz.pump(0.3)
    try:
        assert button.get_visible() is False
        assert button.get_active() is False
    finally:
        mainwindow.set_property('narrow', False)
        miaz.pump(0.3)
    assert button.get_visible() is True


# -- Step 5: a date that cannot be read is not destroyed (F-05) ----------------

def test_mass_rename_keeps_a_date_it_cannot_read(clean_view):
    from MiAZ.backend.models import Date
    miaz = clean_view
    docs = miaz.service('repo').docs
    names = ['20230301-ES-FIN-BANKX-INV-KEEPDATEA-JOHNDOE.pdf',
             '20220715-ES-FIN-BANKX-INV-KEEPDATEB-JOHNDOE.pdf']
    for name in names:
        _write(os.path.join(docs, name))
    try:
        miaz.workspace.show_documents(names)
        miaz.wait_until(lambda: len(miaz.displayed()) == 2,
                        message='the two documents to be shown')
        miaz.select_documents(*names)
        dialog = miaz.service('massrename').rename_date(None, None, Date)
        miaz.pump(0.5)
        dialog.emit('response', 'apply')
        miaz.pump(0.8)
        present = set(os.listdir(docs))
        for name in names:
            assert name in present, f'{name} lost its date'
        assert not any(n.startswith('99991231') and 'KEEPDATE' in n for n in present)
    finally:
        try:
            dialog.close()
        except Exception:
            pass
        _cleanup(miaz, 'keepdate')


# -- Step 6: rename without a second question, with Undo (F-15, F-18) ----------

def _open_rename(driver, name):
    driver.app.add_widget('dialog-rename', None)
    driver.service('actions')._document_rename_single(name)
    driver.wait_until(lambda: driver.widget('dialog-rename') is not None,
                      message='the rename dialog')
    driver.pump(0.3)
    return driver.widget('dialog-rename'), driver.widget('rename-widget')


def test_fill_from_document_is_a_button(clean_view):
    miaz = clean_view
    dialog, widget = _open_rename(miaz, ALPHA_DOCS[0])
    try:
        button = miaz.widget('rename-button-fill')
        assert button is not None and button.get_visible()
        called = []
        original = widget.detect_all
        widget.detect_all = lambda *a, **k: called.append(True)
        try:
            button.emit('clicked')
            miaz.pump(0.2)
        finally:
            widget.detect_all = original
        assert called, 'the button reads the document'
    finally:
        dialog.emit('response', 'cancel')
        miaz.pump(0.3)


def test_rename_applies_at_once_and_can_be_undone(clean_view):
    miaz = clean_view
    docs = miaz.service('repo').docs
    source = '20230301-ES-FIN-BANKX-INV-UNDOBEFORE-JOHNDOE.pdf'
    _write(os.path.join(docs, source))
    try:
        miaz.pump(0.5)
        dialog, widget = _open_rename(miaz, source)
        widget.entry_concept.set_text('UNDOAFTER')
        miaz.pump(0.3)
        dialog.emit('response', 'apply')
        miaz.pump(0.6)
        present = os.listdir(docs)
        renamed = [n for n in present if 'UNDOAFTER' in n.upper()]
        assert renamed, 'renamed without asking again'
        assert source not in present
        assert miaz.service('actions').undo_rename(source, renamed[0]) is True
        miaz.pump(0.4)
        present = os.listdir(docs)
        assert source in present
        assert not any('UNDOAFTER' in n.upper() for n in present)
    finally:
        _cleanup(miaz, 'undo')


# -- Step 7: Add is one click (task 2) ----------------------------------------

def test_add_is_a_split_button_that_adds_files(clean_view):
    from gi.repository import Adw
    miaz = clean_view
    button = miaz.widget('headerbar-button-add')
    assert isinstance(button, Adw.SplitButton)
    menu = button.get_menu_model()
    assert menu is miaz.widget('headerbar-add-menu')
    assert menu.get_n_items() >= 2, 'the folder entry stays in the menu'
    importdoc = miaz.service('importdoc')
    called = []
    original = importdoc.import_files
    importdoc.import_files = lambda *a: called.append(True)
    try:
        button.emit('clicked')
        miaz.pump(0.2)
    finally:
        importdoc.import_files = original
    assert called, 'the main part opens the file chooser'


# -- Step 8: the repository button (F-11, task 9) ------------------------------

def _menu_labels(menu):
    labels = []
    for i in range(menu.get_n_items()):
        section = menu.get_item_link(i, 'section')
        target = section if section is not None else None
        if target is None:
            labels.append(menu.get_item_attribute_value(i, 'label', None).get_string())
            continue
        for j in range(target.get_n_items()):
            labels.append(target.get_item_attribute_value(j, 'label', None).get_string())
    return labels


def test_the_repository_button_names_and_switches(clean_view):
    miaz = clean_view
    button = miaz.widget('headerbar-button-repository')
    assert button is not None and button.get_visible()
    assert button.get_child().get_label() == 'Alpha'
    labels = _menu_labels(button.get_menu_model())
    assert 'Alpha' in labels and 'Beta' in labels
    assert 'Repository settings…' in labels
    assert 'Manage repositories…' in labels
    current = miaz.app.get_config('App').get('current')
    try:
        miaz.app.activate_action('switch-repository', GLib.Variant('s', 'Beta'))
        miaz.wait_until(lambda: miaz.service('repo').docs.endswith('Beta'),
                        message='the switch to Beta')
        miaz.wait_until(lambda: miaz.workspace.is_loaded(), message='the reload')
        miaz.pump(0.5)
        assert button.get_child().get_label() == 'Beta'
        # Switching from the button does not change the default.
        assert miaz.app.get_config('App').get('current') == current
    finally:
        miaz.app.activate_action('switch-repository', GLib.Variant('s', 'Alpha'))
        miaz.wait_until(lambda: miaz.service('repo').docs.endswith('Alpha'),
                        message='the switch back to Alpha')
        miaz.wait_until(lambda: miaz.workspace.is_loaded(), message='the reload')
        miaz.pump(0.5)


# -- Step 9: the selection verbs say what they do (F-06) -----------------------

def test_the_selection_buttons_carry_words(clean_view):
    from gi.repository import Adw
    miaz = clean_view
    expected = {
        'headerbar-button-view': 'Open',
        'headerbar-button-rename': 'Rename',
        'headerbar-button-massrename': 'Rename…',
        'headerbar-button-delete': 'Delete',
    }
    for key, label in expected.items():
        content = miaz.widget(key).get_child()
        assert isinstance(content, Adw.ButtonContent), key
        assert content.get_label() == label


# -- Step 11: the first run counts right and needs a country (F-09, F-10) ------

def test_the_assistant_counts_every_step_from_the_start(clean_view):
    from gi.repository import Gtk
    miaz = clean_view
    assistant = miaz.service('actions').show_repository_assistant()
    try:
        miaz.pump(0.3)
        assert assistant.title.get_subtitle() == 'Step 1 of 4'
        # The Country page refuses to go on with no country enabled.
        assistant._add_page('Country', Gtk.Box(), 'Countries')
        config = miaz.app.get_config('Country')
        original = config.load_used
        config.load_used = lambda *a, **k: {}
        try:
            assistant._show_index(assistant._order.index('Country'))
            assert assistant.btn_next.get_sensitive() is False
        finally:
            config.load_used = original
        assistant._update_nav()
        assert assistant.btn_next.get_sensitive() is True
    finally:
        assistant.close()
        miaz.pump(0.3)


# -- Step 12: Review says why, chips are big enough, Tab is not trapped --------

def test_a_document_to_review_says_why(clean_view):
    from MiAZ.frontend.desktop.widgets.views import REVIEW_TOOLTIP
    assert 'Needs review' in REVIEW_TOOLTIP
    assert '{concept}' in REVIEW_TOOLTIP


def test_filter_chips_are_24_pixels_and_skip_the_flowbox_stop(clean_view):
    from gi.repository import Gtk
    miaz = clean_view
    miaz.select_dropdown_value('Country', 'ES')
    miaz.pump(0.5)
    flowbox = miaz.widget('workspace-filter-tags')
    child = flowbox.get_first_child()
    assert child is not None, 'no filter chip shown'
    assert isinstance(child, Gtk.FlowBoxChild)
    assert child.get_focusable() is False
    chip = child.get_child()
    assert chip.measure(Gtk.Orientation.VERTICAL, -1)[0] >= 24
