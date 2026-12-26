#!/usr/bin/python3

"""Projects without a display: storage, tasks, copying, and
moving in from the files MiAZProjectMgt wrote."""

import csv
import json
import os
import zipfile
from datetime import date
from types import SimpleNamespace

import pytest

from MiAZ.backend import projectexport
from MiAZ.backend import projects as prj
from MiAZ.backend.renames import RenameJournal


def doc(name, active=True):
    stem = name.rsplit('.', 1)[0]
    day, country, group, sentby, purpose, concept, sentto = stem.split('-')
    return SimpleNamespace(
        id=name, date=day, country=country, country_dsc='', group=group,
        group_dsc='', sentby_id=sentby, sentby_dsc='', purpose=purpose,
        purpose_dsc='', subtitle=concept, sentto_id=sentto, sentto_dsc='',
        active=active, valid=True, extension='pdf', search_text_upper=name.upper())


BANK = doc('20250310-ES-FIN-BANK-CERT-interest-ANNA.pdf')
JOB = doc('20250401-ES-WORK-ACME-CERT-withholding-ANNA.pdf', active=False)
CAR = doc('20240110-ES-CAR-GARAGE-INV-tyres-ANNA.pdf')
DOCS = [BANK, JOB, CAR]


@pytest.fixture
def conf(tmp_path):
    path = tmp_path / 'repo' / '.conf'
    path.mkdir(parents=True)
    return path


@pytest.fixture
def store(conf):
    return prj.ProjectStore(str(conf.parent), str(conf))


# Storage

def test_a_project_is_one_file_and_reads_back(store, conf):
    project = store.create('Taxes 2025', deadline='20260630')
    assert project.key == 'TAXES2025'
    assert os.listdir(conf / 'projects') == ['TAXES2025.json']
    again = prj.ProjectStore(str(conf.parent), str(conf))
    assert again.get('TAXES2025').deadline == '20260630'


def test_two_projects_with_one_title_get_two_keys(store):
    assert store.create('Car').key == 'CAR'
    assert store.create('Car').key == 'CAR_2'
    assert store.create('None').key != 'None'
    assert store.create('  ¿?').key == 'PROJECT_2'


def test_a_change_to_one_project_leaves_the_other_file_alone(store, conf):
    store.create('One')
    store.create('Two')
    before = (conf / 'projects' / 'TWO.json').stat().st_mtime_ns
    store.add('ONE', [BANK.id])
    assert (conf / 'projects' / 'TWO.json').stat().st_mtime_ns == before


def test_fields_this_version_does_not_know_are_kept(store, conf):
    path = conf / 'projects' / 'X.json'
    path.parent.mkdir()
    path.write_text(json.dumps({
        'format': 1, 'key': 'X', 'title': 'X', 'members': [], 'colour': 'red',
        'tasks': [{'id': 'a', 'text': 'A', 'who': 'me'}]}))
    store.load()
    store.add('X', [BANK.id])
    data = json.loads(path.read_text())
    assert data['colour'] == 'red'
    assert data['tasks'] == [{'id': 'a', 'text': 'A', 'done': False, 'who': 'me'}]


@pytest.mark.parametrize('content', [
    '{broken', '[]', '{"key": "X"}', '{"members": []}',
    '{"key": "X", "members": "all"}'])
def test_an_unreadable_file_is_skipped_and_left_alone(store, conf, content):
    store.create('Good')
    path = conf / 'projects' / 'BAD.json'
    path.write_text(content)
    store.load()
    assert store.keys() == ['GOOD']
    assert path.read_text() == content


def test_a_closed_store_does_not_write(store, conf):
    store.create('Car')
    before = (conf / 'projects' / 'CAR.json').read_text()
    store.dispose()
    store.add('CAR', [BANK.id])
    assert store.create('Other') is None
    assert (conf / 'projects' / 'CAR.json').read_text() == before
    assert not store.delete('CAR')


