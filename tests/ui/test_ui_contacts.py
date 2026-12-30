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
        contacts.show_documents('JOHNDOE')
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

def test_the_editor_removes_a_person(contacts, clean_view, enpal):
    enpal.save(_enpal('Arwa Mohamed', 'Bob Smith'))
    editor = contacts.make_editor()
    editor.load('ENPAL', 'Enpal')
    editor.remove_person(editor.person_rows()[0])
    enpal.save(editor.build_contact())
    assert [one.fn for one in _reload(contacts, 'ENPAL').people] == ['Bob Smith']


# AC-5.3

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

def test_a_blank_person_row_is_dropped(contacts, clean_view, enpal):
    enpal.save(_enpal('Arwa Mohamed'))
    editor = contacts.make_editor()
    editor.load('ENPAL', 'Enpal')
    blank = editor.add_person()
    assert not blank.needs_name()
    assert editor.can_save()
    assert [one.fn for one in editor.build_contact().people] == ['Arwa Mohamed']


# AC-8.1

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


# The card, its menu and the details window

@pytest.fixture
def cards(contacts, clean_view):
    """The Contacts view on screen, with details for BANKX only."""
    from contacts.model import Account, Contact, Entry
    store = contacts.get_store()
    store.save(Contact(
        key='BANKX', fn='Bank & Sons', note='Ask for Ann',
        phones=[Entry(type='work', value='089 123')],
        emails=[Entry(value='info@bank.test')],
        urls=[Entry(value='bank.test')],
        accounts=[Account(holder='John', iban='DE89 3704 0044 0532 0130 00')],
        people=[Contact(fn='Ann Lee', emails=[Entry(value='ann_lee@bank.test')])]))
    contacts.refresh_view()
    clean_view.workspace.show_view('contacts')
    view = clean_view.widget('workspace-contacts')
    clean_view.wait_until(lambda: _cards(view) > 0, message='cards are built')
    yield view
    if contacts._details is not None:
        contacts._details.close()
    for key in store.keys():
        store.delete(key)
    clean_view.workspace.clear_filters()
    clean_view.pump(0.2)


def _position(view, key):
    return [party.key for party in view.get_parties()].index(key)


def _entries(menu):
    """Label to its action and target, or to the entries of its submenu."""
    found = {}
    for position in range(menu.get_n_items()):
        section = menu.get_item_link(position, 'section')
        if section is not None:
            found.update(_entries(section))
            continue
        label = menu.get_item_attribute_value(position, 'label').get_string()
        inner = menu.get_item_link(position, 'submenu')
        if inner is not None:
            found[label] = _entries(inner)
        else:
            found[label] = (
                menu.get_item_attribute_value(position, 'action').get_string(),
                menu.get_item_attribute_value(position, 'target').get_string())
    return found


def _menu(contacts, key, **kwargs):
    from contacts.menu import build_menu
    return _entries(build_menu(key, contacts.get_store().get(key), **kwargs))


def _find(widget, kind, found=None):
    found = [] if found is None else found
    child = widget.get_first_child()
    while child is not None:
        if isinstance(child, kind):
            found.append(child)
        _find(child, kind, found)
        child = child.get_next_sibling()
    return found


def test_the_menu_of_a_contact_has_every_action(cards, contacts):
    menu = _menu(contacts, 'BANKX')
    assert list(menu) == ['Show details', 'Write email', 'Copy',
                          'Show documents', 'Edit…', 'Delete details…']
    # The underscore is doubled: alone it would mark a shortcut key.
    assert menu['Write email'] == {
        'info@bank.test': ('contact.write', 'info@bank.test'),
        'Ann Lee: ann__lee@bank.test': ('contact.write', 'ann_lee@bank.test')}
    assert list(menu['Copy']) == ['Email', 'Phone', 'IBAN', 'All details']
    assert menu['Copy']['IBAN'] == ('contact.copy', 'DE89370400440532013000')


def test_the_menu_without_details_offers_to_add_them(cards, contacts):
    assert list(_menu(contacts, 'ACME')) == ['Show documents', 'Add details…']


def test_a_card_has_one_button(cards):
    from gi.repository import Gtk
    from contacts.card import ContactCard
    for card in _find(cards.gridview, ContactCard):
        assert len(_find(card, Gtk.MenuButton)) == 1
        # The menu button has a toggle of its own inside.
        assert len(_find(card, Gtk.Button)) == 1


def test_a_card_opens_its_details(cards, contacts, clean_view):
    from gi.repository import Adw
    cards.gridview.emit('activate', _position(cards, 'BANKX'))
    clean_view.pump(0.3)
    details = contacts._details
    assert details.key == 'BANKX'
    titles = [row.get_title() for row in _find(details.content, Adw.ActionRow)]
    for value in ('info@bank.test', '089 123', 'bank.test', 'ann_lee@bank.test',
                  'DE89 3704 0044 0532 0130 00', 'Ask for Ann'):
        assert value in titles
    assert clean_view.workspace.get_view_stack().get_visible_child_name() == 'contacts'


def test_a_card_without_details_opens_the_editor(cards, contacts, monkeypatch):
    opened = []
    monkeypatch.setattr(contacts, 'open_editor', opened.append)
    cards.gridview.emit('activate', _position(cards, 'ACME'))
    assert opened == ['ACME'] and contacts._details is None


