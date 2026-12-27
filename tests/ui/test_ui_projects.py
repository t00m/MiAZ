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
    # The cleanup deletes templates behind the page's back.
    projects.page.refresh()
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


@pytest.fixture
def by_deadline(page):
    page.actions.change_action_state('sort', GLib.Variant('s', 'deadline'))
    yield page
    page.actions.change_action_state('sort', GLib.Variant('s', 'name'))


def test_the_list_is_by_name_until_told_otherwise(page, projects, clean_view):
    projects.store.create('Taxes 2026', category='Taxes', deadline='20200101')
    done = projects.store.create('taxes 2025', category='Taxes')
    done.status = 'done'
    projects.store.save(done)
    projects.store.create('Taxes 2024', category='Taxes')
    projects.store.create('Álbum')
    projects.store.create('Boat')
    clean_view.pump(0.2)
    assert listed(page) == ['TAXES', 'Taxes 2024', 'taxes 2025', 'Taxes 2026',
                            'NONE', 'Álbum', 'Boat']
    page.select('BOAT')
    try:
        page.actions.change_action_state('sort', GLib.Variant('s', 'deadline'))
        assert listed(page)[:4] == ['TAXES', 'Taxes 2026', 'Taxes 2024',
                                    'taxes 2025']
        assert page.get_key() == 'BOAT'
        assert page._read_order() == 'deadline'
    finally:
        page.actions.change_action_state('sort', GLib.Variant('s', 'name'))
    assert page._read_order() == 'name'


def test_the_nearest_deadline_goes_first(by_deadline, page, projects, clean_view):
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


def add_task(page, text):
    page.view.task_entry.set_text(text)
    page.view.task_entry.emit('apply')


def task_titles(page):
    return titles(page.view.tasks_list)[:-1]


def test_tasks_are_written_ticked_and_moved(page, projects, clean_view):
    project = projects.store.create('Taxes')
    page.select('TAXES')
    assert task_titles(page) == []
    for text in ('Bank & car', '  ', 'Payslips', 'Rent'):
        add_task(page, text)
    clean_view.pump(0.2)
    assert task_titles(page) == ['Bank &amp; car', 'Payslips', 'Rent']
    assert page.view.task_entry.get_text() in ('', '  ')
    bank, payslips, _rent = (task.id for task in project.tasks)
    check = page.view.checks[payslips]
    check.set_active(True)
    clean_view.pump(0.2)
    assert [task.done for task in project.tasks] == [False, True, False]
    # The row is the same one, so the keyboard stays on it.
    assert page.view.checks[payslips] is check
    assert '1 of 3' in page.view.tasks_group.description.get_label()
    assert '2 tasks left' in page.listbox.get_row_at_index(0).get_subtitle()
    act(page, 'task-down', bank)
    assert task_titles(page) == ['Payslips', 'Bank &amp; car', 'Rent']
    assert page.view.checks[payslips].get_active()
    act(page, 'task-up', bank)
    assert [task.id for task in project.tasks][0] == bank
    page.view.checks[payslips].set_active(False)
    assert project.tasks_done == 0


def test_a_task_is_edited_and_deleted_with_undo(page, projects, clean_view, toasts):
    project = projects.store.create('Taxes')
    page.select('TAXES')
    for text in ('One', 'Two', 'Three'):
        add_task(page, text)
    two = project.tasks[1].id
    act(page, 'task-edit', two)
    clean_view.pump(0.2)
    dialog = clean_view.widget('project-task-dialog')
    dialog.entry.set_text(' ')
    assert not dialog.get_response_enabled('apply')
    dialog.entry.set_text('Second')
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert task_titles(page) == ['One', 'Second', 'Three']
    act(page, 'task-delete', two)
    assert task_titles(page) == ['One', 'Three']
    toasts[-1][1]()
    assert task_titles(page) == ['One', 'Second', 'Three']


def test_what_is_typed_stays_while_the_page_changes(page, projects, clean_view):
    projects.store.create('Taxes')
    projects.store.create('House')
    page.select('TAXES')
    page.view.task_entry.set_text('half a ta')
    projects.store.add('TAXES', [FIRST])
    clean_view.pump(0.2)
    assert page.view.task_entry.get_text() == 'half a ta'
    # It was meant for that project and no other.
    page.select('HOUSE')
    assert page.view.task_entry.get_text() == ''