def test_files_changed_by_someone_else_are_read_again(store, conf):
    store.create('Car')
    assert store.reload_if_changed() is False
    path = conf / 'projects' / 'CAR.json'
    data = json.loads(path.read_text())
    data['title'] = 'Another title'
    path.write_text(json.dumps(data))
    heard = []
    store.on_changed = lambda: heard.append(1)
    assert store.reload_if_changed() is True
    assert store.get('CAR').title == 'Another title'
    assert heard == [1]


# Membership

def test_a_document_is_in_only_when_it_was_put_there(store):
    project = store.create('P', period_from='20250101')
    assert project.documents(DOCS) == []
    assert store.add('P', [CAR.id, BANK.id, CAR.id]) == 2
    assert project.documents(DOCS) == [BANK, CAR]
    assert project.includes(BANK) and not project.includes(JOB)
    assert store.remove('P', [BANK.id, JOB.id]) == 1
    assert project.members == [CAR.id]


# Tasks

@pytest.fixture
def taxes(store):
    project = store.create('Taxes 2025', notes='Ask Anna',
                           period_from='20250101', period_to='20251231')
    for text in ('Bank certificate 2025', 'Payslips', 'Bank certificate 2025'):
        project.add_task(text)
    store.save(project)
    return project


def texts(project):
    return [task.text for task in project.tasks]


def test_tasks_are_counted_and_read_back(store, conf, taxes):
    assert len({task.id for task in taxes.tasks}) == 3
    taxes.tasks[1].done = True
    store.save(taxes)
    again = prj.ProjectStore(str(conf.parent), str(conf)).get(taxes.key)
    assert again.tasks == taxes.tasks
    assert (again.tasks_done, again.tasks_left) == (1, 2)


def test_a_new_task_never_takes_the_id_of_another(taxes):
    taxes.tasks.pop(0)
    assert taxes.add_task('New').id not in {task.id for task in taxes.tasks[:-1]}


def test_a_task_moves_and_stops_at_the_ends(taxes):
    first = taxes.tasks[0].id
    assert not taxes.move_task(first, -1)
    assert taxes.move_task(first, 1)
    assert texts(taxes) == ['Payslips', 'Bank certificate 2025', 'Bank certificate 2025']
    assert not taxes.move_task(taxes.tasks[2].id, 1)
    assert not taxes.move_task('nothing', 1)


def test_expected_documents_of_early_versions_become_tasks(store, conf):
    path = conf / 'projects' / 'T.json'
    path.parent.mkdir()
    path.write_text(json.dumps({
        'format': 1, 'key': 'T', 'title': 'T', 'members': [CAR.id],
        'rule': [], 'excluded': [], 'repeat': 12, 'successor': '',
        'expected': [
            {'id': 'a', 'label': 'Bank', 'state': 'received',
             'document': BANK.id, 'due': '20260301', 'rule': [{'sentby': 'BANK'}]},
            {'id': 'b', 'label': 'Car', 'state': 'not-needed', 'reason': 'sold'},
            {'id': 'c', 'label': 'Rent', 'state': 'open', 'due': '20260301'},
            {'id': 'd', 'label': 'Job', 'state': 'open', 'document': ''}]}))
    store.load()
    project = store.get('T')
    wanted = [('Bank', True), ('Car (sold)', True), ('Rent (2026-03-01)', False),
              ('Job', False)]
    assert [(task.text, task.done) for task in project.tasks] == wanted
    assert project.members == [CAR.id, BANK.id]
    # Reading twice, before and after the file is written again, is the same.
    store.save(project)
    assert not prj.RETIRED & set(json.loads(path.read_text()))
    store.load()
    assert store.get('T') == project


def test_days_left(taxes):
    taxes.deadline = '20260630'
    assert taxes.days_left(date(2026, 6, 28)) == 2
    assert taxes.days_left(date(2026, 7, 1)) == -1
    taxes.deadline = ''
    assert taxes.days_left() is None


# Copying

@pytest.mark.parametrize('value, months, wanted', [
    ('20250630', 12, '20260630'), ('20240229', 12, '20250228'),
    ('20250228', 36, '20280229'), ('20250131', 1, '20250228'),
    ('20251231', 1, '20260131'), ('20250310', -3, '20241210'),
    ('', 12, ''), ('20250310', 0, '20250310')])
