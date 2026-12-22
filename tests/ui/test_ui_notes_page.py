#!/usr/bin/python3

"""
Tests for the Notes page: reading, finding and managing every note.
"""

import pytest

from conftest import ALPHA_DOCS, UNKNOWN_DOC

FIRST, SECOND, THIRD = ALPHA_DOCS
GONE = '20200101-ES-FIN-BANKX-INV-mortgages-JOHNDOE.pdf'


@pytest.fixture
def page(clean_view):
    """The Notes page with four notes, one of them an orphan."""
    notes = clean_view.service('notes')
    for path in notes.store.list_all():
        notes.store.delete(path)
    paths = {
        'first': notes.store.create(FIRST, {'Priority': 'High'}, 'call the bank'),
        'second': notes.store.create(SECOND, {}, 'meter reading'),
        'unknown': notes.store.create(UNKNOWN_DOC, {'Status': 'Done'}, 'who is this'),
        'orphan': notes.store.create(GONE, {'Category': 'Legal'}, 'lost text'),
    }
    notes._on_open_all_notes()
    clean_view.pump(0.4)
    view = notes._all_notes
    view.clear_filters()
    view.paths = paths
    yield view
    view._editing_path = None
    if view.editor is not None:
        view.editor.set_editable(False)
    for path in notes.store.list_all():
        notes.store.delete(path)
    view.clear_filters()
    notes._notes_changed()
    clean_view.workspace.show_stack_page('workspace-default')
    clean_view.pump(0.3)


def listed(view):
    return {view.selection.get_item(position).summary
            for position in range(view.selection.get_n_items())}


def select(view, driver, *names):
    view._select_paths({view.paths[name] for name in names})
    driver.pump(0.2)


def test_every_note_is_listed_whatever_the_documents_page_shows(page, clean_view):
    """Orphans, and notes on documents a filter hid, used to be counted but
    never listed."""
    assert listed(page) == {'call the bank', 'meter reading', 'who is this',
                            'lost text'}
    assert page.banner.get_revealed()
    page.dd_scope.set_selected(1)
    clean_view.pump(0.2)
    assert 'lost text' not in listed(page)


def test_the_banner_lists_the_orphans(page, clean_view):
    page.search_entry.set_text('bank')
    page.banner.emit('button-clicked')
    clean_view.pump(0.4)
    assert listed(page) == {'lost text'}
    assert not page.banner.get_revealed()


def test_search_reads_the_whole_note(page, clean_view):
    page.search_entry.set_text('METER ACME')
    clean_view.wait_until(lambda: listed(page) == {'meter reading'})


def test_show_document_scrolls_to_it(page, clean_view, monkeypatch):
    """The list inside the column view has the action, not its other children."""
    from gi.repository import Gtk
    asked = []
    original = Gtk.ListView.activate_action
    monkeypatch.setattr(
        Gtk.ListView, 'activate_action',
        lambda self, name, target: asked.append(
            (name, target.unpack(), original(self, name, target))))
    clean_view.workspace.reveal_documents([SECOND])
    position = clean_view.displayed().index(SECOND)
    assert asked == [('list.scroll-to-item', position, True)]


def test_show_document_selects_it_in_the_documents_page(page, clean_view):
    select(page, clean_view, 'second')
    page._actions.activate_action('show-document', None)
    clean_view.pump(0.4)
    workspace = clean_view.workspace
    assert workspace.get_stack().get_visible_child_name() == 'workspace-default'
    assert [item.id for item in workspace.get_selected_items()] == [SECOND]
    # The list already showed it, so it is not narrowed.
    assert workspace.get_shown_documents() is None


def test_show_document_reaches_one_the_list_hides(page, clean_view):
    select(page, clean_view, 'unknown')
    page._actions.activate_action('show-document', None)
    clean_view.wait_until(lambda: [
        item.id for item in clean_view.workspace.get_selected_items()] == [UNKNOWN_DOC])


