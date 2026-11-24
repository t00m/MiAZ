"""Dialogs open over the window the user is working in, never behind it.

MiAZ has several top-level windows (Repository settings, rename, Repository
health, the notes list). A dialog presented over the main window while one of
those is in front opened behind it, out of sight. app.get_dialog_parent()
decides where a dialog goes, and the dialog service uses it.
"""

import pytest

from gi.repository import Adw, Gtk


@pytest.fixture
def other_window(miaz):
    """A second top-level window, in front of the main one."""
    window = Adw.Window(application=miaz.app)
    window.set_transient_for(miaz.widget('window'))
    button = Gtk.Button(label='inside')
    window.set_content(button)
    window.present()
    miaz.pump(0.3)
    yield window, button
    window.destroy()
    miaz.pump(0.2)


def test_a_widget_puts_the_dialog_in_its_own_window(miaz, other_window):
    window, button = other_window
    assert miaz.app.get_dialog_parent(button) is window


def test_a_hidden_window_is_never_chosen(miaz, other_window):
    window, button = other_window
    window.set_visible(False)
    miaz.pump(0.2)
    assert miaz.app.get_dialog_parent(button) is not window
    assert miaz.app.get_dialog_parent() is not window


def test_without_a_widget_the_main_window_is_the_last_resort(miaz):
    assert miaz.app.get_dialog_parent() is not None


def test_an_error_opens_over_the_window_in_front(miaz, other_window):
    """show_error with no parent used to go to the main window, behind."""
    window, _button = other_window
    if not window.is_active():
        pytest.skip('the window manager did not activate the window '
                    '(Xvfb without a window manager)')
    dialogs = miaz.service('dialogs')
    dialog = dialogs.show_error(title='Something failed', body='body')
    miaz.pump(0.2)
    try:
        assert dialog.get_root() is window
    finally:
        dialog.force_close()
        miaz.pump(0.1)


def test_an_error_given_a_widget_opens_in_that_widget_window(miaz, other_window):
    window, button = other_window
    dialogs = miaz.service('dialogs')
    dialog = dialogs.show_error(title='Something failed', body='body',
                                parent=button)
    miaz.pump(0.2)
    try:
        assert dialog.get_root() is window
    finally:
        dialog.force_close()
        miaz.pump(0.1)