def test_a_document_is_taken_out_with_undo(page, projects, clean_view, toasts):
    projects.store.create('House', members=[FIRST])
    page.select('HOUSE')
    act(page, 'doc-remove', FIRST)
    assert projects.get('HOUSE').members == []
    toasts[-1][1]()
    assert projects.get('HOUSE').members == [FIRST]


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
    project = projects.store.create('Taxes 2025', deadline='20260630',
                                    notes='Ask Anna', members=[FIRST])
    project.add_task('Certificate 2025').done = True
    projects.store.save(project)
    page.select('TAXES2025')
    act(page, 'copy')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-copy-dialog')
    title, later = dialog.rows
    assert title.get_text() == 'Taxes 2026'
    later.set_active(False)
    assert title.get_text() == 'Taxes 2025'
    later.set_active(True)
    dialog._respond('apply')
    clean_view.pump(0.3)
    copy = projects.get('TAXES2026')
    assert page.get_key() == 'TAXES2026'
    assert (copy.deadline, copy.members, copy.notes) == ('20270630', [], 'Ask Anna')
    assert [(task.text, task.done) for task in copy.tasks] == [
        ('Certificate 2026', False)]


def test_a_template_starts_a_new_project(page, projects, clean_view):
    project = projects.store.create('Car', deadline='20260630', notes='Papers')
    project.add_task('Insurance')
    projects.store.save(project)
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
    van = projects.get('VAN')
    assert [task.text for task in van.tasks] == ['Insurance']
    assert (van.notes, van.deadline) == ('Papers', '')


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
    projects.store.create('House')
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


def test_the_ticks_are_grouped_and_can_be_searched(projects, clean_view):
    projects.store.create('Ortodoncia Tirso', category='Health')
    projects.store.create('AOK', category='Health')
    projects.store.create('Clínico & más', category='Health')
    projects.store.create('Enpal.de', category='Housing')
    projects.store.create('Trip')
    dialog, ticks = open_ticks(projects, clean_view, FIRST)

    def shown():
        found, position = [], 0
        while (row := ticks.listbox.get_row_at_index(position)) is not None:
            if row.get_child_visible():
                if row.get_header() is not None:
                    found.append(row.get_header().get_text().upper())
                found.append(row.get_title())
            position += 1
        return found

    def search(text):
        ticks.search.set_text(text)
        clean_view.pump(0.4)
        return shown()
    assert shown() == ['HEALTH', 'AOK', 'Clínico & más', 'Ortodoncia Tirso',
                       'HOUSING', 'Enpal.de', 'NO CATEGORY', 'Trip']
    assert search('tirso') == ['HEALTH', 'Ortodoncia Tirso']
    assert search('health clinico') == ['HEALTH', 'Clínico & más']
    assert search('housing') == ['HOUSING', 'Enpal.de']
    ticks.checks['ENPALDE'].set_active(True)
    assert search('nothing like it') == []
    # A tick out of sight still counts, and a new project is in sight.
    assert ticks.get_changes() == (['ENPALDE'], [])
    ticks.entry.set_text('Zoo')
    ticks.entry.emit('apply')
    clean_view.pump(0.4)
    assert ticks.search.get_text() == ''
    assert shown()[-3:] == ['NO CATEGORY', 'Trip', 'Zoo']
    dialog.close()
    clean_view.pump(0.2)


def test_the_rename_tab_ticks(projects, clean_view):
    from MiAZ.frontend.desktop.widgets.projectticks import MiAZProjectTab
    projects.store.create('Taxes')
    projects.store.create('House', members=[FIRST])
    names = [tab['name'] for tab in
             clean_view.service('document-tabs').get_registrations()]
    assert 'projects' in names
    tab = MiAZProjectTab(projects)
    tab.set_document(FIRST)
    assert tab.checks['HOUSE'].get_active()
    assert tab.apply(FIRST, FIRST) is False
    tab.checks['TAXES'].set_active(True)
    assert projects.get('TAXES').members == []
    assert tab.apply(FIRST, FIRST) is True
    assert projects.get('TAXES').members == [FIRST]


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


# Notes

@pytest.fixture
def notes(projects, clean_view):
    """The notes service, with no note anywhere."""
    service = clean_view.service('notes')

    def clear():
        service._close_windows()
        for path in service.store.list_all():
            service.store.delete(path)
        for key in service.project_notes.keys():
            service.project_notes.delete(key)
        service._all_notes.clear_filters()
        service._notes_changed()
        clean_view.pump(0.2)
    clear()
    yield service
    clear()


def answer(clean_view, name):
    dialog = clean_view.widget(name)
    dialog.emit('response', 'apply')
    dialog.force_close()


