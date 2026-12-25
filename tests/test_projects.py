#!/usr/bin/python3

"""Projects without a display: storage, rules, the checklist, copying, and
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
from MiAZ.backend.query import (DATE_PRESET_LAST_3_MONTHS, DATE_RANGE,
                                DocumentQuery, parse_date)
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
        'expected': [{'id': 'a', 'label': 'A', 'due': '20260101'}]}))
    store.load()
    store.add('X', [BANK.id])
    data = json.loads(path.read_text())
    assert data['colour'] == 'red'
    assert data['expected'][0]['due'] == '20260101'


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


# Rules

def test_a_rule_is_and_inside_a_clause_and_or_between():
    project = prj.Project('P', rule=[
        {'sentby': 'BANK', 'purpose': 'CERT'}, {'group': 'CAR'}])
    assert [item.id for item in project.documents(DOCS)] == [BANK.id, CAR.id]


def test_a_rule_takes_documents_whose_values_are_not_enabled():
    assert prj.Project('P', rule=[{'sentby': 'ACME'}]).includes(JOB)


def test_the_filters_become_the_smallest_clause():
    query = DocumentQuery(sentby='BANK', date_mode=DATE_RANGE,
                          date_since=parse_date('20250101'),
                          date_until=parse_date('20251231'),
                          date_preset='year:2025')
    assert prj.clause_from_query(query) == {
        'sentby': 'BANK', 'date_mode': 'range',
        'date_since': '20250101', 'date_until': '20251231'}


def test_a_relative_date_or_no_filter_is_not_a_rule():
    relative = DocumentQuery(sentby='BANK', date_mode=DATE_RANGE,
                             date_since=parse_date('20250101'),
                             date_preset=DATE_PRESET_LAST_3_MONTHS)
    with pytest.raises(prj.ProjectError) as error:
        prj.clause_from_query(relative)
    assert error.value.reason == prj.ProjectError.RELATIVE_DATE
    with pytest.raises(prj.ProjectError) as error:
        prj.clause_from_query(DocumentQuery())
    assert error.value.reason == prj.ProjectError.EMPTY_RULE


def test_membership_says_why(store):
    project = store.create('P', rule=[{'sentby': 'BANK'}])
    store.add('P', [CAR.id, BANK.id])
    assert project.reasons(BANK) == {prj.BY_RULE, prj.BY_HAND}
    assert project.reasons(CAR) == {prj.BY_HAND}
    assert project.reasons(JOB) == frozenset()


def test_a_rule_member_taken_out_stays_out_until_added_again(store):
    project = store.create('P', rule=[{'sentby': 'BANK'}])
    assert store.remove('P', [BANK, CAR]) == 1
    assert not project.includes(BANK)
    assert project.excluded == [BANK.id]
    store.add('P', [BANK.id])
    assert project.includes(BANK)
    assert project.excluded == []


def test_dropping_a_rule_can_keep_its_documents(store):
    project = store.create('P', rule=[{'sentby': 'BANK'}])
    store.set_rule('P', [], keep=[BANK.id])
    assert project.includes(BANK)
    store.set_rule('P', [{'group': 'CAR'}])
    assert project.reasons(CAR) == {prj.BY_RULE}


# Expected documents

@pytest.fixture
def taxes(store):
    return store.create(
        'Taxes 2025', period_from='20250101', period_to='20251231',
        expected=[prj.Expected('bank', 'Bank', [{'sentby': 'BANK'}]),
                  prj.Expected('car', 'Car', [{'group': 'CAR'}]),
                  prj.Expected('free', 'By hand')])


def test_suggestions_follow_the_rule_and_the_period(taxes):
    # The car invoice is from 2024.
    assert taxes.suggestions(DOCS) == {'bank': BANK.id}


def test_a_linked_document_is_received_and_joins(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    assert taxes.get_expected('bank').state == prj.RECEIVED
    assert taxes.includes(BANK)
    assert taxes.suggestions(DOCS) == {}
    progress = taxes.progress()
    assert (progress.total, progress.received, progress.missing) == (3, 1, 2)


def test_one_document_fills_one_expected(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    store.link(taxes.key, 'free', BANK.id)
    assert taxes.get_expected('bank').state == prj.EXPECTED_OPEN
    assert taxes.filled_by(BANK.id).id == 'free'


def test_taking_the_document_out_makes_it_missing_again(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    store.remove(taxes.key, [BANK])
    assert taxes.get_expected('bank').document == ''
    assert taxes.progress().missing == 3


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


def test_next_years_project_starts_empty_with_the_same_shape(store, taxes):
    taxes.rule = [{'sentby': 'BANK', 'date_mode': 'range',
                   'date_since': '20250101', 'date_until': '20251231'}]
    store.link(taxes.key, 'bank', BANK.id)
    new = prj.new_from(taxes, 'T26', prj.shift_title(taxes.title, 12), 12)
    assert new.title == 'Taxes 2026'
    assert (new.period_from, new.period_to) == ('20260101', '20261231')
    assert new.rule[0]['date_since'] == '20260101'
    assert taxes.rule[0]['date_since'] == '20250101'
    assert new.members == []
    assert [item.state for item in new.expected] == [prj.EXPECTED_OPEN] * 3


def test_documents_of_this_year_can_be_expected_next_year(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    new = prj.new_from(taxes, 'T26', 'T', 12, expect_members=[BANK, JOB])
    # The bank certificate is on the list already.
    assert [item.label for item in new.expected] == [
        'Bank', 'Car', 'By hand', 'withholding']
    assert new.expected[-1].rule == [{'sentby': 'ACME', 'purpose': 'CERT'}]


def test_a_template_keeps_the_shape_only(tmp_path, store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    templates = prj.TemplateStore(str(tmp_path))
    assert templates.add_template(taxes, 'Tax return')
    again = prj.TemplateStore(str(tmp_path)).get('TAXRETURN')
    assert again.members == []
    assert [item.label for item in again.expected] == ['Bank', 'Car', 'By hand']


# Names

def test_a_rename_moves_every_mention(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    store.create('Other', excluded=[BANK.id])
    assert store.rename_document(BANK.id, 'new.pdf') == 2
    assert taxes.members == ['new.pdf']
    assert taxes.get_expected('bank').document == 'new.pdf'
    assert store.get('OTHER').excluded == ['new.pdf']


def test_a_deleted_document_leaves_its_projects(store, taxes):
    store.link(taxes.key, 'bank', BANK.id)
    assert store.forget_documents([BANK.id, 'unknown.pdf']) == 1
    assert taxes.members == []
    assert taxes.get_expected('bank').state == prj.EXPECTED_OPEN


def test_a_document_that_went_away_outside_miaz_is_kept_as_lost(store):
    project = store.create('P', members=['gone.pdf', BANK.id])
    store.load()
    assert store.get('P').lost(DOCS) == ['gone.pdf']
    assert project.members == ['gone.pdf', BANK.id]


def test_a_lost_document_is_found_or_forgotten(store, taxes):
    store.link(taxes.key, 'bank', 'gone.pdf')
    store.link(taxes.key, 'free', 'away.pdf')
    assert store.replace_member(taxes.key, 'gone.pdf', BANK.id)
    assert taxes.get_expected('bank').document == BANK.id
    assert store.replace_member(taxes.key, 'away.pdf', None)
    assert taxes.get_expected('free').state == prj.EXPECTED_OPEN
    assert taxes.members == [BANK.id]
    assert not store.replace_member(taxes.key, 'gone.pdf', None)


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
    taxes.expected[1].state = prj.NOT_NEEDED
    taxes.expected[1].reason = 'sold it'
    store.link(taxes.key, 'bank', BANK.id)
    return taxes, str(conf.parent)


def test_a_zip_holds_the_documents_and_what_is_missing(package, tmp_path):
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
    assert rows[1][5:] == ['Bank', names[0], 'Included']
    assert [row[5:] for row in rows[3:]] == [
        ['By hand', '', 'Missing'], ['Car', '', 'Not needed: sold it']]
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


# Dates to meet, and projects that come back

def test_the_dates_still_to_meet_come_nearest_first(taxes):
    taxes.deadline = '20260630'
    taxes.get_expected('bank').due = '20260301'
    taxes.get_expected('car').due = '20260201'
    taxes.get_expected('free').due = '20260231'  # no such day
    taxes.get_expected('car').state = prj.RECEIVED
    assert [(value, item and item.id) for value, item in taxes.due_dates()] == [
        ('20260301', 'bank'), ('20260630', None)]
    taxes.status = prj.DONE
    assert taxes.due_dates() == []


def test_a_document_says_what_it_may_be(store, taxes):
    assert [item.id for item in taxes.fits(BANK)] == ['bank']
    # Dated outside the period.
    assert taxes.fits(CAR) == []
    store.link(taxes.key, 'bank', BANK.id)
    assert taxes.fits(BANK) == []


def test_due_and_repeat_are_kept_and_copied(store, conf, taxes):
    taxes.get_expected('bank').due = '20260301'
    taxes.repeat, taxes.successor = 12, 'OTHER'
    store.save(taxes)
    again = prj.Project.from_dict(taxes.to_dict())
    assert (again.repeat, again.successor) == (12, 'OTHER')
    assert again.get_expected('bank').due == '20260301'
    new = prj.new_from(taxes, 'T26', 'T', 12)
    assert (new.repeat, new.successor) == (12, '')
    assert new.get_expected('bank').due == '20270301'


@pytest.mark.parametrize('value', [None, 'yearly', -1, 1.5])
def test_a_repeat_that_makes_no_sense_is_never(taxes, value):
    assert prj.Project.from_dict({**taxes.to_dict(), 'repeat': value}).repeat == 0


def test_the_next_one_is_due_once_the_project_is_over(store, taxes):
    taxes.status = prj.DONE
    assert not store.next_is_due(taxes)
    taxes.repeat = 12
    assert store.next_is_due(taxes)
    new = store.create('Taxes 2026')
    taxes.successor = new.key
    assert not store.next_is_due(taxes)
    store.delete(new.key)
    assert store.next_is_due(taxes)
    taxes.status = prj.OPEN
    assert not store.next_is_due(taxes)


# Starting from a document

CAR_TAX = doc('20260320-DE-INS-GENERALI-TXI-260K988209984 KFZV TRST1724 2025-ANNA.pdf')


def test_a_document_becomes_a_clause_of_sender_and_purpose():
    clause = prj.clause_like(CAR_TAX)
    assert clause == {'sentby': 'GENERALI', 'purpose': 'TXI'}
    assert prj.rule_matches([clause], CAR_TAX)
    assert not prj.rule_matches([clause], BANK)


def test_the_rule_takes_the_dates_of_the_project():
    project = prj.Project('T', period_from='20260101')
    assert prj.clause_like(CAR_TAX, project) == {
        'sentby': 'GENERALI', 'purpose': 'TXI', 'date_mode': DATE_RANGE,
        'date_since': '20260101'}


def test_a_document_without_fields_makes_an_empty_clause():
    empty = SimpleNamespace(sentby_id='', purpose='', subtitle='')
    assert prj.clause_like(empty) == {}
    assert prj.concept_words(empty) == []
    assert prj.label_like(empty) == ''


def test_the_words_of_a_concept_each_find_the_document():
    words = prj.concept_words(CAR_TAX)
    assert words == ['260K988209984', 'KFZV', 'TRST1724', '2025']
    for word in words:
        assert prj.rule_matches([{'concept': word}], CAR_TAX)


def test_an_expected_document_forgets_the_date_of_the_old_one():
    assert prj.concept_words(CAR_TAX, dated=False) == ['260K988209984', 'KFZV', 'TRST1724']
    assert prj.label_like(CAR_TAX) == '260K988209984 KFZV TRST1724'
    dated = SimpleNamespace(subtitle='Rent_2025_20250131_12345678 rent')
    assert prj.concept_words(dated, dated=False) == ['Rent', '12345678']


def test_a_concept_that_is_only_a_year_still_has_a_label():
    assert prj.label_like(SimpleNamespace(subtitle='2025')) == '2025'
