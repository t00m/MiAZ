#!/usr/bin/python3

"""UI: the reusable widgets added in 0.3."""

import pytest

from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.frontend.desktop.widgets.chip import MiAZChip
from MiAZ.frontend.desktop.widgets.timelineview import TimelineCard
from MiAZ.frontend.desktop.widgets.workspace import COLUMN_FIT_STEPS, columns_fitted_out


def _tags(driver):
    """Every filter tag: the one for a list of documents, in the Show bar,
    then the banner's, in order."""
    tags = []
    child = driver.widget('workspace-shown-list').get_first_child()
    while child is not None:
        tags.append(child)
        child = child.get_next_sibling()
    flowbox = driver.widget('workspace-filter-tags')
    child = flowbox.get_first_child()
    while child is not None:
        tags.append(child.get_child())
        child = child.get_next_sibling()
    return tags


def _tag(driver, dropdown_key):
    # The Date tag is always shown, so a tag is looked up by its field.
    for chip in _tags(driver):
        if chip.has_css_class(f'miaz-chip-{dropdown_key}'):
            return chip
    return None


def test_filter_tag_is_a_chip_and_removes_its_filter(clean_view):
    clean_view.select_dropdown_value('Group', 'FIN')
    clean_view.wait_until(lambda: _tag(clean_view, 'Group') is not None,
                          message='a filter tag appears')
    chip = _tag(clean_view, 'Group')
    assert isinstance(chip, MiAZChip)
    assert chip.has_css_class('miaz-chip')
    chip.emit('clicked')
    clean_view.wait_until(lambda: _tag(clean_view, 'Group') is None,
                          message='the tag goes away')
    assert clean_view.dropdown('Group').get_selected() == 0


def test_a_plugin_filter_shows_a_chip_that_removes_it(clean_view):
    """A forgotten plugin filter used to hide documents with nothing on
    screen to say so."""
    dropdown = clean_view.widget('plugin-MiAZPeriodicity-dropdown')
    if dropdown is None:
        pytest.skip('MiAZPeriodicity is not loaded')

    def chip():
        for one in _tags(clean_view):
            if (one.get_tooltip_text() or '').endswith('Periodicity'):
                return one
        return None

    try:
        dropdown.set_selected(1)
        clean_view.wait_until(lambda: chip() is not None, message='a chip appears')
        chip().emit('clicked')
        clean_view.wait_until(lambda: chip() is None, message='the chip goes away')
        assert dropdown.get_selected() == 0
    finally:
        dropdown.set_selected(0)
        clean_view.pump(0.3)


def test_the_date_filter_lists_the_years_of_the_repository(clean_view):
    """Calendar years, before All documents, for "everything from 2025"."""
    model = clean_view.dropdown('Date').get_model()
    titles = [model.get_item(i).title for i in range(model.get_n_items())]
    assert '2026' in titles and '2024' in titles, titles
    assert titles.index('2026') < titles.index('All documents')
    clean_view.select_dropdown_value('Date', 'year:2024')
    shown = [item.id for item in clean_view.workspace.view.filter_model]
    assert shown and all(name.startswith('2024') for name in shown), shown


def test_rename_dialog_uses_the_date_entry_widget(clean_view):
    from MiAZ.frontend.desktop.widgets.dateentry import MiAZDateEntry
    from MiAZ.frontend.desktop.widgets.rename import MiAZRenameDialog
    widget = MiAZRenameDialog(clean_view.app)
    widget.set_data('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    clean_view.pump(0.3)
    assert isinstance(widget.date_entry, MiAZDateEntry)
    assert widget.entry_date.get_text() == '20260612'
    assert widget.date_entry.validate() is True
    widget.entry_date.set_text('20261301')
    assert widget.date_entry.validate() is False
    widget.dispose()


def test_preview_sheet_toggles_from_the_headerbar(clean_view):
    button = clean_view.widget('headerbar-button-preview')
    sheet = clean_view.widget('workspace-preview-sheet')
    assert sheet.get_open() is False
    button.set_active(True)
    clean_view.pump(0.3)
    assert sheet.get_open() is True
    button.set_active(False)
    clean_view.pump(0.3)
    assert sheet.get_open() is False


def test_closing_the_sheet_untoggles_the_headerbar_button(clean_view):
    # The sheet can be dragged shut, so the button cannot be the only thing
    # that knows whether the preview is up.
    button = clean_view.widget('headerbar-button-preview')
    sheet = clean_view.widget('workspace-preview-sheet')
    button.set_active(True)
    clean_view.pump(0.3)
    sheet.set_open(False)
    clean_view.pump(0.3)
    assert button.get_active() is False


def test_preview_follows_the_selection(clean_view):
    button = clean_view.widget('headerbar-button-preview')
    button.set_active(True)
    clean_view.pump(0.3)
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    preview = clean_view.widget('workspace-preview')
    clean_view.wait_until(
        lambda: preview.stack.get_visible_child_name() in ('picture', 'none'),
        message='the preview settles')
    # Sandbox documents are text files named .pdf, so there is nothing to render.
    assert preview.stack.get_visible_child_name() == 'none'
    assert preview.get_document().endswith('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    button.set_active(False)
    clean_view.pump(0.2)


def test_preview_shows_field_pills(clean_view):
    button = clean_view.widget('headerbar-button-preview')
    button.set_active(True)
    clean_view.pump(0.3)
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    preview = clean_view.widget('workspace-preview')
    clean_view.wait_until(lambda: preview.pills.get_visible(), message='pills appear')
    labels = []
    child = preview.pills.get_first_child()
    while child is not None:
        labels.append(child.get_label())
        child = child.get_next_sibling()
    # Descriptions, since a pill is for reading; the key is in the tooltip.
    assert labels == ['12/06/2026', 'Spain', 'Finance', 'Bank X', 'Invoice',
                      'mortgage', 'John Doe']
    assert preview.pills.get_first_child().has_css_class('miaz-pill-Date')
    assert preview.pills.get_first_child().get_tooltip_text() == 'Date: 20260612'
    button.set_active(False)
    clean_view.pump(0.2)


def test_timeline_page_exists_and_orders_by_date(clean_view):
    stack = clean_view.workspace.get_stack()
    assert stack.get_child_by_name('workspace-timeline') is None, (
        'the timeline is a view of the Documents page, not a tab of its own')
    assert clean_view.workspace.get_view_stack().get_child_by_name('timeline') is not None
    timeline = clean_view.widget('workspace-timeline')
    clean_view.wait_until(
        lambda: timeline.sort_model.get_n_items() == len(clean_view.displayed()),
        message='the timeline follows the filtered set')
    dates = [timeline.sort_model.get_item(i).date
             for i in range(timeline.sort_model.get_n_items())]
    assert dates == sorted(dates, reverse=True), 'newest first'


def test_a_long_concept_does_not_widen_the_timeline_card(clean_view):
    """Every card asks for the same width, so the spine sits in one place.

    The headline used to wrap, which meant a card asked for its whole concept
    on one line: a document called HOURLY LEAVE RATE CORRECTION RETROACTIVE
    RECALCULATION PAYSLIPS JAN AUG 2025 made its card half as wide again as
    the one under it, and the rule down the middle stepped sideways at every
    such row.

    The width is measured rather than the ellipsize setting read, so this
    still holds if the card changes size: what matters is that the headline
    and the text ask for less than the card, not the numbers themselves.
    """
    card = TimelineCard()
    window = Gtk.Window()
    window.set_child(card)
    try:
        widths = []
        for concept in ('RE 1', 'FM BUCH 2026',
                        'HOURLY LEAVE RATE CORRECTION RETROACTIVE '
                        'RECALCULATION PAYSLIPS JAN AUG 2025'):
            card.label_concept.set_text(concept)
            card.label_date.set_text('01/09/2025')
            card.label_text.set_text(f'Bank X sent John Doe this invoice about {concept}. ' * 3)
            clean_view.pump(0.1)
            widths.append(card.card.measure(Gtk.Orientation.HORIZONTAL, -1))
        assert len(set(widths)) == 1, f'the concept changes the card width: {widths}'
    finally:
        window.destroy()


def test_timeline_is_single_sided_with_many_parties(clean_view):
    # Alpha has three senders, so no two-party conversation.
    timeline = clean_view.widget('workspace-timeline')
    clean_view.wait_until(lambda: timeline.sort_model.get_n_items() > 0,
                          message='timeline has items')
    assert timeline.get_split() is None
    clean_view.workspace.show_view('timeline')
    clean_view.wait_until(lambda: _find_widget(timeline.listview, TimelineCard) is not None,
                          message='the timeline builds cards when shown')
    card = _find_widget(timeline.listview, TimelineCard)
    assert card.card.get_parent() is card.single, 'one column'
    assert card.single_row.get_visible() and not card.row.get_visible()
    # The same card, reused for an exchange between two.
    item = timeline.sort_model.get_item(0)
    card.update(item, None, (item.sentby_id, item.sentto_id), clean_view.app)
    assert card.card.get_parent() is card.left
    assert card.row.get_visible() and not card.single_row.get_visible()
    clean_view.workspace.show_view('details')
    clean_view.pump(0.3)


def test_timeline_splits_a_two_party_exchange(clean_view):
    clean_view.select_dropdown_value('SentBy', 'BANKX')
    timeline = clean_view.widget('workspace-timeline')
    clean_view.wait_until(lambda: timeline.get_split() == ('BANKX', 'JOHNDOE'),
                          message='two parties split the timeline')


def _timeline_rows(timeline):
    rows = 0
    child = timeline.listview.get_first_child()
    while child is not None:
        # The right-click menu is a child of the list too, and not a row.
        rows += not isinstance(child, Gtk.Popover)
        child = child.get_next_sibling()
    return rows


def test_timeline_builds_nothing_while_another_page_is_shown(clean_view):
    """The page nobody is looking at must cost nothing.

    An Adw.ViewStack measures the pages it is not showing, which was enough to
    make the timeline build a row per document, then each rendering a PDF, while
    the user sat on the document list. On a real repository that froze the
    window for twelve seconds every time the filter widened.
    """
    workspace = clean_view.workspace
    timeline = clean_view.widget('workspace-timeline')
    assert workspace.get_current_view() == 'details'
    assert timeline.listview.get_model() is None
    assert _timeline_rows(timeline) == 0

    workspace.show_view('timeline')
    clean_view.wait_until(lambda: timeline.listview.get_model() is not None,
                          message='the timeline takes its model when shown')
    clean_view.wait_until(lambda: _timeline_rows(timeline) > 0,
                          message='the timeline builds rows when shown')

    # Switching away has to give the model back: an Adw.ViewStack never unmaps
    # a page it has shown once, so nothing else would.
    workspace.show_view('details')
    clean_view.pump(0.4)
    assert timeline.listview.get_model() is None
    assert _timeline_rows(timeline) == 0


def _find_widget(widget, wtype):
    if isinstance(widget, wtype):
        return widget
    child = widget.get_first_child()
    while child is not None:
        found = _find_widget(child, wtype)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def test_mass_rename_date_dialog_uses_the_date_entry_widget(clean_view):
    from MiAZ.backend.models import Date
    from MiAZ.frontend.desktop.widgets.dateentry import MiAZDateEntry
    clean_view.select_documents(
        '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf',
        '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf')
    clean_view.service('massrename').rename_date(None, None, Date)
    clean_view.pump(0.5)
    entry = _find_widget(clean_view.widget('window'), MiAZDateEntry)
    assert entry is not None, 'the dialog carries a MiAZDateEntry'
    assert len(entry.get_text()) == 8
    # The date can be typed now, not only clicked for in the calendar.
    entry.set_sensitive(True)
    entry.set_text('20250102')
    clean_view.pump(0.3)
    assert entry.get_text() == '20250102'


def test_calendar_moves_to_a_short_month_from_a_31st(clean_view):
    """A month change must not be dropped because the day does not fit.

    Each Gtk.Calendar setter builds a date from the two fields it is not
    changing and refuses one that does not exist, so moving a calendar sitting
    on the 31st to February asked for February 31. GTK logged
    'gtk_calendar_set_month: assertion date != NULL failed', kept the old
    month, and the calendar quietly showed a date nobody asked for.
    """
    from MiAZ.frontend.desktop.services.factory import calendar_select_date
    calendar = Gtk.Calendar()
    calendar_select_date(calendar, 2026, 1, 31)
    assert calendar.get_date().format('%Y-%m-%d') == '2026-01-31'
    calendar_select_date(calendar, 2026, 2, 15)
    assert calendar.get_date().format('%Y-%m-%d') == '2026-02-15'
    # The leap day is the same trap one setter along: February 29 into a year
    # that has no February 29.
    calendar_select_date(calendar, 2024, 2, 29)
    assert calendar.get_date().format('%Y-%m-%d') == '2024-02-29'
    calendar_select_date(calendar, 2025, 3, 1)
    assert calendar.get_date().format('%Y-%m-%d') == '2025-03-01'


def test_preview_leads_with_the_concept_then_the_date(clean_view):
    """What names a document is its concept, so that is the heading.

    The filename is what the document is filed as, not what it is, and on a
    narrow screen there is room for one line that matters.
    """
    button = clean_view.widget('headerbar-button-preview')
    button.set_active(True)
    clean_view.pump(0.3)
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    preview = clean_view.widget('workspace-preview')
    clean_view.wait_until(lambda: preview.label_title.get_text() == 'mortgage',
                          message='the preview names the document')
    assert preview.label_title.get_text() == 'mortgage'
    assert preview.label_subtitle.get_text() == '12/06/2026'
    button.set_active(False)
    clean_view.pump(0.2)


def test_preview_zoom_buttons_change_the_page_width(clean_view):
    from MiAZ.frontend.desktop.widgets.docpreview import ZOOM_STEPS
    preview = clean_view.widget('workspace-preview')
    start = preview.get_zoom_width()
    assert start in ZOOM_STEPS

    preview.zoom_in()
    clean_view.pump(0.2)
    assert preview.get_zoom_width() > start

    preview.zoom_out()
    clean_view.pump(0.2)
    assert preview.get_zoom_width() == start

    # The ends clamp rather than running off the list.
    for _ in range(len(ZOOM_STEPS) + 3):
        preview.zoom_in()
    assert preview.get_zoom_width() == ZOOM_STEPS[-1]
    assert preview.button_zoom_in.get_sensitive() is False
    for _ in range(len(ZOOM_STEPS) + 3):
        preview.zoom_out()
    assert preview.get_zoom_width() == ZOOM_STEPS[0]
    assert preview.button_zoom_out.get_sensitive() is False
    assert preview.button_zoom_in.get_sensitive() is True
    preview._set_zoom(ZOOM_STEPS.index(start))


def _visible_widget(driver, name):
    widget = driver.widget(name)
    return widget is not None and widget.get_visible()


def test_narrow_collapses_the_headerbar(clean_view):
    """Narrow, the header bar has to fit a phone.

    The window could not be made narrower than 805px, so the breakpoint that
    rearranges MiAZ could never be reached. What costs the width is the page
    switcher, the window controls, the word on the Review toggle and the four
    per-selection buttons, so narrow mode takes all four out.
    """
    mainwindow = clean_view.widget('mainwindow')
    headerbar = clean_view.widget('headerbar')
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')

    assert mainwindow.get_property('narrow') is False
    assert headerbar.get_title_widget() is not None
    assert headerbar.get_show_end_title_buttons() is True
    assert _visible_widget(clean_view, 'headerbar-button-rename') is True
    assert _visible_widget(clean_view, 'headerbar-button-actions') is False

    mainwindow.set_property('narrow', True)
    clean_view.pump(0.3)
    try:
        assert headerbar.get_show_end_title_buttons() is False
        assert headerbar.get_show_start_title_buttons() is False
        # The four buttons become one menu holding the same actions.
        assert _visible_widget(clean_view, 'headerbar-button-rename') is False
        # Move to Trash stays a button: it is never hidden inside a menu.
        assert _visible_widget(clean_view, 'headerbar-button-delete') is True
        actions = clean_view.widget('headerbar-button-actions')
        assert actions.get_visible() is True
        # Preview and Copy names joined the menu when they left the bar.
        assert actions.get_menu_model().get_n_items() == 6
        model = actions.get_menu_model()
        labels = [model.get_item_attribute_value(i, 'label', None).get_string()
                  for i in range(model.get_n_items())]
        assert 'More' in labels
    finally:
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)
    assert _visible_widget(clean_view, 'headerbar-button-rename') is True
    assert _visible_widget(clean_view, 'headerbar-button-actions') is False
    assert headerbar.get_title_widget() is not None
    assert headerbar.get_show_end_title_buttons() is True


def test_nothing_in_the_bottom_bar_or_the_sheet_overflows_at_360(clean_view):
    """At phone width the selection bar and the preview header fit 360px.

    The bar kept Preview, Copy names, More and Clear, so Move to Trash was cut
    off, and the preview header kept both zoom buttons beside Open and Close.
    """
    mainwindow = clean_view.widget('mainwindow')
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf',
                                '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf')
    sheet = clean_view.widget('workspace-preview-sheet')
    preview = clean_view.widget('workspace-preview')
    mainwindow.set_property('narrow', True)
    sheet.set_open(True)
    clean_view.pump(0.5)
    try:
        bar = clean_view.widget('workspace-selection-bar')
        boxes = [clean_view.widget(n) for n in (
            'workspace-selection-start', 'workspace-selection-center',
            'workspace-selection-end')]
        total = sum(b.measure(Gtk.Orientation.HORIZONTAL, -1)[0] for b in boxes)
        assert total <= 360, f'bar boxes ask for {total}px'
        assert bar.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360
        header = preview.header
        assert header.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360
        assert _visible_widget(clean_view, 'headerbar-button-delete') is True
        assert not preview.box_zoom.get_visible()
        assert preview.menu_zoom.get_visible()
    finally:
        sheet.set_open(False)
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)
    assert preview.box_zoom.get_visible()
    assert not preview.menu_zoom.get_visible()