def test_the_page_shows_its_notes_and_those_of_its_documents(
        page, projects, notes, clean_view):
    projects.store.create('House', members=[FIRST])
    projects.store.create('House 2')
    notes.project_notes.create('HOUSE', {}, 'call the bank')
    notes.project_notes.create('HOUSE2', {}, 'of another project')
    notes.add_note(FIRST, 'signed in May')
    notes.add_note(FIRST, 'text of the scan', category='OCR')
    notes.add_note(SECOND, 'of another document')
    page.select('HOUSE')
    clean_view.pump(0.3)
    view = page.view
    assert titles(view.notes_list) == ['call the bank', 'signed in May']
    assert view.button_ocr.get_visible()
    view.button_ocr.set_active(True)
    assert 'text of the scan' in titles(view.notes_list)
    view.button_ocr.set_active(False)
    assert 'text of the scan' not in titles(view.notes_list)


def test_a_note_on_a_project_is_written_in_the_notes_window(
        page, projects, notes, clean_view):
    projects.store.create('House')
    page.select('HOUSE')
    act(page, 'add-note')
    clean_view.pump(0.3)
    window = notes._win_per_doc
    assert 'House' in window.get_title()
    assert not window.btn_open.get_visible() and not window.btn_show.get_visible()
    window.editor.body_buffer.set_text('ask for two quotes')
    window.editor.emit('save-requested')
    clean_view.pump(0.3)
    assert titles(page.view.notes_list) == ['ask for two quotes']
    path, = notes.project_notes.paths('HOUSE')
    window.close()
    act(page, 'note-open', path)
    clean_view.pump(0.3)
    assert notes._win_per_doc.editor.body() == 'ask for two quotes'
    act(page, 'note-delete', path)
    answer(clean_view, 'project-note-delete-dialog')
    clean_view.pump(0.3)
    assert titles(page.view.notes_list) == []


def test_the_notes_page_narrows_to_a_project(page, projects, notes, clean_view):
    projects.store.create('House', members=[FIRST])
    notes.project_notes.create('HOUSE', {}, 'call the bank')
    notes.add_note(FIRST, 'signed in May')
    notes.add_note(SECOND, 'of another document')
    page.select('HOUSE')
    act(page, 'show-notes')
    clean_view.pump(0.4)
    view = notes._all_notes

    def listed():
        return {view.selection.get_item(position).summary
                for position in range(view.selection.get_n_items())}
    assert listed() == {'call the bank', 'signed in May'}
    assert not view.banner.get_revealed()
    view._select_paths(set(notes.project_notes.paths('HOUSE')))
    clean_view.pump(0.2)
    assert view.btn_show.get_label() == 'Show project'
    projects.page._key = None
    view._actions.activate_action('show-document', None)
    clean_view.pump(0.3)
    assert projects.page.get_key() == 'HOUSE'


@pytest.mark.parametrize('also_notes', [False, True])
def test_deleting_a_project_asks_about_its_notes(
        page, projects, notes, clean_view, also_notes):
    projects.store.create('House', members=[FIRST])
    notes.project_notes.create('HOUSE', {}, 'call the bank')
    notes.add_note(FIRST, 'signed in May')
    page.select('HOUSE')
    act(page, 'delete')
    dialog = clean_view.widget('project-delete-dialog')
    assert not dialog.tick.get_active()
    dialog.tick.set_active(also_notes)
    answer(clean_view, 'project-delete-dialog')
    clean_view.pump(0.3)
    assert notes.store.count_for_document(FIRST) == 1
    assert notes.project_notes.count('HOUSE') == (0 if also_notes else 1)
    if also_notes:
        return
    notes.show_page()
    clean_view.pump(0.4)
    view = notes._all_notes
    kept, = [note for note in view._all_notes() if note.project]
    assert kept.about == 'House'
    # Kept on purpose: not a note that lost its document.
    assert not view.banner.get_revealed()
    view.show_project(' deleted ')
    clean_view.pump(0.2)
    assert view.selection.get_n_items() == 1
    view._select_paths({kept.path})
    clean_view.pump(0.2)
    assert not view._actions.lookup_action('show-document').get_enabled()
    view.attach_notes([kept.path], SECOND)
    clean_view.pump(0.2)
    assert notes.store.count_for_document(SECOND) == 1


def test_a_copy_of_a_project_starts_without_its_notes(
        page, projects, notes, clean_view):
    projects.store.create('House 2025')
    notes.project_notes.create('HOUSE2025', {}, 'call the bank')
    page.select('HOUSE2025')
    act(page, 'copy')
    answer(clean_view, 'project-copy-dialog')
    clean_view.pump(0.3)
    assert notes.project_notes.keys() == ['HOUSE2025']