def test_dates_move_by_months(value, months, wanted):
    assert prj.shift_date(value, months) == wanted


def test_next_years_project_starts_empty_with_the_same_tasks(store, taxes):
    store.add(taxes.key, [BANK.id])
    taxes.tasks[0].done = True
    new = prj.new_from(taxes, 'T26', prj.shift_title(taxes.title, 12), 12)
    assert new.title == 'Taxes 2026'
    assert (new.period_from, new.period_to) == ('20260101', '20261231')
    assert (new.members, new.notes) == ([], 'Ask Anna')
    assert texts(new)[:2] == ['Bank certificate 2026', 'Payslips']
    assert new.tasks_done == 0
    # The old one is as it was.
    assert taxes.tasks[0].done and texts(taxes)[0] == 'Bank certificate 2025'


def test_a_template_keeps_the_tasks_and_no_dates(tmp_path, store, taxes):
    taxes.deadline = '20260630'
    store.add(taxes.key, [BANK.id])
    templates = prj.TemplateStore(str(tmp_path))
    assert templates.add_template(taxes, 'Tax return')
    again = prj.TemplateStore(str(tmp_path)).get('TAXRETURN')
    assert again.members == []
    assert (again.period_from, again.period_to, again.deadline) == ('', '', '')
    assert texts(again) == texts(taxes)


# Names

def test_a_rename_is_followed_in_every_project(store):
    store.create('One', members=[CAR.id, BANK.id])
    store.create('Two', members=[BANK.id, 'new.pdf'])
    assert store.rename_document(BANK.id, 'new.pdf') == 2
    assert store.get('ONE').members == [CAR.id, 'new.pdf']
    assert store.get('TWO').members == ['new.pdf']


def test_a_deleted_document_leaves_its_projects(store):
    project = store.create('One', members=[CAR.id, BANK.id])
    assert store.forget_documents([BANK.id, 'unknown.pdf']) == 1
    assert project.members == [CAR.id]


def test_a_document_that_went_away_outside_miaz_is_kept_as_lost(store):
    project = store.create('P', members=['gone.pdf', BANK.id])
    store.load()
    assert store.get('P').lost(DOCS) == ['gone.pdf']
    assert project.members == ['gone.pdf', BANK.id]


def test_a_lost_document_is_found_or_forgotten(store):
    project = store.create('P', members=['gone.pdf', 'away.pdf'])
    assert store.replace_member('P', 'gone.pdf', BANK.id)
    assert store.replace_member('P', 'away.pdf', None)
    assert project.members == [BANK.id]
    assert not store.replace_member('P', 'gone.pdf', None)


def test_renames_made_meanwhile_are_followed_once(store, conf):
    journal = RenameJournal(str(conf))
    store.create('P', members=[BANK.id, CAR.id])
    (conf.parent / CAR.id).write_text('')
    journal.append(BANK.id, 'new.pdf')
    # A document has the old name again: the entry is about another one.
    journal.append(CAR.id, 'other.pdf')
    assert prj.follow_renames(store, journal) == 1
    assert store.get('P').members == ['new.pdf', CAR.id]
    assert prj.follow_renames(store, journal) == 0


def test_find_prefers_the_exact_key(store):
    store.create('Car')
    store.create('Car loan')
    assert [found.key for found in store.find('car')] == ['CAR']
    assert [found.key for found in store.find('loan')] == ['CARLOAN']
    assert len(store.find('ca')) == 2
    assert store.find('') == []


# Migration

@pytest.fixture
def old_files(conf):
    plugin = conf / 'plugins' / 'MiAZProjectMgt' / 'conf'
    plugin.mkdir(parents=True)
    (plugin / 'projects-used.json').write_text(
        json.dumps({'HOUSE': 'The house', 'EMPTY': 'Empty', 'a/b': 'Slash'}))
    (plugin / 'projects-available.json').write_text(
        json.dumps({'HOUSE': 'The house', 'OLD': 'Old one'}))
    (conf / 'projects.json').write_text(json.dumps(
        {'HOUSE': [BANK.id], 'GHOST': [CAR.id], 'None': [JOB.id]}))
    return conf