def test_the_switcher_bar_stays_hidden_while_it_has_no_stack(clean_view):
    """A switcher bar with no stack would reveal an empty strip."""
    mainwindow = clean_view.widget('mainwindow')
    bar = clean_view.widget('window-view-switcher-bar')
    stack = bar.get_stack()
    try:
        bar.set_stack(None)
        mainwindow.set_property('narrow', True)
        clean_view.pump(0.3)
        assert not bar.get_reveal()
    finally:
        bar.set_stack(stack)
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)


def test_narrow_keeps_the_sidebar_and_the_pages_reachable(clean_view):
    """Narrow, the sidebar toggle and a page switcher must exist.

    The page switcher leaves the header bar when narrow and the toggle
    follows a setting that may be off, so a phone had no way to the sidebar
    or to the Browser and Notes pages.
    """
    mainwindow = clean_view.widget('mainwindow')
    appconf = clean_view.app.get_config('App')
    original = appconf.get('sidebar-button-visible')
    try:
        appconf.set('sidebar-button-visible', False)
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)
        mainwindow.set_property('narrow', True)
        clean_view.pump(0.3)
        assert clean_view.widget('headerbar-button-sidebar-toggle').get_visible()
        assert clean_view.widget('window-view-switcher-bar').get_reveal()
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)
        assert not clean_view.widget('headerbar-button-sidebar-toggle').get_visible()
        assert not clean_view.widget('window-view-switcher-bar').get_reveal()
    finally:
        appconf.set('sidebar-button-visible', original)
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)


def test_workspace_stack_does_not_size_to_its_widest_page(clean_view):
    """One wide page must not set the floor for the whole window.

    An Adw.ViewStack is homogeneous by default, so it asks every page how wide
    it wants to be and takes the largest. A plugin page wanting 519px made a
    narrow window impossible even though it was not on screen.
    """
    stack = clean_view.workspace.get_stack()
    assert stack.get_hhomogeneous() is False
    assert stack.get_vhomogeneous() is False


def _grid_cells(grid):
    """Count the document cells, not every child widget.

    Gtk.GridView keeps internal children of its own (the rubberband, for one),
    so counting direct children answered 1 for an empty grid.
    """
    from MiAZ.frontend.desktop.widgets.gridview import GridCell

    def walk(widget):
        found = 0
        child = widget.get_first_child()
        while child is not None:
            found += 1 if isinstance(child, GridCell) else walk(child)
            child = child.get_next_sibling()
        return found

    return walk(grid.gridview)


def _first_grid_cell(grid):
    from MiAZ.frontend.desktop.widgets.gridview import GridCell

    def walk(widget):
        child = widget.get_first_child()
        while child is not None:
            if isinstance(child, GridCell):
                return child
            found = walk(child)
            if found is not None:
                return found
            child = child.get_next_sibling()
        return None

    return walk(grid.gridview)


def test_grid_cell_carries_the_seven_fields(clean_view):
    """A cell is the whole filename, read: the country and the date above the
    page with the group, the purpose and the sender under them, then the
    concept below. Descriptions on the cell, keys in the tooltip, and the
    recipient only there."""
    workspace = clean_view.workspace
    grid = clean_view.widget('workspace-grid')
    workspace.show_view('grid')
    clean_view.wait_until(lambda: _grid_cells(grid) > 0,
                          message='the grid builds cells when shown')
    clean_view.select_dropdown_value('SentBy', 'BANKX')
    clean_view.wait_until(
        lambda: clean_view.displayed() == [
            '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf'],
        message='one document left')
    clean_view.wait_until(lambda: _grid_cells(grid) == 1,
                          message='one cell left')

    cell = _first_grid_cell(grid)
    assert cell.label_group.get_text() == 'Finance'
    assert cell.label_sentby.get_text() == 'Invoice sent by Bank X'
    assert cell.label_concept.get_text() == 'mortgage'
    assert not hasattr(cell, 'label_sentto'), (
        'the recipient is in the tooltip, not a line of its own')
    assert '2026' in cell.label_date.get_text()
    assert cell.flag.get_visible(), 'the country is a flag, not a code'
    assert cell.label_group.get_tooltip_text() == 'Group: FIN'
    assert cell.label_sentby.get_tooltip_text() == (
        'Purpose: INV\nSent by: BANKX\nSent to: JOHNDOE')
    for label in (cell.label_group, cell.label_sentby, cell.label_concept):
        assert 'dim-label' not in label.get_css_classes(), (
            'the fields that name the document are not dimmed')

    workspace.show_view('details')
    clean_view.pump(0.3)


