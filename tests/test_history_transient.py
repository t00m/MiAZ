"""MiAZHistory: files that go away while git reads the tree."""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'data',
                                'resources', 'plugins', 'MiAZHistory'))
from history import gitstore
from history.gitstore import GitError, GitStore, GitTimeout


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(gitstore, 'STAGE_WAIT', 0)
    (tmp_path / '.conf').mkdir()
    (tmp_path / 'a.txt').write_text('a')
    store = GitStore(str(tmp_path))
    store.init('first')
    return store


def failing_add(store, monkeypatch, times):
    real, calls = store._run, []

    def run(*args, **kwargs):
        if args[0] == 'add':
            calls.append(args)
            if len(calls) <= times:
                raise GitError("git add -A: fatal: unable to stat 'x'")
        return real(*args, **kwargs)
    monkeypatch.setattr(store, '_run', run)
    return calls


def test_temporary_files_are_not_a_change(store, tmp_path):
    (tmp_path / '.conf' / '.tmp-abc.json').write_text('{}')
    (tmp_path / '.conf' / 'KEY.vcf.tmp').write_text('x')
    assert not store.is_dirty()
    assert store.record('x') is None


def test_an_existing_history_is_upgraded_once(store, tmp_path):
    exclude = tmp_path / '.git' / 'info' / 'exclude'
    exclude.write_text('# mine\nkeep-me')
    store.ignore_transient()
    store.ignore_transient()
    assert exclude.read_text() == '# mine\nkeep-me\n.tmp-*.json\n*.vcf.tmp\n'


def test_staging_is_tried_again(store, tmp_path, monkeypatch):
    calls = failing_add(store, monkeypatch, 2)
    (tmp_path / 'b.txt').write_text('b')
    assert store.record('b') is not None
    assert len(calls) == 3
    assert not store.is_dirty()


def test_a_lasting_failure_is_reported(store, tmp_path, monkeypatch):
    failing_add(store, monkeypatch, 99)
    (tmp_path / 'b.txt').write_text('b')
    before = store.states()
    with pytest.raises(GitError):
        store.record('b')
    assert store.states() == before


def test_a_timeout_is_not_tried_again(store, tmp_path, monkeypatch):
    real, calls = store._run, []

    def run(*args, **kwargs):
        if args[0] == 'add':
            calls.append(args)
            raise GitTimeout('git add -A: gave up after 3600s')
        return real(*args, **kwargs)
    monkeypatch.setattr(store, '_run', run)
    (tmp_path / 'b.txt').write_text('b')
    with pytest.raises(GitTimeout):
        store.record('b')
    assert len(calls) == 1


def test_a_change_that_went_away_adds_no_state(store, monkeypatch):
    before = store.states()
    monkeypatch.setattr(store, 'is_dirty', lambda: True)
    assert store.record('nothing') is None
    assert store._rescue_pending(store._read_state(), 'nothing') == before
