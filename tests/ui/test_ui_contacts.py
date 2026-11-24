#!/usr/bin/python3

"""The Contacts view: one card per party of the documents on screen."""

import os

import pytest


@pytest.fixture
def contacts(clean_view):
    """The plugin, loaded for this file only and unloaded afterwards.

    MiAZContacts is not in the sandbox's enabled set on purpose: every other
    UI test would pay for a view it does not use.
    """
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('contactbook')
    assert info is not None, 'the MiAZContacts plugin was not found'
    assert system.load_plugin(info), 'the MiAZContacts plugin did not load'
    clean_view.wait_until(
        lambda: clean_view.widget('plugin-MiAZContacts') is not None,
        message='the plugin registers itself')
    plugin = clean_view.widget('plugin-MiAZContacts')
    clean_view.wait_until(
        lambda: 'contacts' in clean_view.workspace.get_views(),
        message='the Contacts view is registered')
    yield plugin
    clean_view.workspace.show_view('details')
    system.unload_plugin(info)
    clean_view.pump(0.3)


def _cards(view):
    count = 0
    child = view.gridview.get_first_child()
    while child is not None:
        count += 1
        child = child.get_next_sibling()
    return count


def test_the_view_is_registered_and_empty_until_it_is_shown(contacts, clean_view):
    view = clean_view.widget('workspace-contacts')
    assert view is not None
    assert view.gridview.get_model() is None, 'nothing is built while hidden'
    assert _cards(view) == 0


def test_one_card_per_party_of_the_documents_on_screen(contacts, clean_view):
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-contacts')
    workspace.show_view('contacts')
    clean_view.wait_until(lambda: view.gridview.get_model() is not None,
                          message='the view takes its model when shown')
    clean_view.wait_until(lambda: _cards(view) > 0, message='cards are built')

    keys = [party.key for party in view.get_parties()]
    assert len(keys) == len(set(keys)), 'a party appears once'
    assert 'JOHNDOE' in keys
    assert 'BANKX' in keys
    johndoe = next(party for party in view.get_parties() if party.key == 'JOHNDOE')
    assert johndoe.received >= 3


