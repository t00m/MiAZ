#!/usr/bin/python3

"""The folder a file chooser opens in: the last one chosen, else Downloads."""

import gi
gi.require_version('Gtk', '4.0')
from gi.repository import Gio, GLib  # noqa: E402

from MiAZ.frontend.desktop.services import factory as factory_module  # noqa: E402
from MiAZ.frontend.desktop.services.factory import (  # noqa: E402
    LAST_DIRECTORY_KEY, MiAZFactory, chosen_directory, default_directory)


class FakeConfig:
    def __init__(self):
        self.values = {}
        self.writes = 0

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value):
        self.writes += 1
        self.values[key] = value
        return True


class FakeApp:
    def __init__(self):
        self.config = FakeConfig()

    def get_config(self, name):
        return self.config if name == 'App' else None

    def get_service(self, name):
        return None


def make_factory():
    app = FakeApp()
    return MiAZFactory(app), app.config


def test_chosen_directory_keeps_a_folder_and_takes_the_folder_of_a_file(tmp_path):
    document = tmp_path / 'a.pdf'
    document.write_text('x')
    assert chosen_directory(str(tmp_path)) == str(tmp_path)
    assert chosen_directory(str(document)) == str(tmp_path)
    assert chosen_directory('') == ''


def test_default_directory_is_downloads(monkeypatch, tmp_path):
    downloads = tmp_path / 'Downloads'
    downloads.mkdir()
    monkeypatch.setattr(factory_module.GLib, 'get_user_special_dir',
                        lambda which: str(downloads))
    assert default_directory() == str(downloads)


def test_default_directory_falls_back_to_home_without_downloads(monkeypatch):
    monkeypatch.setattr(factory_module.GLib, 'get_user_special_dir', lambda which: None)
    assert default_directory() == GLib.get_home_dir()


def test_last_directory_is_the_one_remembered(tmp_path):
    factory, config = make_factory()
    document = tmp_path / 'export.csv'
    document.write_text('x')
    factory.remember_directory(Gio.File.new_for_path(str(document)))
    assert config.values[LAST_DIRECTORY_KEY] == str(tmp_path)
    assert factory.last_directory() == str(tmp_path)


def test_a_remembered_folder_that_is_gone_is_not_offered(tmp_path, monkeypatch):
    factory, config = make_factory()
    config.values[LAST_DIRECTORY_KEY] = str(tmp_path / 'gone')
    monkeypatch.setattr(factory_module, 'default_directory', lambda: '/fallback')
    assert factory.last_directory() == '/fallback'


def test_remembering_the_same_folder_twice_writes_once(tmp_path):
    factory, config = make_factory()
    factory.remember_directory(str(tmp_path))
    factory.remember_directory(str(tmp_path))
    factory.remember_directory(None)
    assert config.writes == 1
