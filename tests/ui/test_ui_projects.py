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


# Dates, arrivals and the next one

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


def test_an_expected_document_that_arrives_is_announced(
        projects, clean_view, toasts):
    from MiAZ.backend.projects import Expected
    projects.store.create('Home & car', expected=[
        Expected('bank', 'Bank certificate', [{'sentby': sender(FIRST)}])])
    projects._on_filename_added(None, FIRST)
    clean_view.wait_until(lambda: toasts, message='the document is announced')
    clean_view.pump(0.6)
    (text, show), = toasts
    assert 'Bank certificate' in text and 'Home & car' in text
    show()
    clean_view.pump(0.3)
    assert clean_view.workspace.get_stack().get_visible_child_name() == 'projects'
    assert projects.page.get_key() == 'HOMECAR'
    assert '1 to confirm' in row_of(projects.page, 'HOMECAR')
    # A new name for a document already announced says nothing.
    toasts.clear()
    projects._on_filename_renamed(None, FIRST, FIRST.replace('-INV-', '-INV-new_'))
    clean_view.pump(0.8)
    assert toasts == []


def test_a_toast_shows_an_ampersand(projects, clean_view):
    toast = projects.srvdlg.show_toast('Home & car')
    assert toast.get_title() == 'Home & car' and not toast.get_use_markup()
    toast.dismiss()


def test_near_and_late_dates_are_counted_on_the_button(page, projects, clean_view):
    from MiAZ.backend.projects import Expected
    button = projects._stack_page
    projects.store.create('Far', deadline=day(200))
    assert (button.get_badge_number(), button.get_needs_attention()) == (0, False)
    projects.store.create('Soon', deadline=day(200), expected=[
        Expected('bank', 'Bank', due=day(3))])
    assert (button.get_badge_number(), button.get_needs_attention()) == (1, False)
    late = projects.store.create('Late', deadline=day(-2))
    assert (button.get_badge_number(), button.get_needs_attention()) == (2, True)
    clean_view.pump(0.2)
    assert titles(page.listbox) == ['Late', 'Soon', 'Far']
    assert 'Bank: 3 days left' in row_of(page, 'SOON')
    late.status = 'done'
    projects.store.save(late)
    assert (button.get_badge_number(), button.get_needs_attention()) == (1, False)


def test_the_calendar_shows_the_dates(projects, clean_view):
    from MiAZ.backend.projects import Expected
    projects.store.create('Taxes', deadline='20260520', expected=[
        Expected('bank', 'Bank', due='20260505')])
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
                'Bank, for Taxes', 'Deadline of Taxes']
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


def test_an_expected_document_has_a_date_of_its_own(page, projects, clean_view):
    projects.store.create('Taxes')
    page.select('TAXES')
    act(page, 'add-expected')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-expected-dialog')
    dialog.row.set_text('Bank certificate')
    dialog.due.entry.set_text(day(5))
    dialog._respond('apply')
    clean_view.pump(0.3)
    assert projects.get('TAXES').expected[0].due == day(5)
    assert '5 days left' in page.view.expected_list.get_row_at_index(0).get_subtitle()


def test_a_project_that_repeats_offers_the_next_one(page, projects, clean_view):
    project = projects.store.create('Taxes 2025', deadline='20260630')
    page.select('TAXES2025')
    act(page, 'edit')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-details-dialog')
    dialog.form.row_repeat.set_selected(1)
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert project.repeat == 12
    assert not page.view.banner_next.get_revealed()
    page.view.status.set_selected(2)
    clean_view.pump(0.2)
    assert page.view.banner_next.get_revealed()
    page.view.banner_next.emit('button-clicked')
    clean_view.pump(0.3)
    answer(clean_view, 'project-copy-dialog')
    clean_view.pump(0.3)
    copy = projects.get('TAXES2026')
    assert (copy.deadline, copy.repeat) == ('20270630', 12)
    page.select('TAXES2025')
    clean_view.pump(0.2)
    assert not page.view.banner_next.get_revealed()


