#!/usr/bin/python3

"""
MiAZImportFromZip and MiAZAutoScan must not overwrite a document whose name
is taken.

Both built a target with filename_normalize and copied to it. The copy
overwrites by default, so a ZIP holding two scan.pdf kept only the last one,
and a scan whose name already existed replaced the document in the
repository. The core import already numbered the concept through
importer.free_target; the plugins now go through the same rule.

AutoScan's batch pages had a second problem: the page number went after the
last field, so the recipient JOHNDOE became JOHNDOE_1.
"""

import importlib.util
import logging
import os

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

import pytest

from MiAZ.backend.importer import import_paths
from MiAZ.backend.util import MiAZUtil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = os.path.join(ROOT, 'data', 'resources', 'plugins')


class MockApp:
    def get_config(self, name):
        return None


def _load(directory, module):
    path = os.path.join(PLUGINS, directory, f'{module}.py')
    spec = importlib.util.spec_from_file_location(f'test_{module}', path)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture(scope='module')
def importfromzip():
    return _load('MiAZImportFromZip', 'importfromzip')


@pytest.fixture(scope='module')
def autoscan():
    return _load('MiAZAutoScan', 'autoscan')


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w') as handle:
        handle.write(text)


def _contents(directory):
    result = {}
    for name in sorted(os.listdir(directory)):
        with open(os.path.join(directory, name)) as handle:
            result[name] = handle.read()
    return result


def test_a_zip_with_two_files_of_the_same_name_keeps_both(importfromzip, tmp_path):
    docs = tmp_path / 'docs'
    docs.mkdir()
    sources = []
    for folder in ('a', 'b'):
        path = str(tmp_path / 'zip' / folder / 'scan.pdf')
        _write(path, f'content {folder}')
        sources.append(path)

    util = MiAZUtil(MockApp())
    targets, failed = importfromzip.copy_into_repository(
        util, str(docs), sources, logging.getLogger('test'))

    assert failed == []
    assert _contents(str(docs)) == {
        '-----SCAN-.pdf': 'content a',
        '-----SCAN_2-.pdf': 'content b',
    }
    assert [os.path.basename(t) for t in targets] == ['-----SCAN-.pdf', '-----SCAN_2-.pdf']


def test_a_zip_document_does_not_replace_one_in_the_repository(importfromzip, tmp_path):
    docs = tmp_path / 'docs'
    docs.mkdir()
    name = '20241105-ES-HOU-BANK-INV-STATEMENT-JOHNDOE.pdf'
    _write(str(docs / name), 'already here')
    source = str(tmp_path / 'zip' / name)
    _write(source, 'from the zip')

    util = MiAZUtil(MockApp())
    importfromzip.copy_into_repository(
        util, str(docs), [source], logging.getLogger('test'))

    assert _contents(str(docs)) == {
        name: 'already here',
        '20241105-ES-HOU-BANK-INV-STATEMENT_2-JOHNDOE.pdf': 'from the zip',
    }


def test_a_zip_copy_that_fails_is_not_counted(importfromzip, tmp_path):
    docs = tmp_path / 'docs'
    docs.mkdir()
    util = MiAZUtil(MockApp())
    targets, failed = importfromzip.copy_into_repository(
        util, str(docs), [str(tmp_path / 'gone.pdf')], logging.getLogger('test'))

    assert targets == []
    assert failed == ['gone.pdf']


def test_a_scan_does_not_replace_a_document_of_the_same_name(tmp_path):
    """AutoScan imports through import_paths; this is the case it hit."""
    docs = tmp_path / 'docs'
    docs.mkdir()
    name = '20241105-ES-HOU-SCAN-INV-AUTOSCAN_101500-JOHNDOE.pdf'
    _write(str(docs / name), 'first scan')
    source = str(tmp_path / 'tmp' / name)
    _write(source, 'second scan')

    imported, failed = import_paths(MiAZUtil(MockApp()), str(docs), [source])

    assert failed == []
    assert imported == ['20241105-ES-HOU-SCAN-INV-AUTOSCAN_101500_2-JOHNDOE.pdf']
    assert _contents(str(docs))[name] == 'first scan'


@pytest.mark.parametrize('basename, stem', [
    ('20241105-ES-HOU-SCAN-INV-AUTOSCAN_101500-JOHNDOE',
     '20241105-ES-HOU-SCAN-INV-AUTOSCAN_101500_%d-JOHNDOE'),
    ('20241105---SCAN--AUTOSCAN_101500-',
     '20241105---SCAN--AUTOSCAN_101500_%d-'),
    ('not-normalized', 'not-normalized_%d'),
])
def test_the_batch_page_number_goes_on_the_concept(autoscan, basename, stem):
    assert autoscan.batch_page_stem(basename) == stem


def test_batch_pages_sort_by_page_number(autoscan):
    stem = autoscan.batch_page_stem('20241105-ES-HOU-SCAN-INV-AUTOSCAN_101500-JOHNDOE')
    pages = [f"/tmp/{stem.replace('%d', str(n))}.pdf" for n in (10, 2, 1)]

    ordered = sorted(pages, key=lambda path: autoscan.batch_page_index(stem, path))

    assert [autoscan.batch_page_index(stem, p) for p in ordered] == [1, 2, 10]
    assert autoscan.batch_page_index(stem, '/tmp/something-else.pdf') == 0


class CountingWorkspace:
    """Hands out suspend handles and counts the ones still held."""

    def __init__(self):
        self.held = 0

    def suspend_updates(self):
        workspace = self

        class Handle:
            released = False

            def release(self):
                if not self.released:
                    self.released = True
                    workspace.held -= 1

        self.held += 1
        return Handle()


def _pump():
    from gi.repository import GLib
    context = GLib.MainContext.default()
    while context.pending():
        context.iteration(False)


def test_two_scans_in_a_row_both_let_the_workspace_refresh(autoscan, monkeypatch):
    """The second scan used to overwrite the first one's handle, which then
    could never be released: the workspace stopped refreshing."""
    started = []
    monkeypatch.setattr(autoscan, 'run_in_background',
                        lambda work, **kwargs: started.append(work))
    scanner = autoscan.MiAZAutoScanPlugin.__new__(autoscan.MiAZAutoScanPlugin)
    scanner.workspace = CountingWorkspace()
    scanner._do_scan = lambda source_override=None: None
    scanner._start_scan(None)
    scanner._start_scan(None)
    assert scanner.workspace.held == 2
    for work in started:
        work()
    _pump()
    assert scanner.workspace.held == 0


def test_a_scan_that_fails_still_lets_the_workspace_refresh(autoscan, monkeypatch):
    started = []
    monkeypatch.setattr(autoscan, 'run_in_background',
                        lambda work, **kwargs: started.append(work))
    scanner = autoscan.MiAZAutoScanPlugin.__new__(autoscan.MiAZAutoScanPlugin)
    scanner.workspace = CountingWorkspace()

    def broken(source_override=None):
        raise RuntimeError('no scanner')

    scanner._do_scan = broken
    scanner._start_scan(None)
    with pytest.raises(RuntimeError):
        started[0]()
    _pump()
    assert scanner.workspace.held == 0
