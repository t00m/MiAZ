#!/usr/bin/python3

"""The main window has to fit a laptop screen, whatever plugins add to the bars."""

import pytest
from gi.repository import Adw, Gtk

# The width of a common small laptop screen.
LAPTOP = 1366


@pytest.fixture
def every_view(clean_view):
    """The plugins that add a view or a button, loaded, with the sidebar open."""
    system = clean_view.service('plugin-system')
    infos = [system.get_plugin_info(name) for name in ('contactbook', 'miazoikos', 'sendmail')]
    for info in infos:
        assert info is not None and system.load_plugin(info)
    views = clean_view.workspace.get_views
    clean_view.wait_until(lambda: {'contacts', 'oikos'} <= set(views()),
                          message='the plugin views')
    split_view = clean_view.widget('main-split-view')
    sidebar = split_view.get_show_sidebar()
    split_view.set_show_sidebar(True)
    clean_view.pump(0.5)
    yield clean_view
    split_view.set_show_sidebar(sidebar)
    clean_view.workspace.show_view('details')
    for info in infos:
        system.unload_plugin(info)
    clean_view.pump(0.3)


def _minimum(driver):
    return driver.widget('mainwindow').measure(Gtk.Orientation.HORIZONTAL, -1).minimum


@pytest.mark.parametrize('selected', [1, 2])
def test_the_window_fits_a_laptop_in_every_view(every_view, selected):
    too_wide = {}
    for name in every_view.workspace.get_views():
        every_view.workspace.show_view(name)
        every_view.select_documents(*every_view.displayed()[:selected])
        every_view.pump(0.3)
        if _minimum(every_view) > LAPTOP:
            too_wide[name] = _minimum(every_view)
    assert not too_wide


def test_the_view_buttons_drop_their_text_only_when_it_does_not_fit(every_view):
    workspace = every_view.workspace
    fit = every_view.widget('workspace-toolbar-fit')
    bar = every_view.widget('workspace-toolbar')
    button = workspace._view_buttons['details']
    # A minimum width on the content is what makes the window wider here:
    # without a window manager it does not follow set_default_size.
    content = every_view.widget('mainwindow')
    every_view.widget('main-split-view').set_show_sidebar(False)

    def labelled():
        return isinstance(button.get_child(), Adw.ButtonContent)

    try:
        content.set_size_request(2300, -1)
        every_view.wait_until(labelled, timeout=5, message='labels in a wide window')
        needed = bar.measure(Gtk.Orientation.HORIZONTAL, -1).minimum
        assert needed <= fit.get_width()

        content.set_size_request(-1, -1)
        every_view.wait_until(lambda: not labelled(), timeout=5,
                              message='icons in a tighter window')
        assert fit.get_width() < needed
        assert bar.measure(Gtk.Orientation.HORIZONTAL, -1).minimum <= fit.get_width()
        # Hover and the screen reader still name the view.
        assert button.get_icon_name() == button.miaz_icon
        assert button.miaz_label in button.get_tooltip_text()

        content.set_size_request(2300, -1)
        every_view.wait_until(labelled, timeout=5, message='the labels to come back')
    finally:
        content.set_size_request(-1, -1)
        every_view.pump(0.3)


def test_the_actions_keep_a_name_when_their_text_does_not_fit(every_view):
    every_view.select_documents(*every_view.displayed()[:1])
    fit = every_view.widget('workspace-selection-bar-fit')
    open_, trash = (every_view.widget(key) for key in
                    ('headerbar-button-view', 'headerbar-button-delete'))
    content = every_view.widget('mainwindow')
    try:
        content.set_size_request(2300, -1)
        every_view.wait_until(lambda: open_.get_label() == 'Open', timeout=5,
                              message='text in a wide window')
        content.set_size_request(-1, -1)
        every_view.wait_until(lambda: fit.compact, timeout=5, message='a tight bar')
        assert open_.get_icon_name() == 'document-open-symbolic'
        assert open_.get_tooltip_text()
        # The one action that must never be a guess.
        assert trash.get_label() == 'Move to Trash'
    finally:
        content.set_size_request(-1, -1)
        every_view.pump(0.3)