def snapshot(path):
    return {str(found): found.read_text() for found in path.rglob('*.json')
            if 'projects/' not in str(found).replace('/plugins/', '')}


def test_the_plugin_files_become_projects(old_files):
    before = snapshot(old_files)
    assert prj.migrate_projects(str(old_files)) == 5
    store = prj.ProjectStore(str(old_files.parent), str(old_files))
    assert store.get('HOUSE').title == 'The house'
    assert store.get('HOUSE').members == [BANK.id]
    assert store.get('GHOST').title == 'GHOST'
    assert store.get('a/b').title == 'Slash'
    assert store.get('OLD').status == prj.ARCHIVED
    assert store.get('EMPTY').status == prj.OPEN
    assert store.get('None') is None
    assert snapshot(old_files) == before


def test_migration_runs_once(old_files):
    prj.migrate_projects(str(old_files))
    store = prj.ProjectStore(str(old_files.parent), str(old_files))
    store.delete('HOUSE')
    assert prj.migrate_projects(str(old_files)) == 0
    store.load()
    assert store.get('HOUSE') is None


def test_a_failed_migration_leaves_nothing_and_tries_again(old_files, monkeypatch):
    real, calls = prj.atomic_json_save, []

    def failing(path, data):
        calls.append(path)
        if len(calls) == 3:
            raise OSError('disk full')
        real(path, data)

    monkeypatch.setattr(prj, 'atomic_json_save', failing)
    assert prj.migrate_projects(str(old_files)) == 0
    assert not (old_files / 'projects').exists()
    assert not (old_files / 'projects.new').exists()
    monkeypatch.setattr(prj, 'atomic_json_save', real)
    assert prj.migrate_projects(str(old_files)) == 5


def test_nothing_to_migrate_makes_no_projects(conf):
    assert prj.migrate_projects(str(conf)) == 0
    assert prj.ProjectStore(str(conf.parent), str(conf)).all() == []


# The package

@pytest.fixture
def package(store, conf, taxes):
    for item in (BANK, JOB):
        (conf.parent / item.id).write_text(item.id)
    taxes.title = 'Taxes <2025>'
    return taxes, str(conf.parent)


def test_a_zip_holds_the_documents_and_an_index(package, tmp_path):
    project, docs = package
    target = str(tmp_path / 'out.zip')
    assert projectexport.export_project(
        project, [BANK, JOB, CAR], docs, target) == [CAR.id]
    with zipfile.ZipFile(target) as found:
        names = found.namelist()
        page = found.read('index.html').decode()
        rows = list(csv.reader(found.read('index.csv').decode().splitlines()))
    assert len(names) == 4
    assert '2025-03-10 - ES - FIN - BANK - CERT - interest - ANNA.pdf' in names
    assert 'Taxes &lt;2025&gt;' in page
    assert 'tyres' not in page
    assert [row[5] for row in rows[1:]] == names[:2]
    # The tasks are for the user only.
    assert 'Payslips' not in page
    assert sorted(os.listdir(tmp_path)) == ['out.zip', 'repo']


def test_a_folder_must_be_a_new_one(package, tmp_path):
    project, docs = package
    target = tmp_path / 'out'
    assert projectexport.export_project(project, [BANK], docs, str(target),
                                        readable=False) == []
    assert (target / BANK.id).read_text() == BANK.id
    with pytest.raises(FileExistsError):
        projectexport.export_project(project, [BANK], docs, str(target))


def test_two_documents_never_share_a_name():
    twin = SimpleNamespace(**dict(vars(BANK), id='other.pdf'))
    names = [name for _item, name in projectexport.package_names([BANK, twin])]
    assert len(set(names)) == 2


# The deadline

def test_a_deadline_counts_until_the_project_is_over(taxes):
    assert taxes.due == ''
    taxes.deadline = '20260231'  # no such day
    assert taxes.due == ''
    taxes.deadline = '20260630'
    assert taxes.due == '20260630'
    taxes.status = prj.DONE
    assert taxes.due == ''


# Categories

