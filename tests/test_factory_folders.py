"""The file choosers open somewhere even without XDG user folders."""

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import GLib  # noqa: E402

from MiAZ.frontend.desktop.services import factory  # noqa: E402


def test_default_folder_uses_the_xdg_folder(monkeypatch):
    monkeypatch.setattr(GLib, 'get_user_special_dir', lambda kind: '/x/Documents')
    assert factory.default_folder() == '/x/Documents'


def test_default_folder_falls_back_to_home(monkeypatch):
    """A fresh HOME or a minimal install has no Documents folder; GLib says
    None, and Add used to crash on Gio.File.new_for_path(None)."""
    monkeypatch.setattr(GLib, 'get_user_special_dir', lambda kind: None)
    monkeypatch.setattr(GLib, 'get_home_dir', lambda: '/home/someone')
    assert factory.default_folder() == '/home/someone'
    assert factory.default_folder(GLib.UserDirectory.DIRECTORY_DOWNLOAD) == '/home/someone'
