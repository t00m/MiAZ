#!/usr/bin/python3

"""
MiAZWatchFolder in the running application: choosing a folder, files moving in
by themselves, and letting a folder go.
"""

import os

import pytest

from MiAZ.backend import util as util_module


@pytest.fixture
def watch(clean_view):
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('watchfolder')
    was_loaded = system.is_plugin_loaded(info)
    if not was_loaded:
        assert system.load_plugin(info)
        clean_view.pump(0.5)
    plugin = system.get_extension('watchfolder')
    docs = clean_view.service('repo').docs
    before = set(os.listdir(docs))
    yield plugin
    clean_view.wait_until(lambda: not plugin._busy, message='the plugin is idle')
    plugin.folders[:] = []
    plugin.plugin.set_config_key('folders', [])
    plugin.plugin.set_config_key('kept', {})
    if not was_loaded:
        system.unload_plugin(info)
    for name in set(os.listdir(docs)) - before:
        os.unlink(os.path.join(docs, name))
    clean_view.pump(1.0)


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / 'My & scans'
    path.mkdir()
    return path


def look(watch, driver):
    """The next look, without the ten seconds."""
    driver.wait_until(lambda: not watch._busy, message='the plugin is idle')
    watch.look()
    driver.pump(0.2)
    driver.wait_until(lambda: not watch._busy, message='the look ends')


def test_a_chosen_folder_is_emptied_into_the_repository(
        clean_view, watch, folder, fake_trash, monkeypatch):
    said = []
    monkeypatch.setattr(watch.srvdlg, 'show_toast',
                        lambda text, **more: said.append((text, more['on_button'])))
    docs = clean_view.service('repo').docs
    before = set(os.listdir(docs))
    (folder / 'brand-new-letter.pdf').write_text('nobody has seen it')
    watch.ask_folder(str(folder))
    clean_view.pump(0.3)
    dialog = clean_view.widget('watchfolder-confirm')
    assert '1 file' in dialog.get_body() and 'Trash' in dialog.get_body()
    assert '&amp;' in dialog.get_heading()
    assert os.listdir(folder) == ['brand-new-letter.pdf']
    dialog.emit('response', 'apply')
    dialog.force_close()
    assert watch.plugin.get_config_key('folders') == [str(folder)]
    look(watch, clean_view)
    look(watch, clean_view)
    clean_view.wait_until(lambda: said, message='the arrival is announced')
    (name,) = set(os.listdir(docs)) - before
    assert 'LETTER' in name
    assert os.listdir(folder) == []
    assert (fake_trash / 'brand-new-letter.pdf').exists()
    text, show = said[0]
    assert text.startswith('1 document added')
    clean_view.wait_until(
        lambda: clean_view.service('index').document(name) is not None,
        message='the document is listed')
    show()
    clean_view.pump(0.5)
    assert clean_view.displayed() == [name]
    assert clean_view.service('watcher').get_active()


def test_without_a_trash_it_is_added_once(clean_view, watch, folder, monkeypatch):
    def refuse(_path):
        raise util_module.TrashUnsupported('no trash')
    monkeypatch.setattr(util_module, 'trash_file', refuse)
    errors = []
    monkeypatch.setattr(watch.srvdlg, 'show_error', lambda **more: errors.append(more['body']))
    docs = clean_view.service('repo').docs
    before = set(os.listdir(docs))
    (folder / 'stays.pdf').write_text('this one stays')
    watch.folders.append(str(folder))
    for _turn in range(4):
        look(watch, clean_view)
    (name,) = set(os.listdir(docs)) - before
    assert len(errors) == 1 and 'stays.pdf' in errors[0]
    # Not even after the document was deleted from the repository.
    os.unlink(os.path.join(docs, name))
    look(watch, clean_view)
    look(watch, clean_view)
    assert set(os.listdir(docs)) == before


def test_the_open_repository_is_refused(clean_view, watch, monkeypatch):
    errors = []
    monkeypatch.setattr(watch.srvdlg, 'show_error', lambda **more: errors.append(more['title']))
    watch.ask_folder(clean_view.service('repo').docs)
    assert len(errors) == 1 and watch.folders == []


def test_the_menu_opens_the_list_and_a_folder_can_go(clean_view, watch, folder):
    watch.folders.append(str(folder))
    watch.show_folders()
    clean_view.pump(0.8)
    window = clean_view.widget('repository-settings-nav').get_root()
    try:
        assert watch._group is not None and watch._group.get_mapped()
        assert [row.get_title() for row in watch._rows] == [str(folder)]
        watch._on_remove_folder(None, str(folder))
        assert watch.folders == [] and len(watch._rows) == 1
        assert watch.plugin.get_config_key('folders') == []
    finally:
        window.close()
        clean_view.pump(0.4)


def test_taking_a_folder_off_the_list_stops_a_run(clean_view, watch, folder):
    (folder / 'a.pdf').write_text('a')
    results = watch._move_all(clean_view.service('repo').docs,
                              [str(folder / 'a.pdf')], lambda *_args: None)
    assert results == [] and (folder / 'a.pdf').exists()