def test_a_category_is_a_name_on_its_projects(store, conf):
    store.create('Dentist', category='Health')
    store.create('Taxes 2024', category='Taxes')
    store.create('Taxes 2025', category='Taxes')
    store.create('Cooking')
    again = prj.ProjectStore(str(conf.parent), str(conf))
    assert again.categories() == ['Health', 'Taxes']
    assert [found.key for found in again.in_category('Taxes')] == ['TAXES2024', 'TAXES2025']
    # The last project takes it along.
    again.delete('DENTIST')
    assert again.categories() == ['Taxes']


def test_a_typed_category_is_the_one_there_is(store):
    store.create('Dentist', category='Health')
    assert store.spell_category('  health ') == 'Health'
    assert store.spell_category('My   car') == 'My car'
    assert store.spell_category(None) == ''


def test_renaming_a_category_changes_every_project(store):
    for title, category in (('A', 'Health'), ('B', 'Health'), ('C', 'Taxes')):
        store.create(title, category=category)
    assert store.rename_category('Health', 'health')
    assert store.categories() == ['health', 'Taxes']
    assert store.rename_category('health', 'TAXES')
    assert store.categories() == ['Taxes']
    assert not store.rename_category('Taxes', ' ')
    assert not store.rename_category('', 'Other')
    assert not store.rename_category('Gone', 'Other')


def test_a_copy_and_a_template_keep_the_category(tmp_path, store, taxes):
    taxes.category = 'Taxes'
    assert prj.new_from(taxes, 'N', 'N', 12).category == 'Taxes'
    templates = prj.TemplateStore(str(tmp_path))
    templates.add_template(taxes, 'T')
    assert templates.get('T').category == 'Taxes'


# Managing templates and categories

def test_saving_a_template_again_replaces_it(tmp_path, store, taxes):
    templates = prj.TemplateStore(str(tmp_path))
    templates.add_template(taxes, 'Tax return')
    taxes.notes = 'Changed'
    assert templates.add_template(taxes, ' tax  RETURN')
    again = prj.TemplateStore(str(tmp_path))
    assert [(one.key, one.title, one.notes) for one in again.all()] == [
        ('TAXRETURN', 'tax RETURN', 'Changed')]


def test_a_template_is_renamed_unless_the_name_is_taken(tmp_path, store, taxes):
    templates = prj.TemplateStore(str(tmp_path))
    templates.add_template(taxes, 'Tax return')
    templates.add_template(taxes, 'Car')
    assert not templates.rename('CAR', 'tax return')
    assert not templates.rename('CAR', '  ')
    assert not templates.rename('NONE', 'Van')
    assert templates.rename('CAR', 'CAR')
    assert templates.rename('CAR', 'Vehicle')
    again = prj.TemplateStore(str(tmp_path))
    assert [one.title for one in again.all()] == ['Tax return', 'Vehicle']


def test_a_deleted_template_comes_back(tmp_path, store, taxes):
    templates = prj.TemplateStore(str(tmp_path))
    templates.add_template(taxes, 'Car')
    template = templates.get('CAR')
    assert templates.delete('CAR')
    assert prj.TemplateStore(str(tmp_path)).all() == []
    assert templates.save(template)
    assert [one.title for one in prj.TemplateStore(str(tmp_path)).all()] == ['Car']


def test_a_removed_category_leaves_its_projects(store):
    store.create('Dentist', category='Health')
    store.create('Braces', category='Health')
    store.create('Return', category='Taxes')
    keys = store.remove_category('Health')
    assert sorted(keys) == ['BRACES', 'DENTIST']
    assert store.categories() == ['Taxes']
    store.get('BRACES').category = 'Teeth'
    assert store.put_in_category('Health', keys)
    assert [store.get(key).category for key in ('DENTIST', 'BRACES')] == ['Health', 'Teeth']
    assert store.remove_category('') == []


