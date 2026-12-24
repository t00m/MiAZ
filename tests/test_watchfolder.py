#!/usr/bin/python3

"""
MiAZWatchFolder: what is taken from a folder, and that a file never leaves it
before the repository has it.
"""

import os
import sys

import pytest

from MiAZ.backend import importer
from MiAZ.backend import util as util_module
from MiAZ.backend.duplicates import ContentIndex
from MiAZ.backend.util import MiAZUtil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(ROOT, 'data', 'resources', 'plugins', 'MiAZWatchFolder')


@pytest.fixture
def inbox(monkeypatch):
    monkeypatch.syspath_prepend(PLUGIN_DIR)
    from folderwatch import inbox
    yield inbox
    for name in ('folderwatch', 'folderwatch.inbox'):
        sys.modules.pop(name, None)


@pytest.fixture
def folder(tmp_path):
    path = tmp_path / 'in'
    path.mkdir()
    return path


@pytest.fixture
def docs(tmp_path):
    path = tmp_path / 'docs'
    path.mkdir()
    return path


@pytest.fixture
def util():
    class App:
        def get_service(self, _name):
            return None
    return MiAZUtil(App())


def move(util, docs, path, content=None):
    return importer.move_into_repository(
        util, str(docs), str(path), content or ContentIndex(str(docs)))


# What waits

def test_only_finished_files_directly_inside_wait(inbox, folder):
    (folder / 'letter.pdf').write_text('a')
    (folder / 'sub').mkdir()
    (folder / 'sub' / 'deep.pdf').write_text('a')
    (folder / 'link.pdf').symlink_to(folder / 'letter.pdf')
    (folder / 'empty.pdf').write_text('')
    for name in ('.hidden.pdf', 'Thumbs.db', '~$letter.docx', 'big.PDF.part',
                 'big.crdownload'):
        (folder / name).write_text('a')
    assert [os.path.basename(path) for path in inbox.waiting(str(folder))] == ['letter.pdf']


def test_a_missing_folder_and_a_repository_hold_nothing(inbox, folder):
    assert inbox.waiting(str(folder / 'gone')) == {}
    (folder / 'letter.pdf').write_text('a')
    (folder / '.conf').mkdir()
    (folder / '.conf' / 'repo.json').write_text('{}')
    assert inbox.waiting(str(folder)) == {}


def test_a_file_is_ready_once_it_stops_changing(inbox, folder):
    path = folder / 'letter.pdf'
    path.write_text('a')
    seen, ready = inbox.look([str(folder)], {}, {})
    assert ready == []
    path.write_text('a longer one')
    seen, ready = inbox.look([str(folder)], seen, {})
    assert ready == []
    seen, ready = inbox.look([str(folder)], seen, {})
    assert ready == [str(path)]


def test_a_file_left_alone_comes_back_when_it_changes(inbox, folder):
    path = folder / 'letter.pdf'
    path.write_text('a')
    seen, _ready = inbox.look([str(folder)], {}, {})
    leave = {str(path): list(seen[str(path)])}
    assert inbox.look([str(folder)], seen, leave)[1] == []
    path.write_text('another')
    seen, _ready = inbox.look([str(folder)], seen, leave)
    assert inbox.look([str(folder)], seen, leave)[1] == [str(path)]


def test_a_repository_is_never_watched(inbox, folder, docs, tmp_path):
    (docs / 'sub').mkdir()
    (tmp_path / 'docs-in').mkdir()
    assert inbox.refusal(str(docs), [], [str(docs)]) == inbox.IS_REPOSITORY
    assert inbox.refusal(str(docs / 'sub'), [], [str(docs)]) == inbox.IS_REPOSITORY
    assert inbox.refusal(str(tmp_path / 'docs-in'), [], [str(docs)]) == ''
    assert inbox.refusal(str(folder), [str(folder)], []) == inbox.IS_WATCHED
    (tmp_path / 'link').symlink_to(docs)
    assert inbox.refusal(str(tmp_path / 'link'), [], [str(docs)]) == inbox.IS_REPOSITORY


# Moving one in

def test_a_file_moves_in_and_the_original_to_the_trash(util, docs, folder, fake_trash):
    path = folder / 'letter.pdf'
    path.write_text('hello')
    moved = move(util, docs, path)
    assert (moved.trashed, moved.error) == (True, '')
    with open(moved.target) as handle:
        assert handle.read() == 'hello'
    assert not path.exists()
    assert (fake_trash / 'letter.pdf').read_text() == 'hello'


def test_the_same_content_is_not_added_twice(util, docs, folder):
    content = ContentIndex(str(docs))
    for name in ('one.pdf', 'two.pdf'):
        (folder / name).write_text('same')
    assert move(util, docs, folder / 'one.pdf', content).target
    moved = move(util, docs, folder / 'two.pdf', content)
    assert (moved.target, moved.trashed, moved.error) == ('', True, '')
    assert len(os.listdir(docs)) == 1 and os.listdir(folder) == []


def test_a_name_in_use_is_not_replaced(util, docs, folder, tmp_path):
    (folder / 'scan.pdf').write_text('one')
    first = move(util, docs, folder / 'scan.pdf').target
    (folder / 'scan.pdf').write_text('two')
    assert move(util, docs, folder / 'scan.pdf').target != first
    assert len(os.listdir(docs)) == 2


def test_a_bad_copy_is_removed_and_the_original_stays(util, docs, folder, monkeypatch):
    path = folder / 'letter.pdf'
    path.write_text('hello')

    def half(_source, target):
        with open(target, 'w') as handle:
            handle.write('hel')
        return True

    monkeypatch.setattr(util, 'filename_copy', half)
    moved = move(util, docs, path)
    assert moved.error and not moved.trashed
    assert path.exists() and os.listdir(docs) == []


def test_a_file_still_being_written_stays(util, docs, folder, monkeypatch):
    path = folder / 'letter.pdf'
    path.write_text('hello')
    copy = util.filename_copy

    def copy_and_grow(source, target):
        done = copy(source, target)
        with open(source, 'a') as handle:
            handle.write(' and more')
        return done

    monkeypatch.setattr(util, 'filename_copy', copy_and_grow)
    moved = move(util, docs, path)
    assert moved.error and path.exists() and os.listdir(docs) == []


def test_without_a_trash_the_original_stays(util, docs, folder, monkeypatch):
    def refuse(_path):
        raise util_module.TrashUnsupported('no trash')
    monkeypatch.setattr(util_module, 'trash_file', refuse)
    path = folder / 'letter.pdf'
    path.write_text('hello')
    moved = move(util, docs, path)
    assert moved.target and not moved.trashed and not moved.error
    assert path.exists()