def test_grid_page_shows_documents_as_pages(clean_view):
    from MiAZ.frontend.desktop.widgets.gridview import ICON_SIZES
    workspace = clean_view.workspace
    assert workspace.get_stack().get_child_by_name('workspace-grid') is None, (
        'the grid is a view of the Documents page, not a tab of its own')
    assert workspace.get_view_stack().get_child_by_name('grid') is not None
    grid = clean_view.widget('workspace-grid')

    # Hidden, it costs nothing: no model, no cells, no page rendered.
    assert grid.gridview.get_model() is None
    assert _grid_cells(grid) == 0

    workspace.show_view('grid')
    clean_view.wait_until(lambda: _grid_cells(grid) > 0,
                          message='the grid builds cells when shown')
    assert grid.get_icon_size() == 256, 'the default page is 256px'

    cell = grid.gridview.get_first_child()
    while cell is not None and not hasattr(cell, 'get_child'):
        cell = cell.get_next_sibling()
    workspace.show_view('details')
    clean_view.pump(0.4)
    assert grid.gridview.get_model() is None
    assert _grid_cells(grid) == 0
    assert ICON_SIZES[0] < 256 < ICON_SIZES[-1], 'it goes smaller and larger'


def test_grid_size_buttons_clamp_and_resize(clean_view):
    from MiAZ.frontend.desktop.widgets.gridview import ICON_SIZES
    grid = clean_view.widget('workspace-grid')
    start = grid.get_icon_size()

    grid.bigger()
    clean_view.pump(0.2)
    assert grid.get_icon_size() > start

    grid.smaller()
    clean_view.pump(0.2)
    assert grid.get_icon_size() == start

    for _ in range(len(ICON_SIZES) + 3):
        grid.bigger()
    assert grid.get_icon_size() == ICON_SIZES[-1]
    assert grid.button_bigger.get_sensitive() is False
    for _ in range(len(ICON_SIZES) + 3):
        grid.smaller()
    assert grid.get_icon_size() == ICON_SIZES[0]
    assert grid.button_smaller.get_sensitive() is False
    assert grid.button_bigger.get_sensitive() is True
    grid.set_icon_size(ICON_SIZES.index(start))


def test_grid_columns_follow_the_icon_size(clean_view):
    """Gtk.GridView keeps a buffer of about 32 rows, so cells built is 32 times
    max-columns however small the window is. A fixed 24 meant 769 cells and 769
    pages queued to render for a screen holding a dozen."""
    grid = clean_view.widget('workspace-grid')
    start = grid.get_icon_size()
    columns = {}
    for level, size in enumerate([128, 256, 512]):
        from MiAZ.frontend.desktop.widgets.gridview import ICON_SIZES
        grid.set_icon_size(ICON_SIZES.index(size))
        clean_view.pump(0.2)
        columns[size] = grid.gridview.get_max_columns()
    assert columns[512] < columns[256] <= columns[128]
    assert columns[128] <= 12, 'never more than a real screen could show'
    from MiAZ.frontend.desktop.widgets.gridview import ICON_SIZES
    grid.set_icon_size(ICON_SIZES.index(start))


def test_rename_preview_is_a_bottom_sheet_raised_by_the_preview_button(clean_view):
    """The fields keep the width of the dialog until the page is asked for.

    The preview used to sit to the left of the seven fields and read the
    document as the dialog opened, so every rename paid for a rendered page
    whether or not anyone wanted to look at one.
    """
    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    clean_view.service('actions').document_rename()
    clean_view.wait_until(lambda: clean_view.widget('dialog-rename') is not None,
                          message='the rename dialog opens')
    dialog = clean_view.widget('dialog-rename')
    sheet = clean_view.widget('rename-preview-sheet')
    preview = clean_view.widget('rename-preview')
    button = clean_view.widget('rename-button-preview')
    try:
        assert sheet.get_open() is False, 'the sheet starts closed'
        assert button.get_active() is False
        assert preview.get_document() is None, 'nothing is read until it is asked for'

        button.set_active(True)
        clean_view.pump(0.4)
        assert sheet.get_open() is True
        clean_view.wait_until(lambda: preview.get_document() is not None,
                              message='the document reaches the preview')
        assert preview.get_document().endswith(
            '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')

        # Dragging the sheet shut has to release the button too.
        sheet.set_open(False)
        clean_view.pump(0.4)
        assert button.get_active() is False
    finally:
        dialog.emit('response', 'cancel')
        clean_view.pump(0.4)


def test_view_toolbar_switches_the_documents_page(clean_view):
    """Details, grid and timeline are one page with a toolbar, not three tabs.

    They are three shapes of the same documents under the same filters, and a
    tab says "somewhere else" when none of them is.
    """
    workspace = clean_view.workspace
    buttons = clean_view.widget('workspace-view-buttons')
    assert buttons is not None, 'the Documents page carries a view toolbar'
    assert workspace.get_current_view() == 'details'

    # Only Documents, Browser and whatever plugins add are tabs.
    stack = workspace.get_stack()
    tabs = set()
    child = stack.get_first_child()
    while child is not None:
        page = stack.get_page(child)
        if page is not None:
            tabs.add(page.get_name())
        child = child.get_next_sibling()
    assert 'workspace-default' in tabs
    assert 'workspace-grid' not in tabs
    assert 'workspace-timeline' not in tabs

    for name in ('grid', 'timeline', 'details'):
        workspace.show_view(name)
        clean_view.pump(0.3)
        assert workspace.get_current_view() == name
        assert workspace._view_buttons[name].get_active() is True


def test_grid_shares_the_selection_with_the_document_list(clean_view):
    """Selecting in the grid is selecting in the workspace.

    The grid had a selection model of its own, so a document picked there was
    invisible to the header bar buttons, to the plugins and to the preview.
    """
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    grid = clean_view.widget('workspace-grid')
    workspace.show_view('grid')
    clean_view.wait_until(lambda: grid.gridview.get_model() is not None,
                          message='the grid takes its model')
    assert grid.gridview.get_model() is view.get_selection(), (
        'the grid must use the document list selection, not a copy of it')

    model = view.get_model_filter()
    target = None
    for position in range(len(model)):
        if model.get_item(position).id.startswith('20260612'):
            target = position
            break
    assert target is not None
    grid.gridview.get_model().unselect_all()
    grid.gridview.get_model().select_item(target, True)
    clean_view.pump(0.5)
    selected = [item.id for item in workspace.get_selected_items()]
    assert selected == ['20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf']
    workspace.show_view('details')
    clean_view.pump(0.3)


def test_grid_has_the_same_context_menu_as_the_document_list(clean_view):
    grid = clean_view.widget('workspace-grid')
    assert grid._context_popover is not None
    grid._on_right_click(None, 1, 10, 10)
    clean_view.pump(0.3)
    assert grid._context_popover.get_menu_model() is clean_view.widget(
        'workspace-menu-selection'), 'the grid shows the workspace selection menu'
    grid._context_popover.popdown()
    clean_view.pump(0.2)


def test_context_menu_submenus_open_as_popovers_of_their_own(clean_view):
    """A Gtk.PopoverMenu is sized when it pops up and does not grow
    afterwards. Sliding a submenu into it therefore squeezed anything taller
    than the menu it came from into the height already on screen, which is
    how the plugin categories ended up behind a scrollbar. Nested, each
    submenu is a popup of its own, sized for what it holds."""
    for key in ('workspace-view', 'workspace-grid', 'workspace-filenames'):
        popover = clean_view.widget(key)._context_popover
        assert popover.get_flags() & Gtk.PopoverMenuFlags.NESTED, key


def test_a_timeline_card_tells_the_document_in_words(clean_view):
    """Descriptions, not keys, and no picture; the file name is one hover away."""
    workspace = clean_view.workspace
    timeline = clean_view.widget('workspace-timeline')
    workspace.show_view('timeline')
    clean_view.wait_until(lambda: _find_widget(timeline.listview, TimelineCard) is not None,
                          message='the timeline builds cards when shown')
    clean_view.pump(0.3)
    card = _find_widget(timeline.listview, TimelineCard)
    item = timeline.sort_model.get_item(0)
    text = card.label_text.get_text()
    for value in (item.sentby_dsc, item.sentto_dsc, item.country_dsc, item.group_dsc):
        assert value in text, (value, text)
    # The heading says these.
    assert card.label_concept.get_text() == item.subtitle
    assert item.date[:4] in card.label_date.get_text()
    assert f'“{item.subtitle}”' not in text
    assert item.purpose_dsc.lower() in text.lower(), text
    assert _find_widget(card, Gtk.Picture) is None
    assert card.card.get_tooltip_text() == item.id
    workspace.show_view('details')
    clean_view.pump(0.3)


