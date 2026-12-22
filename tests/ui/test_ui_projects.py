#!/usr/bin/python3

"""
Projects in the window: the page, the sidebar filter, the menu entries, the
rename dialog tab, and working on a project.
"""

import json
import os

import pytest
from gi.repository import GLib

from conftest import ALPHA_DOCS, UNKNOWN_DOC

FIRST, SECOND, THIRD = ALPHA_DOCS


def sender(name):
    return name.split('-')[3]


@pytest.fixture
def projects(clean_view):
    service = clean_view.service('projects')

    def clear():
        if service.active_key is not None:
            service.stop_working()
        service.dropdown.set_selected(0)
        for key in service.store.keys():
            service.store.delete(key)
        for key in service.templates.keys():
            service.templates.delete(key)
        clean_view.pump(0.2)
    clear()
    yield service
    clear()
    clean_view.workspace.show_stack_page('workspace-default')
    clean_view.pump(0.2)


@pytest.fixture
def page(projects, clean_view):
    projects.show_page()
    clean_view.pump(0.3)
    return projects.page


def act(page, name, value=None):
    page.view.actions.activate_action(
        name, GLib.Variant('s', value) if value is not None else None)


def titles(listbox):
    found, position = [], 0
    while (row := listbox.get_row_at_index(position)) is not None:
        found.append(row.get_title())
        position += 1
    return found


# The filter

def test_the_filter_shows_the_whole_project(projects, clean_view):
    projects.store.create('House', members=[UNKNOWN_DOC, FIRST])
    projects.show_documents_of('HOUSE')
    clean_view.pump(0.4)
    assert set(clean_view.displayed()) == {UNKNOWN_DOC, FIRST}
    projects._select_in_dropdown('None')
    clean_view.pump(0.4)
    assert set(clean_view.displayed()) == {SECOND, THIRD}


def test_clearing_the_filters_clears_the_project(projects, clean_view):
    projects.store.create('House', members=[FIRST])
    projects.show_documents_of('HOUSE')
    clean_view.pump(0.3)
    assert any('House' in label for label in clean_view.workspace.active_filter_labels())
    clean_view.workspace.clear_filters()
    clean_view.pump(0.3)
    assert set(clean_view.displayed()) == set(ALPHA_DOCS)


def test_an_archived_project_leaves_the_filter(projects, clean_view):
    project = projects.store.create('House', members=[FIRST])
    project.status = 'archived'
    projects.store.save(project)
    model = projects.dropdown.get_model()
    assert [model.get_item(i).id for i in range(model.get_n_items())] == ['Any', 'None']
    projects.show_documents_of('HOUSE')
    clean_view.pump(0.3)
    assert clean_view.displayed() == [FIRST]


# The selection

def open_ticks(projects, clean_view, *documents):
    clean_view.pump(0.5)
    clean_view.select_documents(*documents)
    projects.choose_for_selection()
    clean_view.pump(0.3)
    return clean_view.widget('projects-assign-dialog'), clean_view.widget('projects-assign-ticks')


def test_ticking_a_project_keeps_the_others(projects, clean_view):
    projects.store.create('House', members=[FIRST])
    projects.store.create('Taxes', members=[SECOND])
    dialog, ticks = open_ticks(projects, clean_view, FIRST, SECOND)
    assert ticks.checks['HOUSE'].get_inconsistent()
    ticks.checks['TAXES'].set_active(False)
    ticks.checks['TAXES'].set_active(True)
    dialog.emit('response', 'apply')
    clean_view.pump(0.2)
    assert projects.get('HOUSE').members == [FIRST]
    assert set(projects.get('TAXES').members) == {FIRST, SECOND}


def test_a_project_is_created_while_ticking(projects, clean_view):
    dialog, ticks = open_ticks(projects, clean_view, FIRST)
    assert ticks.empty.get_visible()
    ticks.entry.set_text('School year')
    ticks.entry.emit('apply')
    dialog.emit('response', 'apply')
    clean_view.pump(0.2)
    assert projects.get('SCHOOLYEAR').members == [FIRST]


def test_removing_from_all_projects_asks_first(projects, clean_view):
    projects.store.create('House', members=[FIRST])
    clean_view.pump(0.5)
    clean_view.select_documents(FIRST)
    projects.remove_selection()
    clean_view.pump(0.2)
    dialog = clean_view.widget('projects-unassign-dialog')
    assert 'House' in dialog.get_body()
    dialog.emit('response', 'cancel')
    assert projects.get('HOUSE').members == [FIRST]
    projects.remove_selection()
    clean_view.widget('projects-unassign-dialog').emit('response', 'apply')
    clean_view.pump(0.2)
    assert projects.get('HOUSE').members == []


# The page

def test_the_page_starts_with_an_invitation(page, clean_view):
    assert page.stack.get_visible_child_name() == 'empty'
    page._on_new()
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-new-dialog')
    assert not dialog.get_response_enabled('apply')
    dialog.form.row_title.set_text('Taxes 2025')
    dialog.form.row_deadline.entry.set_text('2026')
    assert not dialog.get_response_enabled('apply')
    dialog.form.row_deadline.entry.set_text('20260630')
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert page.stack.get_visible_child_name() == 'projects'
    assert page.get_key() == 'TAXES2025'
    assert page.view.window_title.get_title() == 'Taxes 2025'
    assert '30/06/2026' in page.view.window_title.get_subtitle()