def test_the_buttons_of_the_details_do_what_they_say(cards, contacts, clean_view, monkeypatch):
    from gi.repository import Gtk
    done = []
    actions = clean_view.service('actions')
    for name in ('write_email', 'open_uri', 'copy_text'):
        monkeypatch.setattr(actions, name, lambda text, name=name: done.append((name, text)))
    contacts.show_contact('BANKX')
    clean_view.pump(0.3)
    for button in _find(contacts._details.content, Gtk.Button):
        if (button.get_action_name() or '').startswith('contact.'):
            button.emit('clicked')
    assert ('write_email', 'info@bank.test') in done
    assert ('write_email', 'ann_lee@bank.test') in done
    assert ('open_uri', 'https://bank.test') in done
    assert ('copy_text', 'DE89370400440532013000') in done


def test_the_details_follow_an_edit_and_close_on_delete(cards, contacts, clean_view, monkeypatch):
    from gi.repository import Adw, GLib
    contacts.show_contact('BANKX')
    clean_view.pump(0.3)
    details = contacts._details
    contact = contacts.get_store().get('BANKX')
    contact.phones[0].value = '089 999'
    contacts.get_store().save(contact)
    contacts._on_saved(contact)
    assert '089 999' in [row.get_title() for row in _find(details.content, Adw.ActionRow)]

    asked = []

    class Dialog:
        def present(self, _parent):
            pass
    monkeypatch.setattr(contacts.srvdlg, 'show_confirmation',
                        lambda **kwargs: asked.append(kwargs) or Dialog())
    details.dialog.activate_action('contact.delete', GLib.Variant('s', 'BANKX'))
    assert 'Bank &amp; Sons' in asked[0]['body'], 'the body is markup'
    asked[0]['callback'](None, 'cancel', None)
    assert contacts.get_store().get('BANKX') is not None
    asked[0]['callback'](None, 'apply', None)
    clean_view.pump(0.3)
    assert contacts._details is None
    assert 'BANKX' in [party.key for party in cards.get_parties()], 'the card stays'


def test_show_documents_leaves_the_details(cards, contacts, clean_view):
    from gi.repository import GLib
    contacts.show_contact('BANKX')
    clean_view.pump(0.3)
    contacts._details.dialog.activate_action('contact.documents', GLib.Variant('s', 'BANKX'))
    clean_view.wait_until(lambda: contacts._details is None, message='the window closed')
    wanted = set(contacts.documents_of('BANKX'))
    clean_view.wait_until(lambda: set(clean_view.displayed()) == wanted,
                          message='its documents are listed')


def test_manage_contacts_belongs_to_the_view(cards, contacts, clean_view, monkeypatch):
    button = clean_view.widget('contacts-button-manage')
    assert button.get_visible()
    opened = []
    monkeypatch.setattr(contacts, 'make_manager', lambda: type(
        'Manager', (), {'present': lambda _self, _parent: opened.append(True)})())
    button.emit('clicked')
    assert opened
    clean_view.workspace.show_view('details')
    clean_view.pump(0.2)
    assert not button.get_visible()
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('contactbook')
    system.unload_plugin(info)
    clean_view.pump(0.2)
    assert button.get_parent() is None
    system.load_plugin(info)
    clean_view.pump(0.3)


def test_saving_one_contact_keeps_the_other_cards(cards, contacts, clean_view):
    before = [cards.store.get_item(i) for i in range(cards.store.get_n_items())]
    contact = contacts.get_store().get('BANKX')
    contact.phones[0].value = '089 999'
    contacts.get_store().save(contact)
    contacts.refresh_view()
    after = [cards.store.get_item(i) for i in range(cards.store.get_n_items())]
    changed = [new.key for old, new in zip(before, after) if old is not new]
    assert changed == ['BANKX']


def test_the_details_fit_a_phone(cards, contacts, clean_view):
    from gi.repository import Gtk
    contacts.show_contact('BANKX')
    clean_view.pump(0.3)
    width = contacts._details.content.measure(Gtk.Orientation.HORIZONTAL, -1).minimum
    assert width <= 320


def test_the_cards_offer_no_action_on_a_selection(contacts, clean_view):
    """Nothing there says which document Move to Trash would take."""
    delete = clean_view.widget('headerbar-button-delete')
    clean_view.widget('workspace-view').get_selection().select_item(0, True)
    clean_view.pump(0.2)
    assert delete.get_visible()
    clean_view.workspace.show_view('contacts')
    clean_view.pump(0.3)
    assert not delete.get_visible()
    clean_view.workspace.show_view('details')
    clean_view.pump(0.3)
    assert delete.get_visible(), 'the selection is kept'
    clean_view.workspace._on_select_none()


def _shown(widget):
    """Every label text below widget, as it is on screen."""
    from gi.repository import Gtk
    found, stack = [], [widget]
    while stack:
        node = stack.pop()
        if isinstance(node, Gtk.Label):
            found.append(node.get_text())
        child = node.get_first_child()
        while child is not None:
            stack.append(child)
            child = child.get_next_sibling()
    return found


def test_an_ampersand_in_a_name_is_shown(contacts, clean_view):
    """Read as markup, the row of "Smith & Sons" had no title at all."""
    from contacts.editor import AccountRow, AddressRow
    from contacts.model import Account, Address, Contact
    manager = contacts.make_manager()
    row = manager._build_row('SMITH', Contact(key='SMITH', fn='Smith & Sons <Ltd>'))
    assert 'Smith & Sons <Ltd>' in _shown(row)
    address = AddressRow(Address(type='work', street='Oak & Elm 1'), None)
    assert 'Oak & Elm 1' in _shown(address)
    account = AccountRow(Account(holder='A', iban='', label='Rent & more'), None)
    assert 'Rent & more' in _shown(account)