def test_filenames_view_shows_raw_names_and_shares_the_selection(clean_view):
    """The keys have a view of their own: the filename as it is on disk."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    names = clean_view.widget('workspace-filenames')
    assert names.listview.get_model() is None, 'nothing is built while hidden'

    workspace.show_view('filenames')
    clean_view.wait_until(lambda: names.listview.get_model() is not None,
                          message='the view takes its model when shown')
    assert names.listview.get_model() is view.get_selection()
    clean_view.wait_until(lambda: names.listview.get_first_child() is not None,
                          message='rows are built')
    row = names.listview.get_first_child().get_first_child()
    text = row.label.get_text()
    assert text in clean_view.displayed(), 'the row is the filename itself'
    assert '-' in text and text.endswith('.pdf')

    model = view.get_model_filter()
    target = next(p for p in range(len(model))
                  if model.get_item(p).id.startswith('20260612'))
    names.listview.get_model().unselect_all()
    names.listview.get_model().select_item(target, True)
    clean_view.pump(0.5)
    selected = [item.id for item in workspace.get_selected_items()]
    assert selected == ['20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf']

    names._on_right_click(None, 1, 10, 10)
    clean_view.pump(0.3)
    assert names._context_popover.get_menu_model() is clean_view.widget(
        'workspace-menu-selection')
    names._context_popover.popdown()
    workspace.show_view('details')
    clean_view.pump(0.3)
    assert names.listview.get_model() is None, 'hidden again, no model'


def test_filenames_view_sorts_by_any_field(clean_view):
    """The header sorts the documents, not a copy of them.

    Sorting is one thing in this workspace: the views are shapes of the same
    ordered set, so the header drives the document list's own sorter and the
    Details view agrees with what the Filenames view shows.
    """
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    names = clean_view.widget('workspace-filenames')
    workspace.show_view('filenames')
    clean_view.wait_until(lambda: names.listview.get_model() is not None,
                          message='the view takes its model when shown')

    names._header_buttons['Concept'].emit('clicked')
    clean_view.pump(0.4)
    concepts = [name.split('-')[5] for name in clean_view.displayed()]
    assert concepts == sorted(concepts), concepts
    sorter = view.cv.get_sorter()
    assert sorter.get_primary_sort_column() is view.column_subtitle
    assert names._header_arrows['Concept'].get_visible()
    assert names._header_buttons['Concept'].has_css_class('miaz-header-active')

    names._header_buttons['Concept'].emit('clicked')
    clean_view.pump(0.4)
    reversed_concepts = [name.split('-')[5] for name in clean_view.displayed()]
    assert reversed_concepts == sorted(concepts, reverse=True), reversed_concepts

    names._header_buttons['Date'].emit('clicked')
    clean_view.pump(0.4)
    dates = [name.split('-')[0] for name in clean_view.displayed()]
    assert dates == sorted(dates), dates
    assert not names._header_arrows['Concept'].get_visible()
    assert names._header_arrows['Date'].get_visible()

    # The extension is not one of the seven fields, but the row ends with it.
    names._header_buttons['Extension'].emit('clicked')
    clean_view.pump(0.4)
    assert sorter.get_primary_sort_column() is view.column_extension
    assert names._header_arrows['Extension'].get_visible()
    assert not names._header_arrows['Date'].get_visible()

    # Sorting from the document list moves the header, since it is one sorter.
    view.cv.sort_by_column(view.column_sentby, Gtk.SortType.ASCENDING)
    clean_view.pump(0.4)
    assert names._header_arrows['SentBy'].get_visible()
    assert not names._header_arrows['Extension'].get_visible()

    workspace.show_view('details')
    clean_view.pump(0.3)


def _in_box(box, widget):
    child = box.get_first_child()
    while child is not None:
        if child is widget:
            return True
        child = child.get_next_sibling()
    return False


def test_every_document_action_lives_in_the_bottom_bar(clean_view):
    """Add, Preview and the selection actions share the bar under the list.

    Add needs no selection, so the bar is always shown; what needs one comes
    and goes with it. Plugins add their buttons to 'headerbar-right-box', so
    it travels with them.
    """
    bar = clean_view.widget('workspace-selection-bar')
    center = clean_view.widget('workspace-selection-center')
    assert _in_box(clean_view.widget('workspace-selection-start'),
                   clean_view.widget('headerbar-button-add'))
    for key in ('headerbar-button-view', 'headerbar-button-preview',
                'headerbar-button-rename', 'headerbar-button-massrename',
                'selection-button-copy-names', 'selection-button-more',
                'headerbar-button-actions', 'headerbar-right-box'):
        assert _in_box(center, clean_view.widget(key)), key
    assert _in_box(clean_view.widget('workspace-selection-end'),
                   clean_view.widget('headerbar-button-delete'))

    clean_view.workspace.view.get_selection().unselect_all()
    clean_view.pump(0.3)
    assert bar.get_revealed() is True
    assert clean_view.widget('headerbar-button-add').get_visible() is True
    for key in ('workspace-selection-label', 'workspace-selection-clear',
                'headerbar-button-preview', 'headerbar-button-rename',
                'headerbar-button-delete'):
        assert clean_view.widget(key).get_visible() is False, key

    clean_view.select_documents('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    clean_view.pump(0.3)
    assert clean_view.widget('workspace-selection-label').get_text() == '1 selected'
    for key in ('workspace-selection-label', 'workspace-selection-clear',
                'headerbar-button-preview', 'headerbar-button-rename',
                'headerbar-button-delete'):
        assert clean_view.widget(key).get_visible() is True, key

    clean_view.widget('workspace-selection-clear').emit('clicked')
    clean_view.pump(0.3)
    assert clean_view.widget('headerbar-button-rename').get_visible() is False
    assert bar.get_revealed() is True


def test_plugin_views_are_named_like_the_built_in_ones(clean_view):
    """A view a plugin adds shows its name next to its icon."""
    from gi.repository import Adw, Gtk as _Gtk

    workspace = clean_view.workspace
    workspace.add_view('probe', 'view-list-symbolic', 'Probe view', _Gtk.Label())
    try:
        content = workspace._view_buttons['probe'].get_child()
        assert isinstance(content, Adw.ButtonContent)
        assert content.get_label() == 'Probe view'
    finally:
        workspace.remove_view('probe')


def test_toolbar_end_follows_the_view(clean_view):
    """Columns belong to the table, page size to the grid."""
    workspace = clean_view.workspace
    columns = clean_view.widget('workspace-button-columns')
    grid = clean_view.widget('workspace-grid')
    controls = workspace._grid_controls

    workspace.show_view('details')
    clean_view.pump(0.3)
    assert columns.get_visible() is True
    assert controls.get_visible() is False

    workspace.show_view('grid')
    clean_view.pump(0.3)
    assert columns.get_visible() is False
    assert controls.get_visible() is True
    assert _in_box(clean_view.widget('workspace-toolbar-end'), controls)

    workspace.show_view('timeline')
    clean_view.pump(0.3)
    assert columns.get_visible() is False
    assert controls.get_visible() is False
    workspace.show_view('details')
    clean_view.pump(0.3)


def test_view_menu_toggles_column_visibility(clean_view):
    """The View menu says what the table is actually doing."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    action = workspace._column_actions['column_purpose']
    column = view.column_purpose

    assert action.get_state().get_boolean() == column.get_visible()
    was = column.get_visible()
    action.change_state(GLib.Variant.new_boolean(not was))
    clean_view.pump(0.3)
    assert column.get_visible() is (not was)
    assert action.get_state().get_boolean() is (not was)

    action.change_state(GLib.Variant.new_boolean(was))
    clean_view.pump(0.3)
    assert column.get_visible() is was


def test_the_column_chooser_agrees_with_the_table_from_the_start(clean_view):
    """Country and Extension are hidden by default; the chooser used to show
    them ticked, because it was built before the defaults were applied."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    fitted_out = columns_fitted_out(workspace.get_column_fit_level())
    for name, _title in workspace._COLUMNS:
        action = workspace._column_actions[name]
        shown = action.get_state().get_boolean() and name not in fitted_out
        assert shown == getattr(view, name).get_visible(), name


def test_columns_give_way_in_order_as_the_table_narrows():
    """Amount, Notes and Projects go first, Date last; Concept never goes."""
    order = [keys for _width, keys in COLUMN_FIT_STEPS]
    assert order == [
        ('extra-oikos-amount', 'extra-notes', 'extra-projects'),
        ('column_sentby',), ('column_sentto',), ('column_icon_type',),
        ('column_flag', 'column_country'), ('column_group',),
        ('column_purpose',), ('column_date',)]
    widths = [width for width, _keys in COLUMN_FIT_STEPS]
    assert widths == sorted(widths, reverse=True)
    assert columns_fitted_out(0) == set()
    assert columns_fitted_out(2) == {'extra-oikos-amount', 'extra-notes',
                                     'extra-projects', 'column_sentby'}
    everything = columns_fitted_out(len(COLUMN_FIT_STEPS))
    assert 'column_subtitle' not in everything


def test_a_narrow_table_hides_columns_without_forgetting_the_choice(clean_view, monkeypatch):
    """The width overrides the chooser only while the table is narrow, and
    greys the entries it overrides."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    level = {'value': len(COLUMN_FIT_STEPS)}
    monkeypatch.setattr(workspace, 'get_column_fit_level', lambda: level['value'])
    try:
        workspace._on_column_fit_changed()
        for name in ('column_date', 'column_sentby', 'column_group'):
            assert getattr(view, name).get_visible() is False, name
            action = workspace._column_actions[name]
            assert action.get_enabled() is False, name
            assert action.get_state().get_boolean() is True, name
        assert view.column_subtitle.get_visible() is True
        notes = workspace._extra_columns.get('notes')
        if notes is not None:
            assert notes[0].get_visible() is False

        # One step wider than the narrowest: Date is back, Purpose is not.
        level['value'] = len(COLUMN_FIT_STEPS) - 1
        workspace._on_column_fit_changed()
        assert view.column_date.get_visible() is True
        assert workspace._column_actions['column_date'].get_enabled() is True
        assert view.column_purpose.get_visible() is False
    finally:
        level['value'] = 0
        workspace._on_column_fit_changed()
    for name in ('column_date', 'column_sentby', 'column_group', 'column_purpose'):
        assert getattr(view, name).get_visible() is True, name
        assert workspace._column_actions[name].get_enabled() is True, name


