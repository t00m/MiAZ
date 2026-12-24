#!/usr/bin/python3

"""Notes on projects: where they are kept, whose they are, and what happens to
them when their project goes."""

import os

import pytest

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.notes import NotesBackup, NotesStore, notes_dir
from MiAZ.backend.projectnotes import (ProjectNotes, notes_of_documents,
                                       without_ocr)
from MiAZ.backend.projects import ProjectStore

BANK = '20250310-ES-FIN-BANK-CERT-interest-ANNA.pdf'
CAR = '20240110-ES-CAR-GARAGE-INV-tyres-ANNA.pdf'


@pytest.fixture
def docs(tmp_path):
    (tmp_path / 'repo' / '.conf').mkdir(parents=True)
    return str(tmp_path / 'repo')


@pytest.fixture
def projects(docs):
    return ProjectStore(docs, os.path.join(docs, '.conf'))


@pytest.fixture
def notes(docs):
    return ProjectNotes(docs)


@pytest.fixture
def documents(docs):
    return NotesStore(notes_dir(docs), MiAZLog('test'))


def bodies(found):
    return [note.body for note in found]


def test_reading_makes_no_folder(notes):
    assert notes.paths('TAX') == [] and notes.keys() == []
    assert not os.path.exists(notes.root)


def test_a_key_that_starts_like_another_has_its_own_notes(notes):
    notes.create('TAX', {}, 'mine')
    notes.create('TAX_2025', {}, 'the other')
    assert bodies(notes.notes('TAX')) == ['mine']


@pytest.mark.parametrize('key', ['TAX', 'A/B', '..', '.hidden', 'Año 2025', 'A%2FB'])
def test_any_old_key_can_have_notes(notes, key):
    path = notes.create(key, {}, 'text')
    assert os.path.dirname(os.path.dirname(os.path.realpath(path))) == (
        os.path.realpath(notes.root))
    assert notes.key_of(path) == key
    assert notes.keys() == [key]


def test_they_are_no_notes_of_documents(notes, documents):
    """Nor orphans, to this MiAZ or to an older one: both read list_all."""
    path = notes.create('TAX', {}, 'call them')
    assert documents.list_all() == []
    assert notes.key_of(documents.create(BANK, {}, 'x')) is None
    note = documents.load(path, project='TAX', project_title='Taxes')
    assert (note.document_id, note.about) == ('', 'Taxes')


def test_a_new_project_does_not_inherit_the_notes_of_a_deleted_one(projects, notes):
    old = projects.create('Taxes 2025')
    notes.create(old.key, {}, 'kept')
    assert projects.delete(old.key)
    new = projects.create('Taxes 2025')
    assert new.key != old.key
    assert notes.count(new.key) == 0
    kept, = notes.all_notes({new.key: new.title})
    assert (kept.body, kept.project_title) == ('kept', 'Taxes 2025')


def test_without_notes_the_key_is_free_again(projects, notes):
    key = projects.create('Taxes').key
    notes.create(key, {}, 'one')
    notes.create(key, {}, 'two')
    projects.delete(key)
    assert notes.delete(key) == 2
    assert not os.path.exists(notes.folder(key))
    assert projects.create('Taxes').key == key


def test_the_folder_stays_when_it_holds_something_else(notes):
    notes.create('TAX', {}, 'one')
    other = os.path.join(notes.folder('TAX'), 'photo.jpg')
    with open(other, 'w', encoding='utf-8') as fout:
        fout.write('x')
    assert notes.delete('TAX') == 1
    assert os.path.exists(other)


def test_the_notes_of_its_documents_are_found_not_copied(documents):
    first = documents.create(BANK, {}, 'ask for the original')
    documents.create(BANK, {'Category': 'OCR'}, 'read by a machine')
    documents.create(CAR, {}, 'not in the project')
    found = notes_of_documents(documents, [BANK])
    assert len(found) == 2
    assert [note.path for note in without_ocr(found)] == [first]


def test_a_backup_brings_them_back(docs, notes, tmp_path):
    notes.create('TAX', {}, 'one')
    backup = NotesBackup(notes_dir(docs), MiAZLog('test'))
    target = str(tmp_path / 'notes.zip')
    assert backup.backup(target) == 1
    notes.delete('TAX')
    assert backup.restore(target) == 1
    assert bodies(notes.notes('TAX')) == ['one']


def test_a_note_moves_between_projects_and_documents(projects, notes, documents):
    old, new = projects.create('Old').key, projects.create('New').key
    path = notes.create(old, {'Priority': 'High'}, 'call the bank')
    projects.delete(old)
    path = notes.attach(path, new)
    moved, = notes.notes(new)
    assert (moved.path, moved.body, moved.priority) == (
        path, 'call the bank', 'High')
    # Nothing is left of the deleted project, so its key is free.
    assert not os.path.exists(notes.folder(old))
    assert notes.attach(path, new) == path
    path = notes.attach_to_document(path, documents, BANK)
    assert documents.list_for_document(BANK) == [path]
    assert notes.keys() == []
    path = notes.attach(path, new)
    assert documents.list_all() == [] and notes.paths(new) == [path]


def test_moved_notes_do_not_overwrite_each_other(projects, notes):
    paths = [notes.create(key, {}, key) for key in ('A', 'B', 'C')]
    for path in paths:
        notes.attach(path, 'C')
    assert sorted(bodies(notes.notes('C'))) == ['A', 'B', 'C']
