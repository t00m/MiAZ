#!/usr/bin/python3

"""
Tests for the Notes service, which is core as of 0.3.

Notes is registered before the window is built, so it lives through the very
first repository switch with no workspace and no all-notes page. That ordering
is what these tests reproduce: the service is built while the workspace lookup
still answers None, exactly as it is at startup.
"""

import os

import pytest
from gi.repository import Gtk

from MiAZ.backend.notes import notes_dir
from MiAZ.frontend.desktop.services.notes import MiAZNotes


@pytest.fixture
def early_notes(miaz, monkeypatch):
    """A Notes service built before the workspace exists.

    The real one is registered in _on_activate, ahead of _setup_ui, so it sees
    no workspace and defers its startup to 'application-started'. The session
    application has already passed that point, so the copy built here never
    starts: that is the state under test.
    """
    app = miaz.app
    get_widget = app.get_widget
    monkeypatch.setattr(
        app, 'get_widget',
        lambda name, *args, **kwargs: (
            None if name == 'workspace' else get_widget(name, *args, **kwargs)))
    service = MiAZNotes(app)
    monkeypatch.undo()
    yield service
    # The copy stays connected to util, the repository and the watcher for as
    # long as the session application lives. Unhook it, so the tests that run
    # after this one have one Notes service reacting to their renames.
    for source, handlers in (
            (app.get_service('util'), (service._on_renamed, service._on_deleted,
                                       service._on_added)),
            (app.get_service('repo'), (service._on_repo_switched,)),
            (app.get_service('watcher'), (service._on_repo_updated,))):
        if source is None:
            continue
        for handler in handlers:
            try:
                source.disconnect_by_func(handler)
            except (TypeError, ValueError):
                pass


def test_the_service_has_no_all_notes_page_before_it_starts(early_notes):
    """Reading the attribute is what the repository switch does, so it has to
    exist from __init__ rather than from startup()."""
    assert early_notes.started() is False
    assert early_notes._all_notes is None


def test_switching_repository_before_the_workspace_exists_is_not_a_crash(
        early_notes, miaz, sandbox):
    """The first switch happens at startup, ahead of the workspace. Notes read
    its all-notes page there and raised AttributeError."""
    early_notes._on_repo_switched(miaz.service('repo'))
    miaz.pump(0.2)

    assert early_notes.store.data_dir == notes_dir(miaz.service('repo').docs)
    assert os.path.isdir(early_notes.store.data_dir)


def test_refreshing_the_notes_filter_does_not_rescan_the_repository(clean_view):
    """The notes column is painted by re-binding rows, not by re-reading.

    workspace.update() lists the repository, rebuilds the index and parses
    every filename. Notes called it twice at startup, once to populate its
    column and once to refresh its filter, and each call was a full scan:
    367 ms of a 2.2 second startup on the 1322 document test repository, to
    paint a column whose cell reads a dictionary the service already holds.
    refresh_rows repaints the cells on screen without that scan.
    """
    notes = clean_view.service('notes')
    workspace = clean_view.workspace
    scans = []
    original = workspace._parse_files_worker

    def counting(*args, **kwargs):
        scans.append(True)
        return original(*args, **kwargs)

    workspace._parse_files_worker = counting
    try:
        notes._refresh_notes_filter()
        clean_view.pump(0.8)
        assert scans == [], 'refreshing the notes filter re-read the repository'
    finally:
        workspace._parse_files_worker = original


def test_notes_column_comes_first_with_pin_and_count(clean_view):
    """The Notes column is first, can be hidden, and shows a pin and the count."""
    notes = clean_view.service('notes')
    workspace = clean_view.widget('workspace')
    view = clean_view.widget('workspace-view')
    first = view.cv.get_columns().get_item(0)
    assert first.get_title() == 'Notes'
    assert 'notes' in workspace.get_extra_columns()
    assert not hasattr(view, 'set_concept_badge_provider')

    document = clean_view.displayed()[0]
    box = notes._notes_cell_box()
    notes._note_counts[document] = 2
    try:
        notes._show_note_count(box, document)
        pin, label = box.get_first_child(), box.get_last_child()
        assert pin.get_icon_name() == 'io.github.t00m.MiAZ-view-pin-symbolic'
        assert pin.get_visible() and label.get_visible()
        assert label.get_text() == '2'
    finally:
        notes._note_counts.pop(document, None)
    # A recycled cell for a document without notes shows nothing.
    notes._show_note_count(box, 'no-such-document')
    assert not pin.get_visible() and not label.get_visible()