def test_a_column_choice_is_remembered(clean_view):
    """Saved at app scope, so it survives a restart and a repository switch."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    appconf = clean_view.app.get_config('App')
    action = workspace._column_actions['column_extension']
    was = view.column_extension.get_visible()
    try:
        action.change_state(GLib.Variant.new_boolean(not was))
        clean_view.pump(0.2)
        assert appconf.get('workspace-columns')['column_extension'] is (not was)
        # What a fresh start does: defaults first, then the saved choice.
        workspace.set_default_columnview_attrs()
        assert view.column_extension.get_visible() is (not was)
        assert action.get_state().get_boolean() is (not was)
    finally:
        action.change_state(GLib.Variant.new_boolean(was))
        clean_view.pump(0.2)


def test_preview_hide_button_closes_the_sheet(clean_view):
    button = clean_view.widget('headerbar-button-preview')
    sheet = clean_view.widget('workspace-preview-sheet')
    preview = clean_view.widget('workspace-preview')
    button.set_active(True)
    clean_view.pump(0.3)
    assert sheet.get_open() is True
    preview.button_hide.emit('clicked')
    clean_view.pump(0.4)
    assert sheet.get_open() is False
    assert button.get_active() is False


def test_preview_panel_grows_with_the_page(clean_view):
    """Zooming in has to make room for the bigger page, or it cannot be seen."""
    preview = clean_view.widget('workspace-preview')
    button = clean_view.widget('headerbar-button-preview')
    button.set_active(True)
    clean_view.pump(0.3)
    start_zoom = preview.get_zoom_width()
    small = preview.get_size_request().height
    preview.zoom_in()
    clean_view.pump(0.3)
    assert preview.get_size_request().height > small
    preview.zoom_out()
    clean_view.pump(0.3)
    assert preview.get_size_request().height == small
    assert preview.get_zoom_width() == start_zoom
    button.set_active(False)
    clean_view.pump(0.2)


def test_showing_an_explicit_list_of_documents(clean_view):
    """A report that names documents has to be able to put them on screen.

    The documents a health check finds are usually the broken ones, which the
    ordinary view hides: they are pending, or their date does not parse. Both
    checks are lifted while an explicit list is being shown.
    """
    workspace = clean_view.workspace
    everything = clean_view.displayed()
    assert len(everything) > 1, 'need more than one document to narrow to one'
    wanted = everything[0]

    workspace.show_documents([wanted], label='A health check')
    clean_view.wait_until(lambda: clean_view.displayed() == [wanted],
                          message='the view narrows to the named document')
    assert workspace.get_shown_documents() == frozenset({wanted})
    assert workspace.get_current_view() == 'details'

    # It is a filter like any other: visible in the bar, removable there.
    tag = _tag(clean_view, 'Concept')
    assert tag is not None, 'the restriction shows as a tag'
    assert 'A health check' in tag.label.get_text()

    tag.emit('clicked')
    clean_view.wait_until(lambda: len(clean_view.displayed()) == len(everything),
                          message='removing the tag brings everything back')
    assert workspace.get_shown_documents() is None


def test_clearing_filters_drops_the_explicit_list(clean_view):
    """Clear filters after a Doctor "Show" used to leave the workspace empty.

    The explicit list survived the reset. Both it and the date are filters, so
    clearing has to bring every ordinary document back: since the 2026
    redesign (finding F-01) the date goes back to All documents rather than
    to the nearest recent preset.
    """
    workspace = clean_view.workspace
    sidebar = clean_view.widget('sidebar')
    oldest = '20240101-DE-ADM-CITY-NTF-permit-JOHNDOE.pdf'
    newest = '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf'
    assert oldest in clean_view.displayed()
    workspace.show_documents([oldest], label='A health check')
    clean_view.wait_until(lambda: clean_view.displayed() == [oldest],
                          message='the view narrows to the named document')

    sidebar.clear_filters()
    clean_view.wait_until(
        lambda: oldest in clean_view.displayed() and newest in clean_view.displayed(),
        message='clearing filters shows every document again')
    assert workspace.get_shown_documents() is None
    assert _tag(clean_view, 'Concept') is None, 'the "Showing" tag is gone'
    preset = clean_view.dropdown('Date').get_selected_item().preset
    assert preset == 'all-documents'


def test_showing_documents_the_ordinary_view_hides(clean_view):
    """The sandbox keeps one document whose sender the configuration lacks."""
    workspace = clean_view.workspace
    hidden = '20260401-ES-FIN-STRANGER-INV-unknown-JOHNDOE.pdf'
    assert hidden not in clean_view.displayed(), 'it is pending, so it is hidden'

    workspace.show_documents([hidden], label='Pending')
    clean_view.wait_until(lambda: clean_view.displayed() == [hidden],
                          message='a pending document can still be shown')
    workspace.clear_documents()
    clean_view.wait_until(lambda: hidden not in clean_view.displayed(),
                          message='and hidden again afterwards')


def test_showing_documents_overrides_the_filters_in_effect(clean_view):
    """The list is the whole request, so the sidebar cannot veto it.

    A Doctor "Show" with Review on showed nothing at all: Review asks for
    pending documents, an explicit list lifts the pending check, and the two
    together match nothing. Anything in the search box, or a field narrowed to
    a value the named documents do not use, hid them the same way.
    """
    workspace = clean_view.workspace
    review = clean_view.widget('workspace-togglebutton-pending-docs')
    search = clean_view.widget('searchentry')
    wanted = ['20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf',
              '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf']
    try:
        clean_view.select_dropdown_value('Country', 'DE')
        search.set_text('nothing matches this')
        review.set_active(True)
        clean_view.pump(0.5)

        workspace.show_documents(wanted, label='A health check')
        clean_view.wait_until(
            lambda: sorted(clean_view.displayed()) == sorted(wanted),
            message='the named documents, whatever the filters said')
        assert not review.get_active(), 'Review would hide every named document'
        assert search.get_text() == '', 'the search box is cleared, not ignored'
        country = clean_view.dropdown('Country').get_selected_item()
        assert country.id == 'Any', 'the field filters are cleared too'
    finally:
        review.set_active(False)
        workspace.clear_documents()
        clean_view.pump(0.5)


def test_review_toggle_sits_next_to_the_view_buttons(clean_view):
    """Review chooses which documents are on screen, like the view buttons do."""
    start = clean_view.widget('workspace-toolbar-start')
    review = clean_view.widget('workspace-togglebutton-pending-docs')
    views = clean_view.widget('workspace-view-buttons')
    assert start is not None
    assert review.get_parent() is start
    assert views.get_parent() is start
    assert views.get_next_sibling() is review, 'Review comes right after the views'


def _bubbles(conversation):
    count = 0
    child = conversation.thread.get_first_child()
    while child is not None:
        count += 1
        child = child.get_next_sibling()
    return count


def test_conversation_view_groups_by_concept_and_reads_as_an_exchange(clean_view):
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-view')
    conversation = clean_view.widget('workspace-conversation')
    assert workspace.get_view_stack().get_child_by_name('conversation') is conversation

    # Hidden, it has built nothing.
    assert conversation.get_conversations() == []
    assert _bubbles(conversation) == 0

    workspace.show_view('conversation')
    clean_view.pump(0.5)
    # The sandbox holds one document per concept, so nothing is an exchange
    # until single documents are let in.
    assert conversation.get_conversations() == []
    conversation.check_exchanges.set_active(False)
    # Remembered: a view built later starts the same way.
    from MiAZ.frontend.desktop.widgets.conversationview import MiAZConversationView
    assert MiAZConversationView(clean_view.app).check_exchanges.get_active() is False
    clean_view.pump(0.5)
    titles = [c.title for c in conversation.get_conversations()]
    assert titles == ['mortgage', 'electricity', 'permit'], 'newest activity first'
    assert conversation.get_owner() == 'JOHNDOE', 'the party on most documents'
    assert conversation.get_open().title == 'mortgage'
    assert _bubbles(conversation) == 1

    # Clicking a bubble selects the document in the workspace.
    bubble = conversation.thread.get_first_child()
    assert bubble.has_css_class('miaz-bubble-in'), 'the bank sent it, so it is incoming'

    # The document told in words, with no picture of it.
    assert bubble.label_text.get_text() == (
        'Sent John Doe this invoice about “mortgage”. '
        'It is filed under Finance, Spain. No other document is about this.')
    assert _find_widget(bubble, Gtk.Picture) is None
    item = conversation.get_open().messages[0].payload
    conversation._select(item)
    clean_view.pump(0.4)
    selected = [i.id for i in workspace.get_selected_items()]
    assert selected == ['20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf']

    # Opening another conversation replaces the bubbles.
    conversation.list_selection.set_selected(2)
    clean_view.pump(0.3)
    assert conversation.get_open().title == 'permit'
    assert _bubbles(conversation) == 1

    conversation.check_exchanges.set_active(True)
    workspace.show_view('details')
    clean_view.pump(0.3)


def test_a_conversation_opens_at_its_newest_document(clean_view):
    """The newest bubble is on top, and another conversation starts there too."""
    from MiAZ.backend.conversation import conversations, Message
    items = list(clean_view.service('index').documents())
    dated = sorted(items, key=lambda i: i.date)

    def build(concept):
        return conversations([Message(i.date, i.sentby_id, i.sentto_id, concept, i)
                              for i in dated])[0]

    clean_view.workspace.show_view('conversation')
    clean_view.pump(0.4)
    view = clean_view.widget('workspace-conversation')
    adjustment = view._thread_scroll.get_vadjustment()
    view._open_conversation(build('first'))
    assert view._bubbles[0].get_tooltip_text() == dated[-1].id
    # Room to scroll, however tall the window is.
    adjustment.configure(300, 0, 1000, 10, 100, 100)
    view._open_conversation(build('first'))
    assert adjustment.get_value() == 300, 'a refresh keeps the place'
    view._open_conversation(build('second'))
    assert adjustment.get_value() == 0
    clean_view.workspace.show_view('details')
    clean_view.pump(0.3)


def _select_document(driver, name):
    selection = driver.widget('workspace-view').get_selection()
    model = driver.widget('workspace-view').get_model_filter()
    position = next(i for i in range(len(model)) if model.get_item(i).id == name)
    selection.select_item(position, True)
    driver.pump(0.2)


def _marked(model):
    chosen = model.get_selection()
    return [model.get_item(chosen.get_nth(i)).id for i in range(chosen.get_size())]


def test_the_timeline_shares_the_selection(clean_view):
    """Both ways, by document: the two lists are in a different order."""
    workspace = clean_view.workspace
    timeline = clean_view.widget('workspace-timeline')
    newest, oldest = sorted(clean_view.displayed(), reverse=True)[::2]
    _select_document(clean_view, oldest)
    workspace.show_view('timeline')
    clean_view.pump(0.4)
    try:
        assert _marked(timeline.marked) == [oldest]
        timeline.marked.select_item(0, True)
        clean_view.pump(0.2)
        assert [i.id for i in workspace.get_selected_items()] == [newest]
        workspace._on_select_none()
        assert _marked(timeline.marked) == []
    finally:
        workspace._on_select_none()
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_a_conversation_marks_the_selected_document(clean_view):
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-conversation')
    workspace._on_select_none()
    workspace.show_view('conversation')
    view.check_exchanges.set_active(False)
    clean_view.pump(0.5)
    try:
        bubble = view._bubbles[0]
        assert not bubble.has_css_class('miaz-bubble-selected')
        _select_document(clean_view, bubble.doc_id)
        assert bubble.has_css_class('miaz-bubble-selected')
        workspace._on_select_none()
        assert not bubble.has_css_class('miaz-bubble-selected')
    finally:
        workspace._on_select_none()
        view.check_exchanges.set_active(True)
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_a_conversation_is_whole_whatever_the_filters_hide(clean_view, monkeypatch):
    """The filters choose the conversation; what they hide is dimmed."""
    from MiAZ.backend.narrative import Matters
    from MiAZ.backend.models import MiAZItem
    index = clean_view.service('index')
    shown = index.document('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    older = MiAZItem(id='20200101-ES-FIN-BANKX-INV-mortgage_old-JOHNDOE.pdf',
                     date='20200101', sentby_id='BANKX', sentto_id='JOHNDOE',
                     purpose='INV', subtitle='mortgage_old')
    matters = Matters([older, *index.documents()])
    monkeypatch.setattr(index, 'matters', lambda: matters)
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-conversation')
    workspace.show_view('conversation')
    view._rebuild()
    clean_view.pump(0.3)
    try:
        assert [c.key for c in view.get_conversations()] == ['MORTGAGE']
        assert [b.doc_id for b in view._bubbles] == [shown.id, older.id]
        assert [b.has_css_class('miaz-bubble-outside') for b in view._bubbles] == [False, True]
        assert view.outside_box.get_visible()
        assert view._select(older) is False
        assert view._select(shown) is True
    finally:
        monkeypatch.undo()
        view._rebuild()
        workspace._on_select_none()
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_the_chosen_view_comes_back(clean_view):
    """Only a view the user picked is remembered, not one MiAZ moved to."""
    workspace = clean_view.workspace
    config = clean_view.app.get_config('App')
    before = config.get(workspace.VIEW_CONFIG_KEY)
    try:
        workspace._view_buttons['filenames'].emit('clicked')
        assert config.get(workspace.VIEW_CONFIG_KEY) == 'filenames'
        clean_view.service('actions').shortcut_show_view('timeline')
        workspace.show_view('details')
        assert config.get(workspace.VIEW_CONFIG_KEY) == 'timeline'
        workspace._restore_view()
        assert workspace.get_current_view() == 'timeline'
        config.set(workspace.VIEW_CONFIG_KEY, 'a-plugin-turned-off')
        workspace.show_view('details')
        workspace._restore_view()
        assert workspace.get_current_view() == 'details'
    finally:
        config.set(workspace.VIEW_CONFIG_KEY, before or 'details')
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_the_grid_keeps_its_page_size(clean_view):
    from MiAZ.frontend.desktop.widgets.gridview import (
        DEFAULT_SIZE, ICON_SIZES, SIZE_CONFIG_KEY)
    grid = clean_view.widget('workspace-grid')
    config = clean_view.app.get_config('App')
    grid.set_icon_size(DEFAULT_SIZE)
    grid.bigger()
    try:
        assert config.get(SIZE_CONFIG_KEY) == ICON_SIZES[DEFAULT_SIZE + 1]
        assert grid._saved_size() == DEFAULT_SIZE + 1
        config.set(SIZE_CONFIG_KEY, 'nonsense')
        assert grid._saved_size() == DEFAULT_SIZE
    finally:
        grid.smaller()
    assert grid.get_icon_size() == ICON_SIZES[DEFAULT_SIZE]


def test_a_refresh_leaves_the_open_conversation_alone(clean_view, monkeypatch):
    """The list is filled again, and that must not open anything in between."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-conversation')
    workspace.show_view('conversation')
    view.check_exchanges.set_active(False)
    clean_view.pump(0.4)
    try:
        view.list_selection.set_selected(1)
        key = view.get_open().key
        opened = []
        real = view._open_conversation
        monkeypatch.setattr(view, '_open_conversation',
                            lambda c: (opened.append(c and c.key), real(c)))
        view._rebuild()
        assert opened == [key]
        assert view.list_selection.get_selected() == 1
    finally:
        monkeypatch.undo()
        view.check_exchanges.set_active(True)
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_the_keyboard_walks_a_conversation(clean_view, monkeypatch):
    """Arrows select as in a list, and no key acts on another document."""
    from gi.repository import Gdk
    from MiAZ.backend.models import MiAZItem
    from MiAZ.backend.narrative import Matters
    index = clean_view.service('index')
    shown = index.document('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    older = MiAZItem(id='20200101-ES-FIN-BANKX-INV-mortgage_old-JOHNDOE.pdf',
                     date='20200101', sentby_id='BANKX', sentto_id='JOHNDOE',
                     purpose='INV', subtitle='mortgage_old')
    matters = Matters([older, *index.documents()])
    monkeypatch.setattr(index, 'matters', lambda: matters)
    workspace = clean_view.workspace
    opened = []
    monkeypatch.setattr(clean_view.service('actions'), 'document_display', opened.append)
    view = clean_view.widget('workspace-conversation')
    workspace.show_view('conversation')
    view._rebuild()
    clean_view.pump(0.3)
    place = {'at': 0}
    # Focus needs an active window, which a headless run may not have.
    monkeypatch.setattr(view, '_focused',
                        lambda: (place['at'], view._bubbles[place['at']].doc_id))

    def focus(position):
        place['at'] = position
        view._set_tab_stop(position)
    monkeypatch.setattr(view, '_focus', focus)

    def press(keyval, state=0):
        return view._on_thread_key(None, keyval, 0, Gdk.ModifierType(state))

    def selected():
        return [i.id for i in workspace.get_selected_items()]
    try:
        assert [b.get_focusable() for b in view._bubbles] == [True, False], 'one Tab stop'
        assert press(Gdk.KEY_F2) is False, 'left to the workspace key'
        assert selected() == [shown.id], 'selected first'
        assert press(Gdk.KEY_Down) is True
        assert place['at'] == 1
        assert selected() == [], 'outside the filters: nothing stays selected'
        assert press(Gdk.KEY_Delete) is True, 'stopped: it cannot be selected'
        assert selected() == []
        assert press(Gdk.KEY_Return) is True
        assert opened == [older.id]
        press(Gdk.KEY_Down)
        assert place['at'] == 1, 'stays on the last one'
        press(Gdk.KEY_Home)
        assert place['at'] == 0 and selected() == [shown.id]
        workspace._on_select_none()
        assert press(Gdk.KEY_a, Gdk.ModifierType.CONTROL_MASK) is True
        assert selected() == [shown.id], 'this conversation, not every document'
    finally:
        monkeypatch.undo()
        view._rebuild()
        workspace._on_select_none()
        workspace.show_view('details')
        clean_view.pump(0.3)