def test_choosing_the_projects_of_a_category(store):
    store.create('Dentist', category='Health')
    store.create('Braces', category='Health')
    store.create('Return', category='Taxes')
    store.create('Cooking')
    before = store.revision
    assert store.choose_category('health', {'RETURN', 'COOKING'},
                                 leaving={'BRACES'})
    assert store.revision == before + 1
    assert {key: store.get(key).category for key in store.keys()} == {
        'DENTIST': 'Health', 'BRACES': '', 'RETURN': 'Health', 'COOKING': 'Health'}
    assert not store.choose_category('  ', {'BRACES'})
    # Only the ones in the category can leave it.
    store.create('Boat', category='Fun')
    assert store.choose_category('Health', set(), leaving={'BOAT'})
    assert store.get('BOAT').category == 'Fun'


# A document on a task

def test_a_document_is_linked_to_one_task(store, conf):
    project = store.create('Taxes')
    one, two = project.add_task('Bank').id, project.add_task('Job').id
    assert store.link('TAXES', one, BANK.id)
    assert (project.members, project.tasks_done) == ([BANK.id], 1)
    # On another task it leaves the first, which is open again.
    assert store.link('TAXES', two, BANK.id)
    assert [(t.document, t.done) for t in project.tasks] == [('', False), (BANK.id, True)]
    # Another document for the same task: the old one stays in the project.
    assert store.link('TAXES', two, JOB.id)
    assert project.members == [BANK.id, JOB.id]
    assert project.task_of(BANK.id) is None
    again = prj.ProjectStore(str(conf.parent), str(conf)).get('TAXES')
    assert [(t.document, t.done) for t in again.tasks] == [('', False), (JOB.id, True)]
    assert store.unlink('TAXES', two)
    assert (project.tasks[1].document, project.tasks[1].done) == ('', False)
    assert project.members == [BANK.id, JOB.id]
    assert not store.unlink('TAXES', two)
    assert not store.link('TAXES', 'gone', BANK.id)
    assert not store.link('GONE', two, BANK.id)


@pytest.mark.parametrize('leave', [
    lambda store: store.remove('TAXES', [BANK.id]),
    lambda store: store.forget_documents([BANK.id]),
    lambda store: store.replace_member('TAXES', BANK.id, None)])
def test_a_document_that_leaves_opens_its_task(store, leave):
    project = store.create('Taxes')
    store.link('TAXES', project.add_task('Bank').id, BANK.id)
    leave(store)
    assert project.members == []
    assert (project.tasks[0].document, project.tasks[0].done) == ('', False)


def test_a_link_follows_the_name_of_its_document(store):
    project = store.create('Taxes')
    one, two = project.add_task('Bank').id, project.add_task('Job').id
    store.link('TAXES', one, BANK.id)
    store.rename_document(BANK.id, CAR.id)
    assert (project.tasks[0].document, project.tasks[0].done) == (CAR.id, True)
    store.replace_member('TAXES', CAR.id, BANK.id)
    assert project.tasks[0].document == BANK.id
    # The new name is on a task already: it is not on two.
    store.link('TAXES', two, JOB.id)
    store.rename_document(BANK.id, JOB.id)
    assert [t.document for t in project.tasks] == ['', JOB.id]
    assert project.members == [JOB.id]


def test_a_copy_has_no_linked_documents(store):
    project = store.create('Taxes')
    store.link('TAXES', project.add_task('Bank').id, BANK.id)
    copy = prj.new_from(project, 'NEXT', 'Next')
    assert [(t.text, t.document, t.done) for t in copy.tasks] == [('Bank', '', False)]


def test_a_file_with_odd_links_is_put_right():
    project = prj.Project.from_dict({'key': 'T', 'members': [], 'tasks': [
        {'id': 'a', 'text': 'A', 'done': True, 'document': BANK.id},
        {'id': 'b', 'text': 'B', 'done': True, 'document': BANK.id}]})
    assert project.members == [BANK.id]
    assert [t.document for t in project.tasks] == [BANK.id, '']


def test_an_expected_document_that_arrived_is_linked():
    project = prj.Project.from_dict({'key': 'T', 'members': [], 'expected': [
        {'id': 'a', 'label': 'Bank', 'state': 'received', 'document': BANK.id}]})
    assert (project.tasks[0].document, project.tasks[0].done) == (BANK.id, True)