def test_the_export_offers_the_notes_and_leaves_them_out(
        page, projects, notes, clean_view, tmp_path):
    from MiAZ.frontend.desktop.widgets import projectdialogs
    project = projects.store.create('House', members=[FIRST])
    dialog = projectdialogs.ask_export(projects, project)
    assert not dialog.rows[2].get_visible()
    dialog.force_close()
    notes.project_notes.create('HOUSE', {}, 'call the bank')
    dialog = projectdialogs.ask_export(projects, project)
    assert dialog.rows[2].get_visible() and not dialog.rows[2].get_active()
    dialog.force_close()
    target = tmp_path / 'package'
    progress = projectdialogs.run_export(
        projects, project, str(target), False, True, True)
    clean_view.wait_until(lambda: (target / 'index.html').exists())
    clean_view.pump(0.3)
    assert 'call the bank' in (target / 'index.html').read_text(encoding='utf-8')
    progress.force_close()
    clean_view.pump(0.3)


def test_a_long_title_does_not_widen_the_notes_page(projects, notes, clean_view):
    from gi.repository import Gtk
    title = 'Renovation of the kitchen, the bathroom and everything else in the house'
    key = projects.store.create(title).key
    notes.project_notes.create(key, {}, 'call the bank')
    notes.show_page(key)
    clean_view.pump(0.4)
    view = notes._all_notes
    assert view._selected_project() == key
    assert view.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= 360


def test_a_note_is_attached_to_a_project(projects, notes, clean_view):
    projects.store.create('House')
    projects.store.create('Taxes 2025')
    notes.project_notes.create('HOUSE', {}, 'call the bank')
    projects.store.delete('HOUSE')
    notes.show_page()
    clean_view.pump(0.4)
    view = notes._all_notes
    kept, = [note for note in view._all_notes() if note.project]
    view._select_paths({kept.path})
    clean_view.pump(0.2)
    view._actions.activate_action('attach', None)
    clean_view.pump(0.4)
    picker = clean_view.widget('notes-attach-picker')
    assert not picker.has_choice()
    picker.search_entry.set_text('taxes 2025')
    clean_view.pump(0.5)
    assert picker.selection.get_n_items() == 1
    picker.selection.set_selected(0)
    assert picker.get_document() is None
    answer(clean_view, 'notes-attach-dialog')
    clean_view.pump(0.4)
    note, = notes.project_notes.notes('TAXES2025')
    assert note.body == 'call the bank'
    assert notes.project_notes.keys() == ['TAXES2025']
    # Already there, so that project is not offered again.
    view._select_paths({note.path})
    clean_view.pump(0.2)
    view._actions.activate_action('attach', None)
    clean_view.pump(0.4)
    picker = clean_view.widget('notes-attach-picker')
    assert not any(row.project for row in picker.selection)
    clean_view.widget('notes-attach-dialog').force_close()


# Dates

def day(offset):
    from datetime import datetime, timedelta
    return (datetime.now() + timedelta(days=offset)).strftime('%Y%m%d')


def row_of(page, key):
    return page._rows[key].get_subtitle()


@pytest.fixture
def toasts(projects, monkeypatch):
    said = []
    monkeypatch.setattr(
        projects.srvdlg, 'show_toast',
        lambda text, **more: said.append((text, more.get('on_button'))))
    return said


def test_a_toast_shows_an_ampersand(projects, clean_view):
    toast = projects.srvdlg.show_toast('Home & car')
    assert toast.get_title() == 'Home & car' and not toast.get_use_markup()
    toast.dismiss()


def test_near_and_late_dates_are_counted_on_the_button(by_deadline, page,
                                                       projects, clean_view):
    button = projects._stack_page
    projects.store.create('Far', deadline=day(200))
    assert (button.get_badge_number(), button.get_needs_attention()) == (0, False)
    projects.store.create('Soon', deadline=day(3))
    assert (button.get_badge_number(), button.get_needs_attention()) == (1, False)
    late = projects.store.create('Late', deadline=day(-2))
    assert (button.get_badge_number(), button.get_needs_attention()) == (2, True)
    clean_view.pump(0.2)
    assert titles(page.listbox) == ['Late', 'Soon', 'Far']
    assert '3 days left' in row_of(page, 'SOON')
    late.status = 'done'
    projects.store.save(late)
    assert (button.get_badge_number(), button.get_needs_attention()) == (1, False)