def _visible_note_counts(view):
    """The note counts the Notes column is showing right now."""
    shown = []
    stack = [view.cv]
    while stack:
        node = stack.pop()
        if (isinstance(node, Gtk.Label) and node.has_css_class('miaz-note-count')
                and node.get_visible() and node.get_mapped()):
            shown.append(node.get_text())
        child = node.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    return shown


def test_a_new_note_shows_its_pin_without_a_refresh(clean_view, monkeypatch):
    """The cell of a row already on screen is painted again when a note is
    added; it used to wait for a filter change or a refresh."""
    notes = clean_view.service('notes')
    view = clean_view.widget('workspace-view')
    workspace = clean_view.workspace
    # The test window is narrow enough for the Notes column to give way.
    monkeypatch.setattr(workspace, 'get_column_fit_level', lambda: 0)
    workspace._on_column_fit_changed()
    clean_view.pump(0.4)
    document = next(doc for doc in clean_view.displayed()
                    if not notes.store.has_notes(doc))
    before = len(_visible_note_counts(view))
    path = notes.add_note(document, 'pin test')
    try:
        clean_view.pump(0.6)
        assert len(_visible_note_counts(view)) == before + 1
    finally:
        notes.store.delete(path)
        notes._notes_changed()
        clean_view.pump(0.6)
    assert len(_visible_note_counts(view)) == before


@pytest.fixture
def note_window(clean_view, monkeypatch):
    """The notes window on a note of the first document."""
    notes, workspace = clean_view.service('notes'), clean_view.workspace
    document = clean_view.displayed()[0]
    path = notes.store.create(document, notes.store.default_header(), 'paid')
    revealed = []
    monkeypatch.setattr(workspace, 'reveal_documents',
                        lambda names, *_label: revealed.append(list(names)))
    notes.open_document_note(document, path)
    clean_view.pump(0.3)
    yield notes._win_per_doc, document, revealed
    notes._close_windows()
    notes.store.delete(path)
    notes._notes_changed()
    clean_view.pump(0.2)


def test_the_notes_window_opens_its_document(note_window, clean_view, monkeypatch):
    window, document, _revealed = note_window
    opened = []
    monkeypatch.setattr(clean_view.service('actions'), 'document_display',
                        opened.append)
    assert window.btn_open.get_mapped() and window.btn_open.get_sensitive()
    window.btn_open.emit('clicked')
    assert opened == [document]
    # It stays, to read the note beside the document.
    assert clean_view.service('notes')._win_per_doc is window


def test_the_notes_window_shows_its_document_and_goes(note_window, clean_view):
    window, document, revealed = note_window
    window.editor.set_editable(True)
    window.btn_show.emit('clicked')
    assert revealed == [[document]]
    # What is being written is not lost.
    assert clean_view.service('notes')._win_per_doc is window
    window.editor.set_editable(False)
    window.btn_show.emit('clicked')
    assert revealed == [[document]] * 2
    assert clean_view.service('notes')._win_per_doc is None


def test_the_notes_window_of_a_lost_document_offers_nothing(note_window):
    window, document, _revealed = note_window
    window.follow_rename(document, 'gone.pdf')
    window.sync_document()
    assert 'gone.pdf' in window.get_title()
    assert not window.btn_open.get_sensitive() and not window.btn_show.get_sensitive()
    window.follow_rename('gone.pdf', document)
    window.sync_document()
    assert window.btn_open.get_sensitive() and window.btn_show.get_sensitive()