def test_the_list_puts_the_nearest_deadline_first(page, projects, clean_view):
    projects.store.create('Aunt', deadline='')
    projects.store.create('Late', deadline='20200101')
    projects.store.create('Soon', deadline='20990101')
    shelved = projects.store.create('Shelved')
    shelved.status = 'archived'
    projects.store.save(shelved)
    clean_view.pump(0.2)
    assert titles(page.listbox) == ['Late', 'Soon', 'Aunt']
    page.toggle_archived.set_active(True)
    assert titles(page.listbox)[-1] == 'Shelved'
    page.toggle_archived.set_active(False)


def test_a_rule_says_who_joins_before_it_is_saved(page, projects, clean_view):
    projects.store.create('Bank')
    page.select('BANK')
    act(page, 'add-rule')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-rule-dialog')
    assert not dialog.get_response_enabled('apply')
    dialog.form.set({'sentby': sender(FIRST)})
    expected = [name for name in ALPHA_DOCS if sender(name) == sender(FIRST)]
    assert dialog.label.get_text().startswith(f'{len(expected)} document')
    dialog._respond('apply')
    clean_view.pump(0.3)
    project = projects.get('BANK')
    assert project.rule == [{'sentby': sender(FIRST)}]
    assert {item.id for item in projects.documents(project)} == set(expected)
    # Documents by rule are not written down as members.
    assert project.members == []


def test_the_sidebar_filters_become_the_rule(page, projects, clean_view):
    projects.store.create('Bank')
    clean_view.select_dropdown_value('SentBy', sender(FIRST))
    page.select('BANK')
    act(page, 'add-rule')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-rule-dialog')
    assert dialog.form.get() == {'sentby': sender(FIRST)}
    dialog._respond('cancel')


def test_removing_a_rule_can_keep_its_documents(page, projects, clean_view):
    projects.store.create('Bank', rule=[{'sentby': sender(FIRST)}])
    page.select('BANK')
    act(page, 'rule-remove', '0')
    clean_view.pump(0.2)
    clean_view.widget('project-remove-rule-dialog').emit('response', 'keep')
    clean_view.pump(0.2)
    project = projects.get('BANK')
    assert project.rule == []
    assert FIRST in project.members


def test_a_document_taken_out_of_a_rule_stays_out(page, projects, clean_view):
    projects.store.create('Bank', rule=[{'sentby': sender(FIRST)}])
    page.select('BANK')
    act(page, 'doc-remove', FIRST)
    clean_view.pump(0.2)
    assert FIRST not in {item.id for item in projects.documents(projects.get('BANK'))}
    act(page, 'doc-keep', FIRST)
    assert projects.get('BANK').members == [FIRST]


def test_the_checklist_from_missing_to_received(page, projects, clean_view):
    projects.store.create('Taxes')
    page.select('TAXES')
    act(page, 'add-expected')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-expected-dialog')
    dialog.row.set_text('Bank certificate')
    dialog.form.set({'sentby': sender(FIRST)})
    dialog._respond('apply')
    clean_view.pump(0.3)
    project = projects.get('TAXES')
    expected = project.expected[0]
    assert '0 of 1' in page.view.expected_group.description.get_label()
    assert 'Suggested' in page.view.expected_list.get_row_at_index(0).get_subtitle()
    act(page, 'expected-accept', expected.id)
    clean_view.pump(0.2)
    assert expected.state == 'received'
    assert expected.document in project.members
    assert page.view.progress.get_fraction() == 1.0
    act(page, 'expected-not-needed', expected.id)
    clean_view.pump(0.2)
    dialog = clean_view.widget('project-not-needed-dialog')
    dialog.entry.set_text('account closed')
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert 'account closed' in page.view.expected_list.get_row_at_index(0).get_subtitle()
    act(page, 'expected-delete', expected.id)
    assert project.expected == []


def test_a_lost_document_is_shown_and_found(page, projects, clean_view):
    gone = FIRST.replace('-INV-', '-INV-old_')
    projects.store.create('House', members=[gone])
    page.select('HOUSE')
    assert titles(page.view.documents_list) == [gone]
    act(page, 'lost-find', gone)
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-document-dialog')
    assert dialog.picker.get_document() == FIRST
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert projects.get('HOUSE').members == [FIRST]


def test_next_year_is_a_copy_without_documents(page, projects, clean_view):
    projects.store.create('Taxes 2025', deadline='20260630', members=[FIRST])
    page.select('TAXES2025')
    act(page, 'copy')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-copy-dialog')
    assert dialog.rows[0].get_text() == 'Taxes 2026'
    dialog._respond('apply')
    clean_view.pump(0.3)
    copy = projects.get('TAXES2026')
    assert page.get_key() == 'TAXES2026'
    assert (copy.deadline, copy.members) == ('20270630', [])
    assert len(copy.expected) == 1