def test_the_calendar_shows_the_dates(projects, clean_view):
    projects.store.create('Taxes', deadline='20260520')
    workspace = clean_view.workspace
    workspace.show_stack_page('workspace-default')
    workspace.show_view('calendar')
    clean_view.pump(0.4)
    view = clean_view.widget('workspace-calendar')
    try:
        for mode, month in (('year', None), ('month', 5)):
            view.set_mode(mode)
            view.set_period(2026, month)
            clean_view.pump(0.3)
            assert view.due_box.get_visible()
            assert [text for _day, _key, text in view._due_shown] == [
                'Deadline of Taxes']
        view.set_period(2026, 6)
        assert not view.due_box.get_visible()
        view.set_period(2026, 5)
        view.due_box.get_first_child().emit('clicked')
        clean_view.pump(0.3)
        assert workspace.get_stack().get_visible_child_name() == 'projects'
    finally:
        workspace.show_stack_page('workspace-default')
        workspace.show_view('details')
        clean_view.pump(0.2)


def test_the_projects_column(projects, clean_view, monkeypatch):
    workspace = clean_view.workspace
    monkeypatch.setattr(workspace, 'get_column_fit_level', lambda: 0)
    column = projects._column
    assert not column.get_visible()
    column.set_visible(True)
    clean_view.pump(0.3)
    try:
        projects.store.create('House', members=[FIRST])
        projects.store.create('Taxes', members=[FIRST])
        clean_view.pump(0.3)
        _factory, cells = workspace._extra_cells['projects']
        shown = {cell.get_item().id: cell.get_child().get_text() for cell in cells}
        assert shown[FIRST] == 'House, Taxes'
        assert shown[SECOND] == ''
        workspace.view.cv.sort_by_column(column, 1)
        clean_view.pump(0.2)
        assert clean_view.displayed()[0] == FIRST
    finally:
        workspace.view.cv.sort_by_column(None, 0)
        column.set_visible(False)
        clean_view.pump(0.2)


# Categories

@pytest.fixture
def grouped(page, projects, clean_view):
    page._folded.clear()
    projects.store.create('Dentist', category='Health', members=[FIRST])
    projects.store.create('Braces', category='Health', members=[SECOND])
    projects.store.create('Taxes 2025', category='Taxes', members=[THIRD])
    projects.store.create('Cooking')
    clean_view.pump(0.2)
    yield page
    page._folded.clear()


def listed(page):
    """What the list shows, headings in capitals."""
    found, position = [], 0
    while (row := page.listbox.get_row_at_index(position)) is not None:
        if row.get_visible():
            found.append(row.get_title() if hasattr(row, 'project_key')
                         else (row.category or 'none').upper())
        position += 1
    return found


def test_projects_are_listed_under_their_category(grouped, projects, clean_view):
    assert listed(grouped) == ['HEALTH', 'Braces', 'Dentist', 'TAXES',
                               'Taxes 2025', 'NONE', 'Cooking']
    grouped.select('TAXES2025')
    grouped.listbox.emit('row-activated', grouped.headings['Health'])
    clean_view.pump(0.2)
    assert listed(grouped)[:3] == ['HEALTH', 'TAXES', 'Taxes 2025']
    assert grouped.get_key() == 'TAXES2025'
    assert grouped._read_folded() == {'health'}
    # Asking for a project in it opens it.
    grouped.select('BRACES')
    assert 'Braces' in listed(grouped)


def test_without_categories_the_list_has_no_headings(page, projects, clean_view):
    projects.store.create('One')
    clean_view.pump(0.2)
    assert listed(page) == ['One']


def test_a_category_is_typed_or_chosen(grouped, projects, clean_view):
    grouped.select('COOKING')
    act(grouped, 'edit')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-details-dialog')
    dialog.form.category_choices.get_last_child().emit('clicked')
    assert dialog.form.row_category.get_text() == 'Taxes'
    dialog.form.row_category.set_text(' health')
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert projects.get('COOKING').category == 'Health'
    assert 'NONE' not in listed(grouped)


def test_a_category_is_renamed_from_its_heading(grouped, projects, clean_view):
    from MiAZ.frontend.desktop.widgets import projectdialogs
    dialog = projectdialogs.ask_category_name(projects, 'Health')
    dialog.entry.set_text('Family health')
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert projects.store.categories() == ['Family health', 'Taxes']
    assert listed(grouped)[0] == 'FAMILY HEALTH'


def test_the_filter_shows_a_whole_category(grouped, projects, clean_view):
    model = projects.dropdown.get_model()
    assert [model.get_item(i).title for i in range(model.get_n_items())][2:] == [
        'Health (all projects)', 'Braces', 'Dentist', 'Taxes (all projects)',
        'Taxes 2025', 'Cooking']
    project = projects.get('BRACES')
    project.status = 'archived'
    projects.store.save(project)
    projects.show_documents_of_category('Health')
    clean_view.pump(0.4)
    assert set(clean_view.displayed()) == {FIRST, SECOND}
    projects.store.remove('DENTIST', [FIRST])
    clean_view.pump(0.4)
    assert clean_view.displayed() == [SECOND]


