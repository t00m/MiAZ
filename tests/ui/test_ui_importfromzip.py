#!/usr/bin/python3

"""
MiAZImportFromZip in the running application: a document already in the
repository is skipped by content, a new one arrives, and system files stay out.
"""

import os
import zipfile

import pytest

from tests.ui.conftest import ALPHA_DOCS


@pytest.fixture
def importfromzip(clean_view):
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('importfromzip')
    if info is None:
        pytest.skip('MiAZImportFromZip is not in the plugin index')
    started_loaded = system.is_plugin_loaded(info)
    if not started_loaded:
        assert system.load_plugin(info)
        clean_view.pump(0.5)
    yield system.get_extension('importfromzip')
    if not started_loaded:
        system.unload_plugin(info)
        clean_view.pump(0.3)


def test_a_zip_import_skips_what_is_there_and_leaves_junk_out(clean_view, importfromzip,
                                                              tmp_path):
    repository = clean_view.service('repo')
    existing = os.path.join(repository.docs, ALPHA_DOCS[0])
    with open(existing, 'rb') as handle:
        same_bytes = handle.read()
    archive = tmp_path / 'batch.zip'
    with zipfile.ZipFile(archive, 'w') as handle:
        handle.writestr('copy-of-mortgage.pdf', same_bytes)
        handle.writestr('brand-new-letter.pdf', b'a letter nobody has seen')
        handle.writestr('Thumbs.db', b'junk')

    before = set(os.listdir(repository.docs))
    importfromzip._on_confirm_response(None, 'apply', str(archive))
    clean_view.wait_until(lambda: set(os.listdir(repository.docs)) != before,
                          message='the import to finish')
    clean_view.pump(1.0)
    added = set(os.listdir(repository.docs)) - before
    try:
        assert len(added) == 1, added
        assert 'BRAND' in next(iter(added)).upper()
    finally:
        for name in added:
            os.unlink(os.path.join(repository.docs, name))
        clean_view.pump(0.5)