def test_a_template_starts_a_new_project(page, projects, clean_view):
    projects.store.create('Car', rule=[{'group': 'CAR'}])
    page.select('CAR')
    act(page, 'template')
    clean_view.pump(0.2)
    dialog = clean_view.widget('project-template-dialog')
    dialog.entry.set_text('A vehicle')
    dialog._respond('apply')
    page._on_new()
    clean_view.pump(0.2)
    dialog = clean_view.widget('project-new-dialog')
    dialog.form.row_title.set_text('Van')
    dialog.form.row_start.set_selected(1)
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert projects.get('VAN').rule == [{'group': 'CAR'}]


def test_deleting_a_project_leaves_the_documents(page, projects, clean_view):
    projects.store.create('House', members=[FIRST])
    page.select('HOUSE')
    act(page, 'delete')
    clean_view.pump(0.2)
    clean_view.widget('project-delete-dialog').emit('response', 'apply')
    clean_view.pump(0.2)
    assert projects.get('HOUSE') is None
    assert os.path.exists(os.path.join(clean_view.service('repo').docs, FIRST))


def test_the_status_is_changed_on_the_page(page, projects, clean_view):
    projects.store.create('House')
    page.select('HOUSE')
    page.view.status.set_selected(2)
    clean_view.pump(0.2)
    assert projects.get('HOUSE').status == 'done'
    assert 'Done' in page.listbox.get_row_at_index(0).get_subtitle()


def test_the_page_fits_a_phone(page, projects, clean_view):
    from gi.repository import Gtk
    projects.store.create('A project with quite a long title 2025')
    clean_view.pump(0.3)
    assert page.measure(Gtk.Orientation.HORIZONTAL, -1).minimum <= 360


# Working on a project

def test_documents_added_while_working_join(projects, clean_view, tmp_path):
    projects.store.create('House', expected=[])
    projects.work_on('HOUSE')
    clean_view.pump(0.3)
    banner = clean_view.widget('workspace-project-banner')
    assert banner.get_revealed()
    source = tmp_path / '20250505-ES-FIN-BANKX-INV-newone-JOHNDOE.pdf'
    source.write_text('x')
    docs = clean_view.service('repo').docs
    try:
        clean_view.service('importdoc').import_paths([str(source)])
        clean_view.wait_until(lambda: projects.get('HOUSE').members)
        name = projects.get('HOUSE').members[0]
        assert os.path.exists(os.path.join(docs, name))
        projects.stop_working()
        assert not banner.get_revealed()
    finally:
        for name in set(os.listdir(docs)) - {*ALPHA_DOCS, UNKNOWN_DOC, '.conf'}:
            clean_view.service('util').filename_delete(
                {os.path.join(docs, name)}, permanent=True)
        clean_view.pump(1.0)
    # Deleting it took it out again.
    assert projects.get('HOUSE').members == []


# Renaming

def test_a_rename_is_followed_on_disk(projects, clean_view):
    projects.store.create('House', members=[FIRST])
    util, docs = clean_view.service('util'), clean_view.service('repo').docs
    source = os.path.join(docs, FIRST)
    renamed = FIRST.replace('-JOHNDOE', '_two-JOHNDOE')
    target = os.path.join(docs, renamed)
    assert util.filename_rename(source, target, upper=False)
    clean_view.pump(0.5)
    try:
        with open(os.path.join(docs, '.conf', 'projects', 'HOUSE.json'),
                  encoding='utf-8') as handler:
            assert json.load(handler)['members'] == [renamed]
    finally:
        util.filename_rename(target, source, upper=False)
        clean_view.pump(0.5)
    assert projects.get('HOUSE').members == [FIRST]


def test_the_rename_tab_ticks_and_fills(projects, clean_view):
    from MiAZ.backend.projects import Expected
    from MiAZ.frontend.desktop.widgets.projectticks import MiAZProjectTab
    projects.store.create('Taxes', expected=[Expected('bank', 'Bank')])
    projects.store.create('Rule', rule=[{'sentby': sender(FIRST)}])
    names = [tab['name'] for tab in
             clean_view.service('document-tabs').get_registrations()]
    assert 'projects' in names
    tab = MiAZProjectTab(projects)
    tab.set_document(FIRST)
    assert tab.checks['RULE'].get_active()
    assert tab.apply(FIRST, FIRST) is False
    tab.checks['TAXES'].set_active(True)
    tab._fills['TAXES'][0].set_selected(1)
    assert projects.get('TAXES').members == []
    assert tab.apply(FIRST, FIRST) is True
    assert projects.get('TAXES').get_expected('bank').document == FIRST


# Exporting

def test_the_package_is_written(projects, clean_view, tmp_path):
    from MiAZ.frontend.desktop.widgets import projectdialogs
    project = projects.store.create('House', members=[FIRST])
    target = tmp_path / 'house'
    dialog = projectdialogs.run_export(projects, project, str(target), True, True)
    assert dialog is not None
    clean_view.wait_until(lambda: os.path.exists(f'{target}.zip'))
    clean_view.pump(0.5)
    dialog.force_close()
    clean_view.pump(0.3)