def test_a_long_category_fits_a_phone(grouped, projects, clean_view):
    from gi.repository import Gtk
    projects.store.rename_category('Health', 'Everything about the health of the family')
    clean_view.pump(0.3)
    assert grouped.measure(Gtk.Orientation.HORIZONTAL, -1).minimum <= 360


# Managing templates and categories

@pytest.fixture
def templates(page, projects, clean_view):
    """Two templates, and the dialog that manages them."""
    car = projects.store.create('Car', category='Home')
    car.add_task('Insurance')
    projects.templates.add_template(car, 'Vehicle')
    projects.templates.add_template(car, 'Bike & <co>')
    page.activate_action('projects.templates')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-templates-dialog')
    yield dialog.templates
    dialog.force_close()
    clean_view.pump(0.3)


def test_templates_are_listed_and_renamed(templates, projects, clean_view):
    assert [row.get_title() for row in templates.rows.values()] == [
        'Bike &amp; &lt;co&gt;', 'Vehicle']
    assert templates.rows['VEHICLE'].get_subtitle() == 'Home · 1 task'
    templates.rows['VEHICLE'].button_rename.emit('clicked')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-template-name-dialog')
    dialog.entry.set_text('bike & <CO>')
    assert not dialog._buttons['apply'].get_sensitive()
    dialog.entry.set_text('A van')
    assert dialog._buttons['apply'].get_sensitive()
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert [row.get_title() for row in templates.rows.values()][0] == 'A van'


def test_a_deleted_template_can_be_undone(templates, projects, clean_view):
    for row in list(templates.rows.values()):
        row.button_delete.emit('clicked')
    assert projects.templates.all() == []
    assert templates.stack.get_visible_child_name() == 'empty'
    templates.toast.emit('button-clicked')
    assert len(projects.templates.all()) == len(templates.rows) == 1
    assert templates.stack.get_visible_child_name() == 'list'


def test_saving_over_a_template_asks_first(page, projects, clean_view):
    project = projects.store.create('Car', notes='Old')
    projects.templates.add_template(project, 'Car')
    project.notes = 'New'
    projects.store.save(project)
    page.select('CAR')
    for answer, expected in (('cancel', 'Old'), ('apply', 'New')):
        act(page, 'template')
        clean_view.pump(0.2)
        clean_view.widget('project-template-dialog')._respond('apply')
        clean_view.pump(0.2)
        clean_view.widget('project-template-replace-dialog').emit('response', answer)
        clean_view.pump(0.2)
        assert [one.notes for one in projects.templates.all()] == [expected]
        clean_view.widget('project-template-replace-dialog').force_close()
        clean_view.pump(0.2)


def test_templates_are_reached_without_projects(page, projects, clean_view):
    assert not page.button_templates.get_visible()
    project = projects.store.create('Car')
    projects.templates.add_template(project, 'Car')
    projects.store.delete('CAR')
    clean_view.pump(0.3)
    assert page.stack.get_visible_child_name() == 'empty'
    assert page.button_templates.get_visible()


def test_a_category_is_removed_from_its_heading(grouped, projects, clean_view, monkeypatch):
    undo = []
    monkeypatch.setattr(projects.srvdlg, 'show_toast',
                        lambda *_a, on_button=None, **_k: undo.append(on_button))
    grouped._on_remove_category('Health')
    clean_view.pump(0.3)
    assert projects.store.categories() == ['Taxes']
    undo[0]()
    clean_view.pump(0.3)
    assert len(projects.store.in_category('Health')) == 2


def test_the_projects_of_a_category_are_ticked(grouped, projects, clean_view):
    button = grouped.headings['Health'].get_child().get_last_child()
    button.activate_action('category.choose')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-category-projects-dialog')
    assert list(dialog.checks) == ['BRACES', 'DENTIST', 'COOKING', 'TAXES2025']
    assert [check.get_active() for check in dialog.checks.values()] == [
        True, True, False, False]
    dialog.checks['BRACES'].set_active(False)
    dialog.checks['TAXES2025'].set_active(True)
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert listed(grouped) == ['HEALTH', 'Dentist', 'Taxes 2025',
                               'NONE', 'Braces', 'Cooking']


