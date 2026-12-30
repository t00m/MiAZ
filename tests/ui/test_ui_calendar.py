"""UI: the Calendar view counts the shown documents per day."""

from MiAZ.frontend.desktop.widgets.calendarview import MODE_MONTH, MODE_YEAR


def _cells(widget):
    """Every day button below widget, by its YYYYMMDD."""
    found = {}
    stack = [widget]
    while stack:
        node = stack.pop()
        key = getattr(node, 'miaz_day', None)
        if key is not None:
            found[key] = node
        child = node.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    return found


def _open(driver, mode=MODE_MONTH):
    workspace = driver.workspace
    workspace.show_view('calendar')
    driver.pump(0.4)
    view = driver.widget('workspace-calendar')
    view.set_mode(mode)
    driver.pump(0.2)
    return view


def test_the_calendar_is_a_view_with_a_button(clean_view):
    workspace = clean_view.workspace
    assert 'calendar' in workspace.get_views()
    assert 'calendar' in workspace._view_buttons
    view = _open(clean_view)
    assert workspace._view_stack.get_visible_child_name() == 'calendar'
    assert view.get_mode() == MODE_MONTH


def test_month_mode_badges_the_days_with_documents(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    cells = _cells(view.body)
    assert len(cells) == 31
    busy = cells['20260505']
    assert busy.miaz_badge.get_visible() is True
    assert busy.miaz_badge.get_text() == '1'
    assert cells['20260506'].miaz_badge.get_visible() is False
    assert '2026' in view.title.get_text()


def test_year_mode_shows_every_day_of_the_year(clean_view):
    view = _open(clean_view, MODE_YEAR)
    view.set_period(2026)
    clean_view.pump(0.3)
    cells = _cells(view.body)
    assert len(cells) == 365
    assert cells['20260612'].miaz_badge.get_text() == '1'
    assert cells['20260505'].miaz_badge.get_visible() is True
    view.set_mode(MODE_MONTH)


def test_stepping_moves_a_month_or_a_year(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 1)
    view.step(-1)
    assert view.get_period() == (2025, 12)
    view.set_mode(MODE_YEAR)
    view.step(1)
    assert view.get_period()[0] == 2026
    view.set_mode(MODE_MONTH)


def test_the_counts_follow_the_filters(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    assert _cells(view.body)['20260505'].miaz_badge.get_visible() is True
    clean_view.select_dropdown_value('Group', 'FIN')
    clean_view.pump(0.6)
    assert _cells(view.body)['20260505'].miaz_badge.get_visible() is False
    assert view.get_day_documents('20260505') == []
    assert len(view.get_day_documents('20260612')) == 1


def test_clicking_a_day_shows_its_documents_in_details(clean_view):
    workspace = clean_view.workspace
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    try:
        _cells(view.body)['20260505'].emit('clicked')
        clean_view.pump(0.6)
        assert workspace._view_stack.get_visible_child_name() == 'details'
        assert workspace.get_shown_documents() == frozenset(
            {'20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf'})
        assert clean_view.displayed() == [
            '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf']
    finally:
        workspace.clear_documents()
        clean_view.pump(0.4)


def test_a_month_title_in_year_mode_opens_that_month(clean_view):
    view = _open(clean_view, MODE_YEAR)
    view.set_period(2026)
    clean_view.pump(0.2)
    stack = [view.body]
    title = None
    while stack and title is None:
        node = stack.pop()
        if getattr(node, 'miaz_month', None) == 6:
            title = node
        child = node.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    title.emit('clicked')
    clean_view.pump(0.2)
    assert view.get_mode() == MODE_MONTH
    assert view.get_period() == (2026, 6)


def test_the_sidebar_date_range_does_not_apply(clean_view):
    """The calendar picks its own period; a sidebar range would only blank
    out the months the user moves to."""
    view = _open(clean_view)
    clean_view.select_dropdown_value('Date', 'year:2024')
    clean_view.pump(0.6)
    assert '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf' not in clean_view.displayed()
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    assert _cells(view.body)['20260505'].miaz_badge.get_text() == '1'
    assert len(view.get_day_documents('20240101')) == 1


def test_a_hidden_calendar_catches_up_when_shown(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.workspace.show_view('details')
    clean_view.pump(0.3)
    clean_view.select_dropdown_value('Group', 'FIN')
    clean_view.pump(0.6)
    view = _open(clean_view)
    assert _cells(view.body)['20260505'].miaz_badge.get_visible() is False


def test_the_day_list_does_not_empty_the_calendar(clean_view):
    """A day click lists that day in Details; back in the calendar, the
    other days keep their documents."""
    workspace = clean_view.workspace
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    try:
        _cells(view.body)['20260505'].emit('clicked')
        clean_view.pump(0.6)
        assert workspace.get_shown_documents() is not None
        view = _open(clean_view)
        view.set_period(2026, 6)
        clean_view.pump(0.3)
        assert _cells(view.body)['20260612'].miaz_badge.get_text() == '1'
        assert len(view.get_day_documents('20240101')) == 1
    finally:
        workspace.clear_documents()
        clean_view.pump(0.4)


def test_a_list_from_elsewhere_still_applies(clean_view):
    """Repository health's Show is the point of that list: kept."""
    workspace = clean_view.workspace
    try:
        workspace.show_documents(
            ['20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf'], label='test')
        clean_view.pump(0.6)
        view = _open(clean_view)
        view.set_period(2026, 6)
        clean_view.pump(0.3)
        assert _cells(view.body)['20260612'].miaz_badge.get_visible() is False
        assert len(view.get_day_documents('20260505')) == 1
    finally:
        workspace.clear_documents()
        clean_view.pump(0.4)


def test_the_count_shows_the_month_in_details(clean_view):
    workspace = clean_view.workspace
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    assert view._show_content.get_label() == '1 document'
    try:
        view.button_show.emit('clicked')
        clean_view.pump(0.6)
        assert workspace._view_stack.get_visible_child_name() == 'details'
        assert workspace.get_shown_documents() == frozenset(
            {'20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf'})
        # Back in the calendar, its own list does not empty the other months.
        view = _open(clean_view)
        view.set_period(2026, 6)
        clean_view.pump(0.3)
        assert _cells(view.body)['20260612'].miaz_badge.get_text() == '1'
    finally:
        workspace.clear_documents()
        clean_view.pump(0.4)


def test_the_count_shows_the_year_in_details(clean_view):
    workspace = clean_view.workspace
    view = _open(clean_view, MODE_YEAR)
    view.set_period(2026)
    clean_view.pump(0.2)
    try:
        view.button_show.emit('clicked')
        clean_view.pump(0.6)
        assert workspace.get_shown_documents() == frozenset({
            '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf',
            '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf'})
    finally:
        workspace.clear_documents()
        clean_view.pump(0.4)
        _open(clean_view).set_mode(MODE_MONTH)


def test_an_empty_period_cannot_be_shown(clean_view):
    view = _open(clean_view)
    view.set_period(2025, 2)
    clean_view.pump(0.2)
    assert view.button_show.get_sensitive() is False


def test_the_calendar_says_that_the_date_filter_does_not_apply(clean_view):
    view = _open(clean_view)
    assert not view.date_label.get_visible(), 'All documents is no filter'
    clean_view.select_dropdown_value('Date', 'this-month')
    clean_view.pump(0.4)
    assert view.date_label.get_visible()
    clean_view.select_dropdown_value('Date', 'all-documents')
    clean_view.pump(0.4)
    assert not view.date_label.get_visible()


def _texts(widget, css):
    found, stack = [], [widget]
    while stack:
        node = stack.pop()
        if node.has_css_class(css):
            found.append(node.get_text())
        child = node.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    return found


def test_the_weekdays_are_written_once(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 5)
    clean_view.pump(0.2)
    assert len(_texts(view.body, 'miaz-calendar-weekday')) == 7


def test_a_day_names_its_first_concepts_when_there_is_room(clean_view):
    view = _open(clean_view)
    view.set_period(2026, 5)
    view.set_compact(False)
    clean_view.pump(0.2)
    try:
        cell = _cells(view.body)['20260505']
        assert _texts(cell, 'miaz-calendar-concept') == ['electricity']
        assert 'electricity' in cell.get_tooltip_text()
        view.set_compact(True)
        cell = _cells(view.body)['20260505']
        assert _texts(cell, 'miaz-calendar-concept') == []
        assert 'electricity' in cell.get_tooltip_text()
    finally:
        view.set_compact(clean_view.widget('mainwindow').get_property('narrow'))