def test_the_calendar_offers_no_action_on_a_selection(clean_view):
    """Nothing there says which document Move to Trash would take."""
    workspace = clean_view.workspace
    delete = clean_view.widget('headerbar-button-delete')
    _select_document(clean_view, clean_view.displayed()[0])
    assert delete.get_visible()
    workspace.show_view('calendar')
    clean_view.pump(0.3)
    assert not delete.get_visible()
    workspace.show_view('details')
    clean_view.pump(0.3)
    assert delete.get_visible(), 'the selection is kept'
    workspace._on_select_none()


@pytest.mark.parametrize('name', ['details', 'grid', 'timeline', 'conversation',
                                  'filenames', 'calendar'])
def test_every_view_fits_a_phone(clean_view, name):
    clean_view.workspace.show_view(name)
    clean_view.pump(0.4)
    widget = clean_view.workspace.get_view_stack().get_child_by_name(name)
    if name == 'calendar':
        widget.set_mode('year')
        assert widget.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360
        widget.set_mode('month')
    assert widget.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360
    clean_view.workspace.show_view('details')
    clean_view.pump(0.2)


def test_a_view_can_be_added_and_taken_away(clean_view):
    """A plugin gets the same deal the built-in views have: a toggle on the
    toolbar, a page in the stack, and no model while it is not on screen."""
    workspace = clean_view.workspace
    stack = workspace.get_view_stack()
    built_in = workspace.get_views()
    assert 'details' in built_in and 'timeline' in built_in

    class Probe(Gtk.Box):
        def __init__(self):
            super().__init__()
            self.active = None

        def set_active(self, active):
            self.active = active

    probe = Probe()
    workspace.add_view('probe', 'system-users-symbolic', 'Probe', probe)
    assert workspace.get_views()[-1] == 'probe'
    assert stack.get_child_by_name('probe') is probe

    workspace.show_view('probe')
    clean_view.pump(0.3)
    assert stack.get_visible_child_name() == 'probe'
    assert probe.active is True

    workspace.show_view('details')
    clean_view.pump(0.3)
    assert probe.active is False

    workspace.show_view('probe')
    clean_view.pump(0.3)
    workspace.remove_view('probe')
    clean_view.pump(0.3)
    assert 'probe' not in workspace.get_views()
    assert stack.get_child_by_name('probe') is None
    assert stack.get_visible_child_name() == 'details'


def test_the_preview_is_debounced(clean_view):
    """Arrowing down the list must not ask for a render per keystroke.

    The preview used to render on every selection change, and on a remote
    repository each render is a document fetched.
    """
    button = clean_view.widget('headerbar-button-preview')
    button.set_active(True)
    clean_view.pump(0.4)
    workspace = clean_view.workspace
    preview = clean_view.widget('workspace-preview')

    asked = []
    real_set_document = preview.set_document
    preview.set_document = lambda path: (asked.append(path),
                                         real_set_document(path))[1]
    try:
        for _ in range(5):
            workspace._update_preview()
        clean_view.pump(0.1)
        assert asked == [], 'the preview rendered before the burst settled'
        clean_view.pump(0.6)
        assert len(asked) == 1, f'{len(asked)} renders for one settled selection'
    finally:
        preview.set_document = real_set_document
        button.set_active(False)
        clean_view.pump(0.3)


def test_set_query_applies_an_explicit_list(clean_view):
    """set_query used to drop only_ids: it writes the query into the sidebar
    and reads it back, and an explicit list has no sidebar control. A plugin
    asking for three documents got the whole repository, with no error."""
    from MiAZ.backend.query import DocumentQuery
    workspace = clean_view.workspace
    everything = clean_view.displayed()
    assert len(everything) > 1, 'need more than one document to narrow to one'
    wanted = everything[0]
    view_before = workspace.get_current_view()

    unrepresented = workspace.set_query(DocumentQuery(only_ids=frozenset({wanted})))
    clean_view.wait_until(lambda: clean_view.displayed() == [wanted],
                          message='the view narrows to the listed document')
    assert not [u for u in unrepresented if u.startswith('ignore_')], \
        'an explicit list lifts both checks, so neither is reported'
    assert workspace.get_shown_documents() == frozenset({wanted})
    assert workspace.get_query().only_ids == frozenset({wanted})
    assert workspace.get_current_view() == view_before, 'set_query keeps the view'
    assert _tag(clean_view, 'Concept') is not None, 'the list shows as a tag'

    # A query without a list replaces it, like every other field.
    workspace.set_query(DocumentQuery())
    clean_view.wait_until(lambda: workspace.get_shown_documents() is None,
                          message='a query without a list drops it')
    workspace.clear_filters()
    clean_view.pump(0.2)


def test_set_query_reports_lifted_checks_it_cannot_hold(clean_view):
    """ignore_date and ignore_active have no control and nothing on screen
    would show them; outside an explicit list they are reported, not
    silently dropped."""
    from MiAZ.backend.query import DocumentQuery
    workspace = clean_view.workspace
    unrepresented = workspace.set_query(
        DocumentQuery(ignore_date=True, ignore_active=True))
    assert 'ignore_date' in unrepresented
    assert 'ignore_active' in unrepresented
    workspace.clear_filters()
    clean_view.pump(0.2)


def test_toolbar_tooltips_show_their_keys(clean_view):
    """Every button with a key says which, on a second line."""
    srvsct = clean_view.service('shortcuts')
    for key, action in (('headerbar-button-preview', 'preview-toggle'),
                        ('headerbar-button-view', 'document-open'),
                        ('headerbar-button-rename', 'document-rename'),
                        ('headerbar-button-massrename', 'massrename-open'),
                        ('selection-button-copy-names', 'copy-document-names'),
                        ('headerbar-button-delete', 'document-delete'),
                        ('headerbar-button-add', 'import-doc'),
                        ('headerbar-button-sidebar-toggle', 'sidebar-toggle'),
                        ('workspace-button-columns', 'columns-choose')):
        tooltip = clean_view.widget(key).get_tooltip_text()
        assert '\n' in tooltip, key
        assert srvsct.accelerator_label(action) in tooltip.split('\n')[1], key
    details = clean_view.workspace._view_buttons['details'].get_tooltip_text()
    assert srvsct.accelerator_label('view-details') in details


def _force_scheme(driver, scheme):
    from gi.repository import Adw
    Adw.StyleManager.get_default().set_color_scheme(scheme)
    driver.pump(0.4)


def _rgba(label):
    colour = label.get_color()
    return (round(colour.red, 3), round(colour.green, 3), round(colour.blue, 3))


