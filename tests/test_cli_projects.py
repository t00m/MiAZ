#!/usr/bin/python3

"""`miaz project` and `miaz search --project`: no display, nothing changed."""

import io
import json
import os
import zipfile

import pytest

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.notes import NotesStore, notes_dir
from MiAZ.backend.projectnotes import ProjectNotes
from MiAZ.frontend.console.cli import main

BANK = '20250310-ES-FIN-BANK-CERT-interest-ANNA.pdf'
CAR = '20240110-ES-CAR-GARAGE-INV-tyres-ANNA.pdf'


@pytest.fixture
def run(tmp_path, miaz_env, make_repo, register_repo):
    repo = make_repo('Home', [BANK, CAR])
    register_repo(miaz_env, 'Home', repo, current=True)
    folder = os.path.join(repo, '.conf', 'projects')
    os.makedirs(folder)
    for project in (
            {'key': 'TAX2025', 'title': 'Taxes 2025', 'deadline': '20260630',
             'members': [BANK],
             'tasks': [{'id': 'a', 'text': 'Bank certificate', 'done': True},
                       {'id': 'b', 'text': 'Property tax', 'done': False}]},
            {'key': 'CAR', 'title': 'Car', 'category': 'Vehicles', 'members': [CAR]},
            {'key': 'TAX2020', 'title': 'Taxes 2020', 'members': [],
             'status': 'archived'}):
        with open(os.path.join(folder, project['key'] + '.json'), 'w',
                  encoding='utf-8') as handler:
            json.dump(project, handler)

    def call(*argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), out, err, env=miaz_env)
        return code, out.getvalue(), err.getvalue()
    call.repo = repo
    return call


def test_search_inside_a_project(run):
    # Neither document has values the configuration knows.
    assert run('search', '--project', 'tax2025') == (0, f'{BANK}\n', '')
    assert run('search', 'tyres', '--project', 'TAX2025')[0] == 1


def test_a_project_has_to_be_one(run):
    code, _out, err = run('search', '--project', 'tax')
    assert code == 2 and 'TAX2020' in err and 'TAX2025' in err
    assert run('project', 'show', 'boat')[0] == 2


def test_list(run):
    code, out, _err = run('project', 'list')
    assert code == 0
    assert out.splitlines()[1].split() == ['CAR', 'Car', 'Vehicles', 'open', '1']
    assert '1/2' in out and 'TAX2020' not in out
    records = json.loads(run('project', 'list', '--all', '--json')[1])
    assert [record['key'] for record in records] == ['CAR', 'TAX2020', 'TAX2025']
    assert (records[2]['tasks'], records[2]['tasks_done']) == (2, 1)


def test_show_and_todo(run):
    assert run('project', 'show', 'CAR')[:2] == (0, f'{CAR}\n')
    assert run('project', 'show', 'TAX2025', '--todo')[1] == 'Property tax\n'
    assert json.loads(run('project', 'show', 'TAX2025', '--todo', '--json')[1]) == [
        'Property tax']
    assert run('project', 'show', 'CAR', '--todo')[:2] == (1, '')


def test_export(run, tmp_path):
    target = tmp_path / 'car.zip'
    assert run('project', 'export', 'CAR', '--zip', str(target))[0] == 0
    with zipfile.ZipFile(target) as package:
        assert len(package.namelist()) == 3
    assert run('project', 'export', 'CAR', '--zip', str(target))[0] == 2


def test_the_help_lists_it(run, capsys):
    with pytest.raises(SystemExit):
        run('project', '--help')
    assert 'export' in capsys.readouterr().out


# Notes

def write_notes(run):
    documents = NotesStore(notes_dir(run.repo), MiAZLog('test'))
    documents.create(BANK, {}, 'ask for the <original>')
    documents.create(BANK, {'Category': 'OCR'}, 'read by a machine')
    documents.create(CAR, {}, 'winter tyres')
    ProjectNotes(run.repo).create('TAX2025', {}, 'call the adviser')


def test_the_notes_of_a_project_and_of_its_documents(run):
    write_notes(run)
    code, out, _err = run('notes', '--project', 'taxes 2025', '--json')
    records = json.loads(out)
    assert code == 0 and len(records) == 3
    own, = [record for record in records if record['project']]
    assert (own['project'], own['document']) == ('TAX2025', '')
    assert own['body'] == 'call the adviser'
    assert {record['document'] for record in records} == {'', BANK}
    # The filters narrow it further.
    code, out, _err = run('notes', 'adviser', '--project', 'TAX2025')
    assert code == 0 and out.endswith('  Taxes 2025  call the adviser\n')


def test_every_note_includes_those_on_projects(run):
    write_notes(run)
    assert len(json.loads(run('notes', '--json')[1])) == 4
    # The title of the project is searched as a document name is.
    assert 'call the adviser' in run('notes', 'taxes')[1]
    assert 'adviser' not in run('notes', '--document', 'BANK')[1]


def test_a_project_without_notes_says_so(run):
    assert run('notes', '--project', 'CAR') == (
        1, '', 'this project has no notes\n')
    assert run('notes', '--project', 'nothing')[0] == 2


def test_the_package_has_the_notes_when_asked(run, tmp_path):
    write_notes(run)

    def index_of(*flags):
        target = tmp_path / f'package{len(flags)}'
        assert run('project', 'export', 'TAX2025', '--dir', str(target), *flags)[0] == 0
        return (target / 'index.html').read_text(encoding='utf-8')
    assert 'adviser' not in index_of()
    page = index_of('--notes')
    assert 'call the adviser' in page
    assert 'ask for the &lt;original&gt;' in page
    assert 'machine' not in page and 'winter' not in page