# Starting from a document

def test_others_like_a_document_join(page, projects, clean_view):
    projects.store.create('Bank', members=[FIRST])
    clean_view.select_dropdown_value('SentBy', sender(SECOND))
    page.select('BANK')
    act(page, 'doc-rule', FIRST)
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-rule-dialog')
    # The document counts, not the filters of the sidebar.
    purpose = FIRST.split('-')[4]
    assert dialog.form.get() == {'sentby': sender(FIRST), 'purpose': purpose}
    row = dialog.form.combo('country')
    assert row.get_subtitle()
    dialog.form.buttons['country'].emit('clicked')
    assert dialog.form.get()['country'] == FIRST.split('-')[1]
    assert not dialog.form.buttons['country'].get_visible()
    assert projects.get('BANK').rule == []
    dialog._respond('apply')
    clean_view.pump(0.2)
    assert projects.get('BANK').rule[0]['country'] == FIRST.split('-')[1]


def test_a_word_of_the_name_narrows_the_rule(page, projects, clean_view):
    projects.store.create('Bank')
    page.select('BANK')
    act(page, 'doc-rule', FIRST)
    clean_view.pump(0.3)
    form = clean_view.widget('project-rule-dialog').form
    word, button = next(iter(form.words.items()))
    button.set_active(True)
    assert form.get()['concept'] == word
    form.row_concept.set_text('something else')
    assert not button.get_active()
    assert form.get()['concept'] == 'something else'
    button.set_active(True)
    button.set_active(False)
    assert 'concept' not in form.get()
    clean_view.widget('project-rule-dialog')._respond('cancel')


def test_the_rule_names_the_documents_that_join(page, projects, clean_view):
    projects.store.create('Bank', members=[FIRST])
    page.select('BANK')
    act(page, 'add-rule')
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-rule-dialog')
    assert not dialog.names.get_visible()
    dialog.form.set({'search': '-'})
    assert set(dialog.names.names) == {
        item.id for item in projects.index.documents()} - {FIRST}
    dialog._respond('cancel')


def test_a_form_starts_from_any_document(page, projects, clean_view):
    projects.store.create('Taxes')
    page.select('TAXES')
    for action, widget in (('add-rule', 'project-rule-dialog'),
                           ('add-expected', 'project-expected-dialog')):
        act(page, action)
        clean_view.pump(0.3)
        dialog = clean_view.widget(widget)
        dialog.button_document.emit('clicked')
        clean_view.pump(0.3)
        chooser = clean_view.widget('project-document-dialog')
        chooser.picker.selection.set_selected(next(
            i for i in range(chooser.picker.selection.get_n_items())
            if chooser.picker.selection.set_selected(i) is None
            and chooser.picker.get_document() == SECOND))
        chooser._respond('apply')
        clean_view.pump(0.3)
        assert dialog.form.get()['sentby'] == sender(SECOND)
        dialog._respond('cancel')
        clean_view.pump(0.2)


def test_a_document_is_expected_again(page, projects, clean_view):
    projects.store.create('Taxes', members=[FIRST])
    page.select('TAXES')
    act(page, 'doc-expect', FIRST)
    clean_view.pump(0.3)
    dialog = clean_view.widget('project-expected-dialog')
    assert dialog.row.get_text()
    assert FIRST in dialog.names.names
    dialog.row.set_text('My own words')
    dialog.start_from(SECOND)
    assert dialog.row.get_text() == 'My own words'
    dialog.start_from(FIRST)
    dialog._respond('apply')
    clean_view.pump(0.2)
    expected = projects.get('TAXES').expected[0]
    assert expected.label == 'My own words'
    assert expected.rule == [{'sentby': sender(FIRST), 'purpose': FIRST.split('-')[4]}]
    # Nothing is confirmed without the user.
    assert expected.state == 'open'