def test_pills_follow_a_theme_switch(clean_view):
    """The pills are styled by one stylesheet with a dark block, so GTK
    restyles them when the scheme changes; nothing has to repaint them."""
    from gi.repository import Adw
    from MiAZ.frontend.desktop.widgets.pills import MiAZFieldPills
    pills = MiAZFieldPills()
    pills.set_fields(['20260612', 'ES', 'FIN', 'BANKX', 'INV', 'mortgage', 'JOHNDOE'])
    window = Gtk.Window()
    window.set_child(pills)
    window.present()
    try:
        _force_scheme(clean_view, Adw.ColorScheme.FORCE_LIGHT)
        light = _rgba(pills.get_first_child())
        _force_scheme(clean_view, Adw.ColorScheme.FORCE_DARK)
        dark = _rgba(pills.get_first_child())
        assert light != dark
        assert sum(dark) > sum(light), 'dark pills carry light text'
    finally:
        _force_scheme(clean_view, Adw.ColorScheme.DEFAULT)
        window.destroy()
        clean_view.pump(0.2)


def test_filename_segments_follow_a_theme_switch(clean_view):
    """The filename row is Pango markup, which no stylesheet reaches: the
    view has to paint it again when the scheme changes."""
    from gi.repository import Adw
    from MiAZ.frontend.desktop.widgets.palette import FIELD_COLOURS
    workspace = clean_view.workspace
    _force_scheme(clean_view, Adw.ColorScheme.FORCE_LIGHT)
    workspace.show_view('filenames')
    clean_view.pump(0.5)
    try:
        view = clean_view.widget('workspace-filenames')
        row = next(r for r in view._rows if r.label.get_text())
        light_hex, dark_hex = FIELD_COLOURS['Date']
        assert light_hex in row.markup
        _force_scheme(clean_view, Adw.ColorScheme.FORCE_DARK)
        assert dark_hex in row.markup
    finally:
        _force_scheme(clean_view, Adw.ColorScheme.DEFAULT)
        workspace.show_view('details')
        clean_view.pump(0.3)


def _evaluate(driver, webview, script):
    result = {}

    def done(view, task):
        try:
            result['value'] = view.evaluate_javascript_finish(task).to_int32()
        except Exception as error:   # noqa: BLE001, reported below
            result['error'] = error
    webview.evaluate_javascript(script, -1, None, None, None, done)
    driver.wait_until(lambda: result, message=f'javascript {script}')
    if 'error' in result:
        raise AssertionError(result['error'])
    return result['value']


def test_insights_renders_in_dark(clean_view):
    """A dark tour once caught the Insights page with its header and nothing
    under it. The page builds in dark: #view has its content. What the tour
    caught was #view's 220 ms fade-in held at opacity 0, which WebKit does
    while the page is not visible (document.visibilityState 'hidden'), in
    either theme."""
    from gi.repository import Adw
    system = clean_view.service('plugin-system')
    info = next((i for i in system.plugins if i.get_name() == 'MiAZInsights'), None)
    assert info is not None
    was_loaded = system.is_plugin_loaded(info)
    _force_scheme(clean_view, Adw.ColorScheme.FORCE_DARK)
    try:
        if not was_loaded and not system.load_plugin(info):
            pytest.skip('MiAZInsights cannot load here')
        clean_view.pump(0.5)
        clean_view.app.activate_action('plugin-menuitem-MiAZInsights-open', None)
        browser = clean_view.widget('workspace-browser')
        clean_view.wait_until(lambda: browser._loaded_key == 'MiAZInsights',
                              timeout=30, message='the Insights page is chosen')
        webview = browser._webview
        clean_view.wait_until(lambda: not webview.is_loading(), timeout=30,
                              message='the Insights page to load')
        assert _evaluate(clean_view, webview,
                         "window.matchMedia('(prefers-color-scheme: dark)').matches ? 1 : 0") == 1
        clean_view.wait_until(
            lambda: _evaluate(clean_view, webview,
                              "document.querySelector('#view').children.length") > 0,
            timeout=15, message='the Insights view to be built')
    finally:
        if not was_loaded:
            system.unload_plugin(info)
        _force_scheme(clean_view, Adw.ColorScheme.DEFAULT)
        clean_view.workspace.show_stack_page('workspace-default')
        clean_view.pump(0.3)


def _labels(widget):
    """Every Gtk.Label text under a widget, depth first."""
    found = []
    if isinstance(widget, Gtk.Label):
        found.append(widget.get_text())
    child = widget.get_first_child()
    while child is not None:
        found.extend(_labels(child))
        child = child.get_next_sibling()
    return found


def test_every_view_says_unknown_date(clean_view):
    """Grid, timeline and conversations read the unknown date like the index."""
    from MiAZ.backend.models import MiAZItem
    from MiAZ.frontend.desktop.widgets.conversationview import Bubble
    from MiAZ.frontend.desktop.widgets.gridview import GridCell

    name = '99991231-ES-FIN-BANKX-INV-undated-JOHNDOE.pdf'
    item = MiAZItem(id=name, date='99991231', date_dsc='Unknown date',
                    sentby_id='BANKX', sentby_dsc='Bank X', sentto_id='JOHNDOE',
                    purpose='INV', subtitle='undated')
    app = clean_view.app

    cell = GridCell()
    class View:
        def get_icon_size(self):
            return 3

    cell.update(item, View(), app)
    assert cell.label_date.get_text() == 'Unknown date'

    assert 'Unknown date' in _labels(TimelineCard()._year_separator('9999'))

    bubble = Bubble()
    bubble.update(item, False, app)
    assert bubble.label_date.get_text() == 'Unknown date'


def test_the_empty_page_counts_review_like_the_toolbar(clean_view):
    """The empty page uses the toolbar's wording, not its own."""
    from gettext import ngettext
    empty = clean_view.widget('workspace-empty')
    for count in (1, 3):
        empty.set_review_count(count)
        expected = ngettext('{review} to review', '{review} to review',
                            count).format(review=count)
        assert empty.button_review.get_label() == expected


def test_bar_styles_follow_the_setting(clean_view):
    """Each bar shows icons and text, icons only or text only, as configured."""
    from gi.repository import Adw
    from MiAZ.frontend.desktop.widgets import barstyle

    app = clean_view.app
    mainwindow = clean_view.widget('mainwindow')
    workspace = clean_view.workspace
    appconf = app.get_config('App')
    saved = {bar: appconf.get(barstyle.config_key(bar))
             for bar in (barstyle.SHOW, barstyle.ACTIONS)}
    view = workspace._view_buttons['details']
    add = clean_view.widget('headerbar-button-add')
    trash = clean_view.widget('headerbar-button-delete')
    try:
        mainwindow.set_property('narrow', False)
        clean_view.pump(0.3)

        barstyle.set_bar_style(app, barstyle.SHOW, barstyle.TEXT)
        barstyle.set_bar_style(app, barstyle.ACTIONS, barstyle.ICONS)
        mainwindow.apply_bar_styles()
        assert view.get_label() == view.miaz_label
        assert add.get_label() is None and add.get_icon_name() == 'list-add-symbolic'
        assert trash.get_icon_name() == 'user-trash-symbolic'

        barstyle.set_bar_style(app, barstyle.SHOW, barstyle.ICONS)
        barstyle.set_bar_style(app, barstyle.ACTIONS, barstyle.BOTH)
        mainwindow.apply_bar_styles()
        assert view.get_icon_name() == view.miaz_icon
        assert isinstance(add.get_child(), Adw.ButtonContent)
        assert add.get_child().get_label() == 'Add'

        barstyle.set_bar_style(app, barstyle.ACTIONS, barstyle.TEXT)
        mainwindow.apply_bar_styles()
        assert trash.get_label() == 'Move to Trash'

        # Narrow, Add is an icon whatever the setting.
        mainwindow.set_property('narrow', True)
        clean_view.pump(0.3)
        assert add.get_icon_name() == 'list-add-symbolic'
    finally:
        for bar, value in saved.items():
            appconf.set(barstyle.config_key(bar), value)
        mainwindow.set_property('narrow', False)
        mainwindow.apply_bar_styles()
        clean_view.pump(0.3)


def test_settings_offer_a_style_per_bar(clean_view):
    from MiAZ.frontend.desktop.widgets import barstyle
    from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings

    app = clean_view.app
    appconf = app.get_config('App')
    key = barstyle.config_key(barstyle.ACTIONS)
    saved = appconf.get(key)
    try:
        MiAZAppSettings(app)
        row = clean_view.widget(f'window-settings-row-toolbar-style-{barstyle.ACTIONS}')
        assert row is not None
        row.set_selected(barstyle.STYLES.index(barstyle.ICONS))
        assert barstyle.get_bar_style(app, barstyle.ACTIONS) == barstyle.ICONS
        assert clean_view.widget('headerbar-button-add').get_icon_name() == 'list-add-symbolic'
    finally:
        appconf.set(key, saved)
        clean_view.widget('mainwindow').apply_bar_styles()


# Spec 001: symbolic icons, their sizes and the optional file type colours.
#
# Sizes come from CSS (-gtk-icon-size), so what is checked is the size an image
# is drawn at, not get_pixel_size(), which stays unset. Colours are checked as
# the computed colour: with no colour of its own an icon has its parent's.

PREFIX = 'io.github.t00m.MiAZ-'


def _walk_all(widget):
    child = widget.get_first_child()
    while child is not None:
        yield child
        yield from _walk_all(child)
        child = child.get_next_sibling()


def _type_images(driver):
    return [w for w in _walk_all(driver.workspace.view.cv)
            if w.has_css_class('miaz-icon-list') and w.get_mapped()]


def _drawn_width(widget):
    return widget.measure(Gtk.Orientation.HORIZONTAL, -1)[1]


def _icon_of(image):
    name = image.get_icon_name()
    if name:
        return name
    gicon = image.get_gicon()
    names = list(gicon.get_names()) if gicon is not None else []
    return names[0] if names else None


def _button_icon(button):
    """The icon a button shows, whether set on it or on an image inside it."""
    if isinstance(button, (Gtk.Button, Gtk.MenuButton)) and button.get_icon_name():
        return button.get_icon_name()
    for widget in _walk_all(button):
        if isinstance(widget, Gtk.Image):
            return _icon_of(widget)
    return None


def _hex_as_rgba_string(hex_colour):
    from gi.repository import Gdk
    colour = Gdk.RGBA()
    colour.parse(hex_colour)
    return colour.to_string()


class _IconSettings:
    """Save the three App configuration keys and put them back afterwards."""
    KEYS = ('icon-size-list', 'icon-size-card', 'filetype-icon-colour')

    def __init__(self, driver):
        self.driver = driver
        self.appconf = driver.app.get_config('App')
        self.saved = {key: self.appconf.get(key) for key in self.KEYS}

    def restore(self):
        from MiAZ.frontend.desktop.widgets import iconstyle
        for key, value in self.saved.items():
            self.appconf.set(key, value)
        iconstyle.apply(self.driver.app)
        self.driver.pump(0.3)


def _show_type_column(driver):
    column = driver.workspace.view.column_icon_type
    visible = column.get_visible()
    column.set_visible(True)
    driver.pump(0.4)
    return column, visible


def _badge_in_main_window(driver, filepath):
    """A badge inside the main window, where the window's classes reach it."""
    from MiAZ.frontend.desktop.widgets.filetypebadge import MiAZFileTypeBadge
    badge = MiAZFileTypeBadge()
    badge.set_filepath(filepath)
    driver.workspace.append(badge)
    driver.pump(0.3)
    return badge


