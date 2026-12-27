#!/usr/bin/python3

"""The contacts of a project: who sent and received its documents."""

import pytest
from gi.repository import GLib, Gtk

from conftest import ALPHA_DOCS

BANK, ACME, CITY = ALPHA_DOCS


@pytest.fixture
def contacts(clean_view):
    """MiAZContacts, on for this file only."""
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('contactbook')
    assert system.load_plugin(info)
    clean_view.wait_until(lambda: system.get_extension('contactbook') is not None,
                          message='the plugin is on')
    plugin = system.get_extension('contactbook')
    yield plugin
    for key in plugin.get_store().keys():
        plugin.get_store().delete(key)
    system.unload_plugin(info)
    clean_view.pump(0.3)


@pytest.fixture
def view(contacts, clean_view):
    """The page of a project with the documents of the bank and of Acme."""
    projects = clean_view.service('projects')
    projects.store.create('House', members=[BANK, ACME])
    projects.show_page(key='HOUSE')
    clean_view.pump(0.3)
    yield projects.page.view
    projects.store.delete('HOUSE')
    clean_view.workspace.clear_filters()
    clean_view.workspace.show_stack_page('workspace-default')
    clean_view.pump(0.3)


def save(contacts, clean_view, **values):
    from contacts.model import Contact, Entry
    for kind in ('phones', 'emails'):
        if kind in values:
            values[kind] = [Entry(value=values[kind])]
    contacts.get_store().save(Contact(**values))
    contacts.refresh_view()
    clean_view.pump(0.2)


def rows(view):
    """Key to the row outside the fold, and the fold."""
    found, fold, position = [], None, 0
    while (row := view.contacts_list.get_row_at_index(position)) is not None:
        if hasattr(row, 'get_expanded'):
            fold = row
        else:
            found.append(row)
        position += 1
    return found, fold


def buttons(widget):
    """The labels of the buttons inside a widget."""
    found, child = [], widget.get_first_child()
    while child is not None:
        if isinstance(child, Gtk.Button) and child.get_label():
            found.append(child.get_label())
        found += buttons(child)
        child = child.get_next_sibling()
    return found


def act(view, name, key):
    view.actions.activate_action(name, GLib.Variant('s', key))


def test_the_parties_of_the_documents_are_listed(view):
    assert view.contacts_group.get_visible()
    assert set(view.contacts) == {'BANKX', 'ACME', 'JOHNDOE'}, 'CITY is not in it'
    shown, fold = rows(view)
    assert len(shown) == 2
    assert all('No details yet' in row.get_subtitle() for row in shown)
    assert buttons(shown[0]) == ['Add details']
    # John receives every document, so he waits at the end.
    assert view.contacts['JOHNDOE'].name in fold.get_subtitle()
    assert not fold.get_expanded()


def test_the_list_follows_the_documents(view, clean_view):
    projects = clean_view.service('projects')
    projects.store.add('HOUSE', [CITY])
    clean_view.pump(0.2)
    assert 'CITY' in view.contacts
    # A document under its task is still one of the project.
    project = projects.get('HOUSE')
    task = project.add_task('Permit')
    projects.store.save(project)
    projects.store.link('HOUSE', task.id, CITY)
    clean_view.pump(0.2)
    assert 'CITY' in view.contacts
    projects.store.remove('HOUSE', [BANK, ACME, CITY])
    clean_view.pump(0.2)
    assert not view.contacts_group.get_visible()


def test_a_saved_contact_shows_at_once(view, contacts, clean_view):
    save(contacts, clean_view, key='BANKX', fn='Bank & Sons',
         phones='089 123', emails='info@bank.test')
    row = next(row for row in rows(view)[0] if 'Sons' in row.get_title())
    assert row.get_title() == 'Bank &amp; Sons'
    assert '089 123 · info@bank.test' in row.get_subtitle()
    assert buttons(row) == ['Write']


def test_the_editor_opens_from_the_row(view, contacts, monkeypatch):
    opened = []
    monkeypatch.setattr(contacts, 'open_editor', lambda *args: opened.append(args))
    act(view, 'contact-edit', 'ACME')
    assert opened == [('ACME', view.contacts['ACME'].description)]


def test_a_click_opens_the_details_or_the_editor(view, contacts, clean_view, monkeypatch):
    opened = []
    monkeypatch.setattr(contacts, 'open_editor', opened.append)
    act(view, 'contact-details', 'ACME')
    assert opened == ['ACME'], 'no details to read yet'
    save(contacts, clean_view, key='BANKX', phones='089 123')
    row = next(row for row in rows(view)[0] if '089 123' in row.get_subtitle())
    row.emit('activate')
    clean_view.pump(0.3)
    assert contacts._details.key == 'BANKX' and opened == ['ACME']
    contacts._details.close()
    clean_view.pump(0.2)


def test_write_opens_the_mail_program(view, contacts, clean_view, monkeypatch):
    save(contacts, clean_view, key='BANKX', emails='a+b?c@bank.test')
    opened = []

    class Launcher:
        @staticmethod
        def new(uri):
            opened.append(uri)
            return Launcher()

        def launch(self, *_args):
            pass
    monkeypatch.setattr(Gtk, 'UriLauncher', Launcher)
    act(view, 'contact-write', 'BANKX')
    # Nothing in an address may add a subject or a body to the message.
    assert opened == ['mailto:a%2Bb%3Fc@bank.test']


def test_email_and_phone_are_copied(view, contacts, clean_view, monkeypatch):
    save(contacts, clean_view, key='BANKX', phones='089 123', emails='info@bank.test')
    copied = []
    monkeypatch.setattr(view, '_copy', copied.append)
    act(view, 'contact-copy-email', 'BANKX')
    act(view, 'contact-copy-phone', 'BANKX')
    assert copied == ['info@bank.test', '089 123']


def test_its_documents_in_this_project_and_no_others(view, clean_view):
    act(view, 'contact-show', 'JOHNDOE')
    clean_view.wait_until(lambda: set(clean_view.displayed()) == {BANK, ACME},
                          message='CITY is his too, but not in the project')


def test_the_fold_stays_open_while_the_page_changes(view, contacts, clean_view):
    rows(view)[1].set_expanded(True)
    save(contacts, clean_view, key='ACME', fn='Acme')
    assert rows(view)[1].get_expanded()


def test_a_change_elsewhere_keeps_the_rows(view, clean_view):
    before = rows(view)[0][0]
    projects = clean_view.service('projects')
    project = projects.get('HOUSE')
    project.add_task('Call them')
    projects.store.save(project)
    clean_view.pump(0.2)
    assert rows(view)[0][0] is before


def test_turning_the_plugin_off_takes_the_section_away(view, clean_view):
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('contactbook')
    system.unload_plugin(info)
    clean_view.pump(0.3)
    assert not view.contacts_group.get_visible()
    assert system.load_plugin(info)
    clean_view.pump(0.3)
    assert view.contacts_group.get_visible()


def test_the_contacts_fit_a_phone(view, contacts, clean_view):
    save(contacts, clean_view, key='BANKX', fn='A bank with quite a long name ' * 3,
         phones='+49 89 123 456 789', emails='a.long.address@a-long-domain.test')
    rows(view)[1].set_expanded(True)
    clean_view.pump(0.3)
    page = clean_view.service('projects').page
    assert page.measure(Gtk.Orientation.HORIZONTAL, -1).minimum <= 360