def test_a_new_category_takes_several_projects(page, projects, clean_view):
    for title in ('One', 'Two', 'Three'):
        projects.store.create(title)
    page.activate_action('projects.category')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-category-projects-dialog')
    save = dialog._buttons['apply']
    dialog.entry.set_text('Health')
    assert not save.get_sensitive()
    dialog.checks['ONE'].set_active(True)
    dialog.checks['TWO'].set_active(True)
    assert save.get_sensitive()
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert [one.title for one in projects.store.in_category('Health')] == ['One', 'Two']
    assert projects.get('THREE').category == ''


def test_a_heading_says_if_it_is_open_with_a_number(grouped, monkeypatch):
    """GTK prints a critical for a bool, but only where a screen reader could
    run, which is not here. So the value is checked instead."""
    from gi.repository import Gtk
    given = []
    monkeypatch.setattr(Gtk.ListBoxRow, 'update_state',
                        lambda _row, _states, values: given.extend(values))
    grouped._toggle_heading('Health')
    assert [(type(value), value) for value in given] == [
        (int, 0), (int, 1), (int, 1)]


@pytest.fixture
def tasks(page, projects, clean_view):
    project = projects.store.create('Taxes')
    page.select('TAXES')
    for text in ('One', 'Two', 'Three', 'Four'):
        add_task(page, text)
    clean_view.pump(0.3)
    return project


def test_the_arrows_move_a_task_and_keep_the_keyboard(tasks, page, clean_view):
    three = tasks.tasks[2].id
    first, last = tasks.tasks[0].id, tasks.tasks[3].id
    buttons = page.view.move_buttons
    assert [buttons[key][0].get_sensitive() for key in (first, three, last)] == [
        False, True, True]
    assert [buttons[key][1].get_sensitive() for key in (first, three, last)] == [
        True, True, False]
    page.view.move_buttons[three][0].emit('clicked')
    clean_view.pump(0.2)
    assert task_titles(page) == ['One', 'Three', 'Two', 'Four']
    window = page.get_root()
    assert window.get_focus() is page.view.move_buttons[three][0]
    page.view.move_buttons[three][0].emit('clicked')
    clean_view.pump(0.2)
    assert task_titles(page)[0] == 'Three'
    assert window.get_focus() is page.view.move_buttons[three][1]


def test_one_task_has_nowhere_to_go(page, projects, clean_view):
    projects.store.create('Taxes')
    page.select('TAXES')
    add_task(page, 'One')
    assert page.view.move_buttons == {}


def middle(page, position, offset):
    """A height just above or below the middle of a row."""
    row = page.view.tasks_list.get_row_at_index(position)
    _known, bounds = row.compute_bounds(page.view.tasks_list)
    return bounds.get_y() + bounds.get_height() / 2 + offset


@pytest.mark.parametrize('dragged, over, offset, expected', [
    (0, 2, 3, ['Two', 'Three', 'One', 'Four']),
    (3, 0, -3, ['Four', 'One', 'Two', 'Three']),
    (0, 4, 3, ['Two', 'Three', 'Four', 'One']),
    (1, 1, 3, ['One', 'Two', 'Three', 'Four']),
    (1, 1, -3, ['One', 'Two', 'Three', 'Four'])])
def test_a_task_is_dropped_where_the_line_is(tasks, page, projects, clean_view,
                                             dragged, over, offset, expected):
    from MiAZ.frontend.desktop.widgets.projectview import TaskDrag
    # A busy machine may not have placed the rows yet.
    clean_view.wait_until(lambda: middle(page, 0, 0) < middle(page, 4, 0),
                          message='the tasks to be laid out')
    view, y = page.view, middle(page, over, offset)
    revision = projects.store.revision
    view.task_drop.emit('motion', 10, y)
    row, css = view._drop_mark
    assert row.has_css_class(css)
    assert view.task_drop.emit('drop', TaskDrag('TAXES', tasks.tasks[dragged].id), 10, y)
    assert view._drop_mark is None and not row.has_css_class(css)
    clean_view.pump(0.3)
    assert task_titles(page) == expected
    # Back in its own place, nothing is written.
    assert projects.store.revision == revision + (dragged != over)


def test_a_task_of_another_project_is_not_dropped(tasks, page, clean_view):
    from MiAZ.frontend.desktop.widgets.projectview import TaskDrag
    task = tasks.tasks[3].id
    assert not page.view.task_drop.emit('drop', TaskDrag('OTHER', task), 10, 0)
    assert not page.view.task_drop.emit('drop', TaskDrag('TAXES', 'gone'), 10, 0)
    clean_view.pump(0.2)
    assert task_titles(page)[3] == 'Four'