def test_several_notes_change_together(page, clean_view):
    from gi.repository import GLib
    select(page, clean_view, 'first', 'second')
    page._actions.activate_action('status', GLib.Variant('s', 'Done'))
    page._actions.activate_action('category', GLib.Variant('s', 'Finance'))
    clean_view.pump(0.2)
    for name in ('first', 'second'):
        header, _body = page.store.read(page.paths[name])
        assert (header['Status'], header['Category']) == ('Done', 'Finance')
    assert page.store.read(page.paths['orphan'])[0]['Status'] == 'Draft'
    # They are still selected, for the next change.
    assert len(page.selected_notes()) == 2


def test_an_orphan_is_attached_to_the_suggested_document(page, clean_view):
    select(page, clean_view, 'orphan')
    assert not page._actions.get_action_enabled('show-document')
    page._actions.activate_action('attach', None)
    clean_view.pump(0.4)
    assert clean_view.widget('notes-attach-picker').get_document() == FIRST
    dialog = clean_view.widget('notes-attach-dialog')
    dialog.emit('response', 'apply')
    dialog.force_close()
    clean_view.pump(0.4)
    assert page.store.count_for_document(FIRST) == 2
    assert page.store.count_for_document(GONE) == 0
    assert not page.banner.get_revealed()


def test_delete_asks_and_removes_the_selection(page, clean_view):
    select(page, clean_view, 'first', 'orphan')
    page._actions.activate_action('delete', None)
    clean_view.pump(0.2)
    assert len(page.store.list_all()) == 4
    clean_view.widget('notes-delete-dialog').emit('response', 'apply')
    clean_view.pump(0.2)
    assert listed(page) == {'meter reading', 'who is this'}


def test_text_being_written_survives_selecting_another_note(page, clean_view):
    select(page, clean_view, 'first')
    page._actions.activate_action('edit', None)
    page.editor.body_buffer.set_text('call the bank on Monday')
    select(page, clean_view, 'second')
    clean_view.pump(0.3)
    assert page.store.read(page.paths['first'])[1] == 'call the bank on Monday'
    assert 'call the bank on Monday' in listed(page)
    assert [note.path for note in page.selected_notes()] == [page.paths['second']]


def test_a_refresh_does_not_touch_an_open_edit(page, clean_view):
    """The watcher refreshes the page whenever a file changes."""
    select(page, clean_view, 'first')
    page._actions.activate_action('edit', None)
    page.editor.body_buffer.set_text('half a sent')
    page.refresh()
    clean_view.pump(0.2)
    assert page.is_editing()
    assert page.editor.body() == 'half a sent'


def test_an_open_edit_follows_a_rename(page, clean_view):
    select(page, clean_view, 'first')
    page._actions.activate_action('edit', None)
    page.editor.body_buffer.set_text('still here')
    renamed = FIRST.replace('mortgage', 'loan')
    page.store.rename_for_document(FIRST, renamed)
    page.follow_rename(FIRST, renamed)
    clean_view.pump(0.2)
    assert page.is_editing()
    page.editor.emit('save-requested')
    path, = page.store.list_for_document(renamed)
    assert page.store.read(path)[1] == 'still here'


def test_the_context_menu_changes_with_the_selection(page, clean_view):
    select(page, clean_view, 'first')
    page._popup_menu(10, 10)
    clean_view.pump(0.2)
    assert page._popover.get_visible()
    page._popover.popdown()
    page.selection.unselect_all()
    clean_view.pump(0.2)
    assert not page._actions.get_action_enabled('delete')


def test_deleting_a_document_keeps_its_notes_unless_asked(page, clean_view, monkeypatch):
    actions = clean_view.service('actions')
    clean_view.workspace.show_stack_page('workspace-default')
    clean_view.select_documents(FIRST)
    monkeypatch.setattr(actions, 'delete_documents',
                        lambda paths, on_done=None: on_done and on_done(paths))
    actions.document_delete()
    clean_view.pump(0.3)
    check = clean_view.widget('document-delete-notes')
    assert not check.get_active()
    dialog = clean_view.widget('window').get_visible_dialog()
    dialog.emit('response', 'apply')
    assert page.store.count_for_document(FIRST) == 1
    check.set_active(True)
    dialog.emit('response', 'apply')
    assert page.store.count_for_document(FIRST) == 0
