#!/usr/bin/python3

"""
Deleting documents from the window: they go to the Trash, a drive without a
Trash asks before deleting for good, and a failure is reported by name.

The files live outside the repository, so the shared test repository is left
as it was. The real Trash is never touched: tests/conftest.py swaps it for a
throwaway folder.
"""

from MiAZ.backend import util as util_module


def test_deleted_documents_go_to_the_trash(miaz, tmp_path, fake_trash):
    doc = tmp_path / 'a.pdf'
    doc.write_text('x')
    removed = []
    miaz.service('actions').delete_documents(
        {str(doc)}, on_done=lambda paths: removed.extend(paths))
    miaz.pump(0.2)
    assert removed == [str(doc)]
    assert (fake_trash / 'a.pdf').exists()


def test_a_drive_without_trash_asks_before_deleting_for_good(miaz, tmp_path,
                                                           monkeypatch):
    def refuse(_path):
        raise util_module.TrashUnsupported('no trash')

    monkeypatch.setattr(util_module, 'trash_file', refuse)
    doc = tmp_path / 'b.pdf'
    doc.write_text('x')
    removed = []
    miaz.service('actions').delete_documents(
        {str(doc)}, on_done=lambda paths: removed.extend(paths))
    miaz.pump(0.3)
    dialog = miaz.widget('dialog-delete-permanent')
    assert dialog is not None, 'a permanent delete is asked first'
    assert doc.exists(), 'nothing is deleted before the answer'

    dialog.emit('response', 'cancel')
    miaz.pump(0.2)
    assert doc.exists()
    assert removed == []

    miaz.service('actions').delete_documents(
        {str(doc)}, on_done=lambda paths: removed.extend(paths))
    miaz.pump(0.3)
    miaz.widget('dialog-delete-permanent').emit('response', 'apply')
    miaz.pump(0.2)
    assert not doc.exists()
    assert removed == [str(doc)]


def test_a_failed_delete_is_reported(miaz, tmp_path):
    missing = tmp_path / 'missing.pdf'
    miaz.app.remove_widget('dialog-delete-failed')
    miaz.service('actions').delete_documents({str(missing)})
    miaz.pump(0.3)
    dialog = miaz.widget('dialog-delete-failed')
    assert dialog is not None
    assert 'missing.pdf' in dialog.get_body()
    dialog.force_close()
