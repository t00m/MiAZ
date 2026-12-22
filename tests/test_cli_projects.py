#!/usr/bin/python3

"""`miaz project` and `miaz search --project`: no display, nothing changed."""

import io
import json
import os
import zipfile

import pytest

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
             'members': [], 'rule': [{'sentby': 'BANK'}],
             'expected': [{'id': 'a', 'label': 'Bank certificate',
                           'rule': [{'sentby': 'BANK'}]},
                          {'id': 'b', 'label': 'Property tax'}]},
            {'key': 'CAR', 'title': 'Car', 'members': [CAR]},
            {'key': 'TAX2020', 'title': 'Taxes 2020', 'members': [],
             'status': 'archived'}):
        with open(os.path.join(folder, project['key'] + '.json'), 'w',
                  encoding='utf-8') as handler:
            json.dump(project, handler)

    def call(*argv):
        out, err = io.StringIO(), io.StringIO()
        code = main(list(argv), out, err, env=miaz_env)
        return code, out.getvalue(), err.getvalue()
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
    assert out.splitlines()[1].split() == ['CAR', 'Car', 'open', '1']
    assert '0/2' in out and 'TAX2020' not in out
    records = json.loads(run('project', 'list', '--all', '--json')[1])
    assert [record['key'] for record in records] == ['CAR', 'TAX2020', 'TAX2025']
    assert records[2]['missing'] == 2


def test_show_and_missing(run):
    assert run('project', 'show', 'CAR')[:2] == (0, f'{CAR}\n')
    assert run('project', 'show', 'TAX2025', '--missing')[1] == (
        f'Bank certificate  ({BANK}?)\nProperty tax\n')
    assert run('project', 'show', 'CAR', '--missing')[:2] == (1, '')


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