def test_the_cards_are_in_alphabetical_order(contacts, clean_view):
    """And in order by the name each card shows, not by the document count."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-contacts')
    workspace.show_view('contacts')
    clean_view.wait_until(lambda: view.gridview.get_model() is not None,
                          message='the view takes its model when shown')
    clean_view.wait_until(lambda: _cards(view) > 0, message='cards are built')

    from contacts.parties import sort_key
    names = [view.name_of(party) for party in view.get_parties()]
    assert len(names) > 1, 'need two parties to have an order'
    assert names == sorted(names, key=sort_key), names


def test_the_view_follows_the_filter(contacts, clean_view):
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-contacts')
    workspace.show_view('contacts')
    clean_view.wait_until(lambda: view.gridview.get_model() is not None,
                          message='the view takes its model when shown')
    clean_view.select_dropdown_value('SentBy', 'BANKX')
    clean_view.wait_until(
        lambda: {party.key for party in view.get_parties()} == {'BANKX', 'JOHNDOE'},
        message='the parties follow the filter')


def test_show_lists_every_document_of_the_party_whatever_the_filter(contacts, clean_view):
    """The chip says "Documents of X", so the list has to be all of them, not
    only the ones the filter happened to leave on screen."""
    workspace = clean_view.workspace
    view = clean_view.widget('workspace-contacts')
    workspace.show_view('contacts')
    clean_view.wait_until(lambda: view.gridview.get_model() is not None,
                          message='the view takes its model when shown')
    clean_view.select_dropdown_value('SentBy', 'BANKX')
    clean_view.pump(0.3)
    shown = []
    original = workspace.show_documents
    workspace.show_documents = lambda documents, label=None: shown.append(list(documents))
    try:
        view._on_show(None, 'JOHNDOE')
    finally:
        workspace.show_documents = original
    every = [item.id for item in clean_view.service('index').documents()
             if 'JOHNDOE' in (item.sentby_id, item.sentto_id)]
    assert sorted(shown[0]) == sorted(every)
    assert len(every) >= 3


def test_unloading_the_plugin_takes_the_view_away(contacts, clean_view):
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('contactbook')
    system.unload_plugin(info)
    clean_view.pump(0.3)
    assert 'contacts' not in clean_view.workspace.get_views()
    assert clean_view.workspace.get_view_stack().get_child_by_name('contacts') is None
    # Load it again so the fixture teardown finds what it expects.
    system.load_plugin(info)
    clean_view.pump(0.3)


def test_the_editor_writes_a_contact_the_store_reads_back(contacts, clean_view):
    from contacts.model import Account, Entry

    store = contacts.get_store()
    editor = contacts.make_editor()
    editor.load('BANKX', 'Bank X')
    editor.entry_fn.set_text('Bank X S.A.')
    editor.add_phone(Entry(type='work', value='+34 900 123 456'))
    editor.add_email(Entry(type='work', value='info@bankx.example'))
    editor.add_account(Account(holder='Bank X S.A.',
                               iban='ES9121000418450200051332',
                               bic='CAIXESBBXXX', bank='Bank X', label='Fees'))
    store.save(editor.build_contact())

    again = contacts.get_store()
    again.load(force=True)
    saved = again.get('BANKX')
    assert saved.fn == 'Bank X S.A.'
    assert [one.value for one in saved.phones] == ['+34 900 123 456']
    assert [one.value for one in saved.emails] == ['info@bankx.example']
    assert saved.accounts[0].iban == 'ES9121000418450200051332'
    assert saved.accounts[0].holder == 'Bank X S.A.'
    assert saved.accounts[0].label == 'Fees'
    assert saved.accounts[0].complete
    assert store.delete('BANKX')


def test_the_editor_marks_an_iban_that_cannot_be_right(contacts, clean_view):
    from contacts.model import Account

    editor = contacts.make_editor()
    editor.load('BANKX', 'Bank X')
    row = editor.add_account(Account(holder='Bank X', iban='ES912100041845020005133'))
    assert row.has_css_class('error')
    row.set_iban('ES9121000418450200051332')
    assert not row.has_css_class('error')


def test_a_file_of_cards_imports_and_exports_again(contacts, clean_view, tmp_path):
    import os

    source = os.path.join(str(tmp_path), 'in.vcf')
    with open(source, 'w', encoding='utf-8') as handle:
        handle.write('BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Bank X\r\n'
                     'EMAIL:info@bankx.example\r\nEND:VCARD\r\n')
    manager = contacts.make_manager()
    result = manager.import_path(source)
    assert result.added == ['BANKX'], 'the card matches the vocabulary by name'

    store = contacts.get_store()
    assert store.get('BANKX').emails[0].value == 'info@bankx.example'

    target = os.path.join(str(tmp_path), 'out.vcf')
    assert manager.export_path(target, keys=['BANKX']) == 1
    written = open(target, encoding='utf-8').read()
    assert 'VERSION:4.0' in written
    assert 'X-MIAZ-KEY:BANKX' in written
    assert store.delete('BANKX')


def test_an_imported_name_the_vocabulary_does_not_know_gets_a_key(contacts,
                                                                  clean_view,
                                                                  tmp_path):
    import os

    source = os.path.join(str(tmp_path), 'in.vcf')
    with open(source, 'w', encoding='utf-8') as handle:
        handle.write('BEGIN:VCARD\r\nVERSION:4.0\r\nFN:Jane Roe\r\nEND:VCARD\r\n')
    result = contacts.make_manager().import_path(source)
    # shaped like util.valid_key would shape it, not the pure-Python fallback
    assert result.added == ['JANE_ROE']
    person = clean_view.app.get_config('Person')
    assert person.exists_available('JANE_ROE'), 'a minted key joins the people pool'
    person.remove_available('JANE_ROE')
    assert contacts.get_store().delete('JANE_ROE')


def test_new_contact_creates_a_record_and_joins_the_people_pool(contacts, clean_view):
    person = clean_view.app.get_config('Person')
    manager = contacts.make_manager()

    manager.new_contact('Jane Roe')

    store = contacts.get_store()
    saved = store.get('JANE_ROE')
    assert saved is not None, 'the New entry point must save a contact under the minted key'
    assert saved.fn == 'Jane Roe'
    assert person.exists_available('JANE_ROE')
    person.remove_available('JANE_ROE')
    assert store.delete('JANE_ROE')


def test_new_contact_does_nothing_for_an_empty_name(contacts, clean_view):
    manager = contacts.make_manager()
    store = contacts.get_store()
    before = set(store.keys())

    manager.new_contact('   ')

    assert set(store.keys()) == before


def test_the_manager_says_what_contacts_are_for_before_the_first_one(contacts, clean_view):
    """It used to show "0 contacts" over an empty list."""
    manager = contacts.make_manager()
    if manager.store.keys():
        import pytest
        pytest.skip('this repository already has contacts')
    manager.refresh()
    assert manager.stack.get_visible_child_name() == 'empty'
    assert manager.empty.get_title() == 'No contacts yet'


# Spec 003: several people per key. What the editor exposes to these tests,
# and T-7 of docs/specs/changes/003 holds it to: add_person(person=None)
# returning a PersonRow, remove_person(row), person_rows(), people_group,
# people_empty (the "No people" row) and can_save(); a PersonRow has row_fn,
# row_given, row_family and row_title (Adw.EntryRow), add_email(entry),
# add_phone(entry) and needs_name().

T7 = pytest.mark.xfail(strict=True, reason='spec 003 T-7: people in the editor, card and manager')


def _enpal(*names):
    from contacts.model import Contact, Entry
    return Contact(key='ENPAL', fn='Enpal', org='Enpal', people=[
        Contact(fn=name, emails=[Entry(type='work', value=f"{name.split()[0].lower()}@enpal.example")])
        for name in names])


@pytest.fixture
def enpal(contacts):
    """ENPAL saved with whatever the test puts in it, removed afterwards."""
    store = contacts.get_store()
    yield store
    store.load(force=True)
    store.delete('ENPAL')


def _reload(contacts, key):
    store = contacts.get_store()
    store.load(force=True)
    return store.get(key)


# AC-5.1

@T7
def test_the_editor_adds_a_person(contacts, clean_view, enpal):
    from contacts.model import Entry
    enpal.save(_enpal('Arwa Mohamed'))
    editor = contacts.make_editor()
    editor.load('ENPAL', 'Enpal')
    assert len(editor.person_rows()) == 1
    row = editor.add_person()
    row.row_fn.set_text('Bob Smith')
    row.row_title.set_text('Installer')
    row.add_email(Entry(type='work', value='bob@enpal.example'))
    enpal.save(editor.build_contact())
    people = _reload(contacts, 'ENPAL').people
    assert [one.fn for one in people] == ['Arwa Mohamed', 'Bob Smith']
    assert people[1].title == 'Installer'
    assert [one.value for one in people[1].emails] == ['bob@enpal.example']


# AC-5.2

@T7
def test_the_editor_removes_a_person(contacts, clean_view, enpal):
    enpal.save(_enpal('Arwa Mohamed', 'Bob Smith'))
    editor = contacts.make_editor()
    editor.load('ENPAL', 'Enpal')
    editor.remove_person(editor.person_rows()[0])
    enpal.save(editor.build_contact())
    assert [one.fn for one in _reload(contacts, 'ENPAL').people] == ['Bob Smith']


# AC-5.3

@T7
def test_the_people_group_is_always_shown(contacts, clean_view):
    editor = contacts.make_editor()
    editor.load('JOHNDOE', 'John Doe')
    assert editor.people_group.get_title() == 'People'
    assert editor.person_rows() == []
    assert editor.people_empty.get_visible()
    assert editor.people_empty.get_title() == 'No people'
    editor.add_person()
    assert not editor.people_empty.get_visible()


# AC-7.1

@T7
def test_a_nameless_person_is_refused(contacts, clean_view, enpal):
    from contacts.model import Entry
    enpal.save(_enpal('Arwa Mohamed'))
    before = open(enpal.path_for('ENPAL'), encoding='utf-8').read()
    editor = contacts.make_editor()
    dialog = editor.present(clean_view.widget('window'), 'ENPAL', 'Enpal')
    clean_view.pump(0.2)
    try:
        row = editor.add_person()
        row.add_email(Entry(type='work', value='who@enpal.example'))
        clean_view.pump(0.1)
        assert row.needs_name()
        assert row.has_css_class('error')
        assert 'A person needs a name' in (row.get_subtitle() or '')
        assert not editor.can_save()
        apply = dialog.get_response_button('apply')
        assert not apply.get_sensitive()
        apply.emit('clicked')
        clean_view.pump(0.2)
        assert dialog.get_root() is not None, 'the editor stays open'
        assert open(enpal.path_for('ENPAL'), encoding='utf-8').read() == before
        row.row_fn.set_text('Carla Ruiz')
        clean_view.pump(0.1)
        assert editor.can_save() and apply.get_sensitive()
        assert not row.has_css_class('error')
    finally:
        dialog.close()
        clean_view.pump(0.2)


# AC-7.2

@T7
def test_a_blank_person_row_is_dropped(contacts, clean_view, enpal):
    enpal.save(_enpal('Arwa Mohamed'))
    editor = contacts.make_editor()
    editor.load('ENPAL', 'Enpal')
    blank = editor.add_person()
    assert not blank.needs_name()
    assert editor.can_save()
    assert [one.fn for one in editor.build_contact().people] == ['Arwa Mohamed']


# AC-8.1

@T7
def test_the_card_counts_the_people(contacts, clean_view):
    from contacts.card import ContactCard
    from contacts.parties import Party
    card = ContactCard()
    card.update(Party(key='ENPAL', description='Enpal'), _enpal('Arwa Mohamed', 'Bob Smith'))
    lines = []
    child = card.details.get_first_child()
    while child is not None:
        lines.append(child.get_label())
        child = child.get_next_sibling()
    assert '2 people' in lines


# AC-12.1

@T7
def test_deleting_a_key_says_how_many_people_go(contacts, clean_view, enpal, monkeypatch):
    enpal.save(_enpal('Arwa Mohamed', 'Bob Smith'))
    manager = contacts.make_manager()
    asked = []

    class Dialog:
        def present(self, parent):
            pass

    def show_confirmation(**kwargs):
        asked.append(kwargs)
        return Dialog()

    monkeypatch.setattr(manager.srvdlg, 'show_confirmation', show_confirmation)
    manager._delete('ENPAL', enpal.get('ENPAL'))
    assert len(asked) == 1
    assert 'Its 2 people are deleted too.' in asked[0]['body']
    asked[0]['callback'](None, 'apply', None)
    assert not os.path.exists(enpal.path_for('ENPAL'))
