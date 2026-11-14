#!/usr/bin/python3

"""MiAZExport2Zip: the archive name, and what the summary says."""

import importlib.util
import os
from datetime import datetime

import pytest

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      'data', 'resources', 'plugins', 'MiAZExport2Zip', 'export2zip.py')

MOMENT = datetime(2026, 11, 14, 15, 30, 0)


@pytest.fixture(scope='module')
def plugin():
    spec = importlib.util.spec_from_file_location('miaz_export2zip_plugin', PLUGIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_archive_is_named_after_the_moment(plugin, tmp_path):
    assert plugin.archive_name(str(tmp_path), MOMENT) == 'MiAZ-20261114-153000.zip'


def test_an_existing_archive_is_never_replaced(plugin, tmp_path):
    (tmp_path / 'MiAZ-20261114-153000.zip').write_text('earlier')
    (tmp_path / 'MiAZ-20261114-153000 (2).zip').write_text('earlier')
    assert plugin.archive_name(str(tmp_path), MOMENT) == 'MiAZ-20261114-153000 (3).zip'


class FakeUtil:
    def __init__(self, refuse=()):
        self.refuse = set(refuse)
        self.zipped = None

    def get_temp_dir(self):
        import tempfile
        return tempfile.mkdtemp()

    def directory_create(self, path):
        os.makedirs(path, exist_ok=True)

    def filename_copy(self, source, target):
        return os.path.basename(source) not in self.refuse

    def zip(self, filename, directory):
        self.zipped = filename
        if os.path.basename(os.path.dirname(filename)) == 'readonly':
            raise PermissionError(13, 'Permission denied')
        return filename


def make(plugin, util):
    exporter = plugin.Export2Zip.__new__(plugin.Export2Zip)
    exporter.util = util
    exporter.repository = type('Repo', (), {'docs': '/repo'})()
    exporter.log = type('Log', (), {'error': lambda *a: None})()
    return exporter


def test_a_document_that_could_not_be_copied_is_named(plugin, tmp_path):
    util = FakeUtil(refuse={'b.pdf'})
    summary = make(plugin, util)._compress_all(['a.pdf', 'b.pdf'], str(tmp_path),
                                               lambda *a: None)
    assert summary.startswith('1 document compressed into MiAZ-')
    assert 'b.pdf' in summary
    assert os.path.dirname(util.zipped) == str(tmp_path)


def test_an_archive_that_could_not_be_written_is_not_reported_as_done(plugin, tmp_path):
    target = tmp_path / 'readonly'
    target.mkdir()
    summary = make(plugin, FakeUtil())._compress_all(['a.pdf'], str(target),
                                                     lambda *a: None)
    assert 'could not be written' in summary
    assert 'compressed' not in summary


def test_nothing_copied_makes_no_archive(plugin, tmp_path):
    util = FakeUtil(refuse={'a.pdf'})
    summary = make(plugin, util)._compress_all(['a.pdf'], str(tmp_path), lambda *a: None)
    assert util.zipped is None
    assert 'no ZIP file' in summary