# AC-4.1

def test_filetype_badge_uses_symbolic_icon(clean_view):
    badge = _badge_in_main_window(clean_view, '/x/report.docx')
    try:
        assert _icon_of(badge.icon) == f'{PREFIX}filetype-document-symbolic'
        assert badge.label.get_text() == 'DOCX'
    finally:
        clean_view.workspace.remove(badge)


# AC-6.1

def test_window_icons_are_symbolic_and_installed(clean_view):
    review = clean_view.widget('workspace-togglebutton-pending-docs')
    stack = clean_view.widget('stack')
    page = stack.get_page(clean_view.workspace)
    inner = clean_view.workspace.get_stack()
    names = {'review': _button_icon(review), 'documents page': page.get_icon_name(),
             'documents tab': inner.get_page(
                 inner.get_child_by_name('workspace-default')).get_icon_name()}

    actions = clean_view.service('actions')
    actions._document_rename_single('20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf')
    clean_view.wait_until(lambda: clean_view.widget('dialog-rename') is not None,
                          message='the rename dialog')
    dialog = clean_view.widget('dialog-rename')
    try:
        clean_view.pump(0.3)
        rename = clean_view.widget('rename-widget')
        names['fields tab'] = rename.stack.get_page(
            rename.stack.get_child_by_name('fields')).get_icon_name()
        preview = clean_view.widget('rename-button-preview')
        names['preview'] = _button_icon(preview)
    finally:
        dialog.emit('response', 'cancel')
        clean_view.pump(0.3)

    theme = Gtk.IconTheme.get_for_display(review.get_display())
    wrong = {where: name for where, name in names.items()
             if not (name and name.startswith(PREFIX) and name.endswith('-symbolic')
                     and theme.has_icon(name))}
    assert wrong == {}


# AC-14.1

def test_icon_size_defaults(clean_view):
    from MiAZ.frontend.desktop.widgets import iconstyle
    settings = _IconSettings(clean_view)
    column, visible = _show_type_column(clean_view)
    badge = None
    try:
        for key in settings.KEYS:
            settings.appconf.set(key, None)
        iconstyle.apply(clean_view.app)
        clean_view.pump(0.3)
        images = _type_images(clean_view)
        assert images, 'no Type cell found'
        assert {_drawn_width(i) for i in images} == {16}
        badge = _badge_in_main_window(clean_view, '/x/report.pdf')
        assert _drawn_width(badge.icon) == 48
    finally:
        if badge is not None:
            clean_view.workspace.remove(badge)
        column.set_visible(visible)
        settings.restore()


# AC-15.1

def test_card_icon_size_row(clean_view):
    from MiAZ.frontend.desktop.widgets import iconstyle
    from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings
    settings = _IconSettings(clean_view)
    try:
        MiAZAppSettings(clean_view.app)
        row = clean_view.widget('window-settings-row-icon-size-card')
        assert row is not None
        row.set_selected(iconstyle.CARD_SIZES.index(64))
        assert iconstyle.get_card_size(clean_view.app) == 64
    finally:
        settings.restore()


# AC-16.1

def test_icon_size_settings_apply_live(clean_view):
    from MiAZ.frontend.desktop.widgets import iconstyle
    from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings
    settings = _IconSettings(clean_view)
    column, visible = _show_type_column(clean_view)
    try:
        MiAZAppSettings(clean_view.app)
        row = clean_view.widget('window-settings-row-icon-size-list')
        assert row is not None
        row.set_selected(iconstyle.LIST_SIZES.index(24))
        clean_view.pump(0.3)
        assert iconstyle.get_list_size(clean_view.app) == 24
        images = _type_images(clean_view)
        assert images, 'no Type cell found'
        assert {_drawn_width(i) for i in images} == {24}
    finally:
        column.set_visible(visible)
        settings.restore()


# AC-18.1

def test_filetype_colour_default_off(clean_view):
    from MiAZ.frontend.desktop.widgets import iconstyle
    from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings
    settings = _IconSettings(clean_view)
    try:
        settings.appconf.set('filetype-icon-colour', None)
        MiAZAppSettings(clean_view.app)
        row = clean_view.widget('window-settings-row-filetype-icon-colour')
        assert row is not None
        assert row.get_active() is False
        assert iconstyle.get_filetype_colour(clean_view.app) is False
    finally:
        settings.restore()


def _with_scheme(driver, dark):
    from gi.repository import Adw
    manager = Adw.StyleManager.get_default()
    manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK if dark
                             else Adw.ColorScheme.FORCE_LIGHT)
    driver.pump(0.3)


# AC-19.1

def test_symbolic_icons_follow_theme(clean_view):
    from gi.repository import Adw
    from MiAZ.frontend.desktop.widgets import iconstyle
    settings = _IconSettings(clean_view)
    column, visible = _show_type_column(clean_view)
    window = clean_view.widget('window')
    scheme = Adw.StyleManager.get_default().get_color_scheme()
    try:
        iconstyle.set_filetype_colour(clean_view.app, False)
        iconstyle.apply(clean_view.app)
        for dark in (False, True):
            _with_scheme(clean_view, dark)
            assert not window.has_css_class('miaz-filetype-colour')
            images = _type_images(clean_view)
            assert images, 'no Type cell found'
            for image in images:
                assert (image.get_color().to_string()
                        == image.get_parent().get_color().to_string())
    finally:
        Adw.StyleManager.get_default().set_color_scheme(scheme)
        column.set_visible(visible)
        settings.restore()


# AC-20.1

def test_filetype_icons_take_family_colour(clean_view):
    from gi.repository import Adw
    from MiAZ.frontend.desktop.widgets import iconstyle
    from MiAZ.frontend.desktop.widgets.palette import FILETYPE_COLOURS
    settings = _IconSettings(clean_view)
    column, visible = _show_type_column(clean_view)
    window = clean_view.widget('window')
    scheme = Adw.StyleManager.get_default().get_color_scheme()
    badge = None
    try:
        iconstyle.set_filetype_colour(clean_view.app, True)
        iconstyle.apply(clean_view.app)
        badge = _badge_in_main_window(clean_view, '/x/budget.xlsx')
        for theme, dark in enumerate((False, True)):
            _with_scheme(clean_view, dark)
            assert window.has_css_class('miaz-filetype-colour')
            images = _type_images(clean_view)
            assert images, 'no Type cell found'
            for image in images:
                assert image.has_css_class('miaz-filetype-pdf')
                assert image.get_color().to_string() == _hex_as_rgba_string(FILETYPE_COLOURS['pdf'][theme])
            assert badge.icon.has_css_class('miaz-filetype-spreadsheet')
            assert (badge.icon.get_color().to_string()
                    == _hex_as_rgba_string(FILETYPE_COLOURS['spreadsheet'][theme]))
    finally:
        if badge is not None:
            clean_view.workspace.remove(badge)
        Adw.StyleManager.get_default().set_color_scheme(scheme)
        column.set_visible(visible)
        settings.restore()


# AC-21.1

def test_filetype_colour_switch_applies_live(clean_view):
    from MiAZ.frontend.desktop.widgets import iconstyle
    from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings
    settings = _IconSettings(clean_view)
    column, visible = _show_type_column(clean_view)
    window = clean_view.widget('window')
    try:
        iconstyle.set_filetype_colour(clean_view.app, True)
        iconstyle.apply(clean_view.app)
        MiAZAppSettings(clean_view.app)
        row = clean_view.widget('window-settings-row-filetype-icon-colour')
        assert row is not None and row.get_active() is True
        row.set_active(False)
        clean_view.pump(0.3)
        assert not window.has_css_class('miaz-filetype-colour')
        images = _type_images(clean_view)
        assert images, 'no Type cell found'
        for image in images:
            assert (image.get_color().to_string()
                    == image.get_parent().get_color().to_string())
    finally:
        column.set_visible(visible)
        settings.restore()


def test_an_active_filter_wears_its_field_colour_in_the_sidebar(clean_view):
    dropdown = clean_view.dropdown('Group')
    assert not dropdown.has_css_class('miaz-filter-Group')
    clean_view.select_dropdown_value('Group', 'FIN')
    clean_view.wait_until(lambda: dropdown.has_css_class('miaz-filter-Group'),
                          message='the Group dropdown is highlighted')
    dropdown.set_selected(0)
    clean_view.wait_until(lambda: not dropdown.has_css_class('miaz-filter-Group'),
                          message='the highlight goes with the filter')


def test_a_search_is_highlighted_while_it_holds_text(clean_view):
    entry = clean_view.widget('searchentry-concept')
    entry.set_text('invoice')
    clean_view.wait_until(lambda: entry.has_css_class('miaz-filter-Other'),
                          message='the concept search is highlighted')
    entry.set_text('')
    clean_view.wait_until(lambda: not entry.has_css_class('miaz-filter-Other'),
                          message='an empty search is not a filter')


def test_the_banner_shows_only_while_the_sidebar_is_hidden(clean_view):
    split_view = clean_view.widget('main-split-view')
    revealer = clean_view.widget('workspace-filter-tags-revealer')
    was_shown = split_view.get_show_sidebar()
    clean_view.select_dropdown_value('Group', 'FIN')
    try:
        split_view.set_show_sidebar(True)
        clean_view.wait_until(lambda: not revealer.get_reveal_child(),
                              message='the sidebar says it, the banner steps aside')
        split_view.set_show_sidebar(False)
        clean_view.wait_until(lambda: revealer.get_reveal_child(),
                              message='with the sidebar hidden the banner says it')
        assert _tag(clean_view, 'Group') is not None
    finally:
        split_view.set_show_sidebar(was_shown)
        clean_view.dropdown('Group').set_selected(0)


def test_a_list_of_documents_is_tagged_in_the_show_bar(clean_view):
    """A list has no sidebar control, so its tag stays on screen even with
    the sidebar open."""
    split_view = clean_view.widget('main-split-view')
    was_shown = split_view.get_show_sidebar()
    workspace = clean_view.workspace
    box = clean_view.widget('workspace-shown-list')
    try:
        split_view.set_show_sidebar(True)
        workspace.show_documents([clean_view.displayed()[0]], label='A list')
        clean_view.wait_until(lambda: box.get_visible() and box.get_first_child(),
                              message='the list tag appears in the Show bar')
        box.get_first_child().emit('clicked')
        clean_view.wait_until(lambda: not box.get_visible(),
                              message='removing the tag drops the list')
        assert workspace.get_shown_documents() is None
    finally:
        workspace.clear_documents()
        split_view.set_show_sidebar(was_shown)


def test_a_search_gets_a_tag_that_empties_it(clean_view):
    entry = clean_view.widget('searchentry-concept')
    entry.set_text('invoice')
    try:
        clean_view.wait_until(lambda: _tag(clean_view, 'Concept') is not None,
                              message='the concept search gets a tag')
        _tag(clean_view, 'Concept').emit('clicked')
        clean_view.wait_until(lambda: entry.get_text() == '',
                              message='removing the tag empties the search')
    finally:
        entry.set_text('')