def test_the_dots_carry_their_task(tasks, page, monkeypatch):
    """The start of the drag offers what the list accepts."""
    from gi.repository import Gtk
    from MiAZ.frontend.desktop.widgets import projectview
    TaskDrag, offered = projectview.TaskDrag, []
    monkeypatch.setattr(projectview, 'TaskDrag', lambda *args: (
        offered.append(args) or TaskDrag(*args)))

    def sources(widget):
        found = [one for one in widget.observe_controllers()
                 if isinstance(one, Gtk.DragSource)]
        child = widget.get_first_child()
        while child is not None:
            found += sources(child)
            child = child.get_next_sibling()
        return found
    source, = sources(page.view.tasks_list.get_row_at_index(1))
    provider = source.emit('prepare', 0, 0)
    assert provider.ref_formats().contain_gtype(TaskDrag)
    assert page.view.task_drop.get_formats().contain_gtype(TaskDrag)
    assert offered == [('TAXES', tasks.tasks[1].id)]


# A document on a task

def test_a_document_is_linked_and_unlinked(tasks, page, projects, clean_view, toasts):
    view, one = page.view, tasks.tasks[0].id
    projects.store.add('TAXES', [FIRST, SECOND])
    clean_view.pump(0.2)
    act(page, 'task-link', one)
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-document-dialog')
    # Those of the project first, and the choice is left to the user.
    assert dialog.picker.get_document() is None
    model = dialog.picker.selection.get_model()
    assert {model.get_item(0).name, model.get_item(1).name} == {FIRST, SECOND}
    position = 0 if model.get_item(0).name == FIRST else 1
    dialog.picker.selection.set_selected(position)
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert tasks.tasks[0].document == FIRST
    assert view.checks[one].get_active()
    row = view.tasks_list.get_row_at_index(0)
    assert row.get_expanded() and row.get_subtitle() == ''
    assert '1 of 4' in view.tasks_group.description.get_label()
    assert len(titles(view.documents_list)) == 1
    assert view.documents_group.description.get_label() == '2 documents, 1 under its task'
    row.set_expanded(False)
    assert row.get_subtitle() == projects.item_of(FIRST).subtitle.replace('&', '&amp;')
    act(page, 'task-unlink', one)
    assert not view.checks[one].get_active()
    assert len(titles(view.documents_list)) == 2
    toasts[-1][1]()
    assert (tasks.tasks[0].document, tasks.tasks[0].done) == (FIRST, True)


def test_a_document_from_outside_joins_the_project(tasks, page, projects, clean_view):
    projects.store.link('TAXES', tasks.tasks[1].id, THIRD)
    clean_view.pump(0.2)
    assert tasks.members == [THIRD]
    assert titles(page.view.documents_list) == []
    projects.show_documents_of('TAXES')
    clean_view.pump(0.4)
    assert clean_view.displayed() == [THIRD]


def test_undo_brings_back_the_document_and_its_task(tasks, page, projects, clean_view, toasts):
    one = tasks.tasks[0].id
    projects.store.link('TAXES', one, FIRST)
    act(page, 'doc-remove', FIRST)
    assert (tasks.members, tasks.tasks[0].document) == ([], '')
    toasts[-1][1]()
    assert (tasks.members, tasks.tasks[0].document) == ([FIRST], FIRST)
    act(page, 'task-delete', one)
    assert len(titles(page.view.documents_list)) == 1
    projects.store.link('TAXES', tasks.tasks[0].id, FIRST)
    toasts[-1][1]()
    assert [task.document for task in tasks.tasks] == ['', FIRST, '', '']


def test_a_lost_document_stays_on_its_task(tasks, page, projects, clean_view):
    gone = FIRST.replace('-INV-', '-INV-old_')
    projects.store.link('TAXES', tasks.tasks[0].id, gone)
    clean_view.pump(0.2)
    assert titles(page.view.documents_list) == []
    assert page.view.tasks_list.get_row_at_index(0).get_subtitle() == gone
    act(page, 'lost-find', gone)
    clean_view.pump(0.3)
    clean_view.widget('project-document-dialog')._respond('apply')
    clean_view.pump(0.2)
    assert tasks.tasks[0].document == FIRST


def test_a_narrow_page_leaves_out_the_arrows(tasks, page, clean_view):
    page.view.set_compact(True)
    try:
        add_task(page, 'Five')
        clean_view.pump(0.2)
        assert not any(button.get_visible() for buttons in
                       page.view.move_buttons.values() for button in buttons)
    finally:
        page.view.set_compact(False)
    assert all(button.get_visible() for buttons in
               page.view.move_buttons.values() for button in buttons)
