"""Send by email, driven in the running application (spec 002).

`xdg-email` is replaced by a stub on PATH that writes the arguments it got to a
JSON file and exits with the status the test chose. Gio.Subprocess reads the
environment when it spawns, so the plugin needs no seam for this.

What the plugin exposes to these tests, and the tasks of
docs/specs/changes/002 hold it to:

- the widget key 'plugin-sendmail-button', the Actions bar button;
- the plugin object, under 'plugin-MiAZSendMail', with send() as the menu action;
- the widget keys 'plugin-sendmail-size-question' and 'plugin-sendmail-sendto'
  for the two dialogs it asks with, and, inside Send to,
  'plugin-sendmail-sendto-<n>' for the check button of the n-th address,
  counted from 0 in the order listed. None is ticked to begin with.

Tests that fail today carry a strict xfail naming the task that makes them
pass; that task removes the marker.
"""

import json
import os
import sys

import pytest

from MiAZ.backend.plugins import plugin_data_dir


MORTGAGE = '20260612-ES-FIN-BANKX-INV-mortgage-JOHNDOE.pdf'
ELECTRICITY = '20260505-ES-HOU-ACME-INV-electricity-JOHNDOE.pdf'
PERMIT = '20240101-DE-ADM-CITY-NTF-permit-JOHNDOE.pdf'

STUB = '''#!/usr/bin/env python3
import json, os, sys
with open(os.environ['MIAZ_STUB_ARGS'], 'w', encoding='utf-8') as handle:
    json.dump(sys.argv[1:], handle)
sys.stderr.write(os.environ.get('MIAZ_STUB_STDERR', ''))
sys.exit(int(os.environ.get('MIAZ_STUB_STATUS', '0')))
'''


class Stub:
    """The fake xdg-email and what it was called with."""

    def __init__(self, folder, monkeypatch):
        self.bin = folder / 'bin'
        self.bin.mkdir()
        script = self.bin / 'xdg-email'
        script.write_text(STUB, encoding='utf-8')
        script.chmod(0o755)
        self.record = folder / 'args.json'
        self.monkeypatch = monkeypatch
        monkeypatch.setenv('PATH', f"{self.bin}{os.pathsep}{os.environ['PATH']}")
        monkeypatch.setenv('MIAZ_STUB_ARGS', str(self.record))
        self.exit_with(0)

    def exit_with(self, status, stderr=''):
        self.monkeypatch.setenv('MIAZ_STUB_STATUS', str(status))
        self.monkeypatch.setenv('MIAZ_STUB_STDERR', stderr)

    def called(self):
        return self.record.exists()

    def args(self):
        return json.loads(self.record.read_text(encoding='utf-8'))

    def forget(self):
        if self.record.exists():
            self.record.unlink()


class Spy:
    """Records calls to one dialogs service method instead of showing them."""

    def __init__(self):
        self.calls = []

    def __call__(self, *args, **kwargs):
        self.calls.append(kwargs or {'args': args})


@pytest.fixture
def stub(tmp_path, monkeypatch):
    return Stub(tmp_path, monkeypatch)


@pytest.fixture
def spies(clean_view, monkeypatch):
    srvdlg = clean_view.service('dialogs')
    found = {'error': Spy(), 'toast': Spy()}
    monkeypatch.setattr(srvdlg, 'show_error', found['error'])
    monkeypatch.setattr(srvdlg, 'show_toast', found['toast'])
    return found


def _load(clean_view, module, name):
    system = clean_view.service('plugin-system')
    info = system.get_plugin_info(module)
    assert info is not None, f'the {name} plugin was not found'
    assert system.load_plugin(info), f'the {name} plugin did not load'
    clean_view.wait_until(lambda: clean_view.widget(f'plugin-{name}') is not None,
                          message=f'{name} registers itself')
    return info


@pytest.fixture
def sendmail(clean_view):
    """The plugin, loaded for one test and unloaded afterwards."""
    info = _load(clean_view, 'sendmail', 'MiAZSendMail')
    yield clean_view.widget('plugin-MiAZSendMail')
    for key in ('plugin-sendmail-sendto', 'plugin-sendmail-size-question'):
        dialog = clean_view.widget(key)
        if dialog is not None:
            dialog.close()
            clean_view.app.remove_widget(key)
    clean_view.select_documents()
    clean_view.service('plugin-system').unload_plugin(info)
    clean_view.pump(0.3)


def _contacts(clean_view, sandbox, cards):
    """MiAZContacts loaded, with one vCard per (key, name, addresses)."""
    folder = plugin_data_dir(sandbox['Alpha'], 'MiAZContacts')
    os.makedirs(folder, exist_ok=True)
    written = []
    for card in cards:
        key, name, emails = card[:3]
        # A fourth item lists the people of the key, (name, emails) each, as
        # further cards in the same file (spec 003).
        people = card[3] if len(card) > 3 else []
        path = os.path.join(folder, f'{key}.vcf')
        lines = []
        for one_name, one_emails in [(name, emails)] + list(people):
            lines += ['BEGIN:VCARD', 'VERSION:4.0', f'FN:{one_name}']
            lines += [f'EMAIL:{email}' for email in one_emails]
            lines += [f'X-MIAZ-KEY:{key}', 'END:VCARD']
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('\r\n'.join(lines) + '\r\n')
        written.append(path)
    info = _load(clean_view, 'contactbook', 'MiAZContacts')
    yield
    clean_view.service('plugin-system').unload_plugin(info)
    clean_view.pump(0.3)
    for path in written:
        os.remove(path)


@pytest.fixture
def contacts(clean_view, sandbox):
    """ACME (a sender) with one address, JOHNDOE (the recipient) with two."""
    yield from _contacts(clean_view, sandbox, [
        ('ACME', 'Acme Power', ['bills@acme.example']),
        ('JOHNDOE', 'John Doe', ['john@home.example', 'john@work.example'])])


@pytest.fixture
def contacts_without_addresses(clean_view, sandbox):
    """JOHNDOE has a contact but no address; BANKX has no contact at all."""
    yield from _contacts(clean_view, sandbox, [('JOHNDOE', 'John Doe', [])])


@pytest.fixture
def contacts_with_people(clean_view, sandbox):
    """ACME with its own address and two people, each with one."""
    yield from _contacts(clean_view, sandbox, [
        ('ACME', 'Acme Power', ['bills@acme.example'],
         [('Ann Lee', ['ann@acme.example']), ('Ben Ode', ['ben@acme.example'])])])


def _path(sandbox, name):
    return os.path.join(sandbox['Alpha'], name)


def _attachments(argv):
    return [argv[i + 1] for i, value in enumerate(argv) if value == '--attach']


def _send(clean_view, plugin):
    plugin.send()
    clean_view.pump(0.3)


def _wait_for_call(clean_view, stub):
    clean_view.wait_until(stub.called, timeout=10, message='xdg-email was run')
    clean_view.pump(0.2)


# AC-1.2

def test_button_follows_the_selection(clean_view, sendmail):
    button = clean_view.widget('plugin-sendmail-button')
    assert button is not None, 'the Actions bar has no Send by email button'
    clean_view.select_documents()
    assert not button.get_visible()
    clean_view.select_documents(MORTGAGE, ELECTRICITY)
    assert button.get_visible()
    clean_view.select_documents()
    assert not button.get_visible()


# AC-1.4

def test_button_and_menu_do_the_same(clean_view, sendmail, stub, spies):
    clean_view.select_documents(MORTGAGE)
    clean_view.widget('plugin-sendmail-button').emit('clicked')
    _wait_for_call(clean_view, stub)
    from_button = stub.args()
    stub.forget()
    _send(clean_view, sendmail)
    _wait_for_call(clean_view, stub)
    assert stub.args() == from_button


# AC-2.3

def test_send_hands_the_selection_to_the_client(clean_view, sendmail, stub, spies,
                                               sandbox):
    clean_view.select_documents(MORTGAGE, PERMIT)
    shown = [doc for doc in clean_view.displayed() if doc in (MORTGAGE, PERMIT)]
    _send(clean_view, sendmail)
    _wait_for_call(clean_view, stub)
    argv = stub.args()
    assert argv[:2] == ['--utf8', '--subject']
    assert _attachments(argv) == [_path(sandbox, doc) for doc in shown]


# AC-3.3

def test_chosen_address_is_used(clean_view, sendmail, contacts, stub, spies):
    clean_view.select_documents(ELECTRICITY)
    _send(clean_view, sendmail)
    dialog = clean_view.widget('plugin-sendmail-sendto')
    assert dialog is not None, 'Send to was not asked'
    checks = [clean_view.widget(f'plugin-sendmail-sendto-{n}') for n in range(3)]
    assert not any(check.get_active() for check in checks)
    # Recipient rows first: JOHNDOE's two addresses, then ACME. Ticking one
    # leaves the others as they are, so two can be chosen together.
    checks[1].set_active(True)
    checks[2].set_active(True)
    assert checks[1].get_active() and checks[2].get_active()
    dialog.emit('response', 'apply')
    _wait_for_call(clean_view, stub)
    assert stub.args()[-2:] == ['john@work.example', 'bills@acme.example']

    stub.forget()
    _send(clean_view, sendmail)
    clean_view.widget('plugin-sendmail-sendto').emit('response', 'apply')
    _wait_for_call(clean_view, stub)
    assert stub.args()[-2] == '--attach', 'nothing ticked adds no recipient'


# AC-3.4

def test_cancel_starts_nothing(clean_view, sendmail, contacts, stub, spies):
    clean_view.select_documents(ELECTRICITY)
    _send(clean_view, sendmail)
    clean_view.widget('plugin-sendmail-sendto').emit('response', 'cancel')
    clean_view.pump(1.0)
    assert not stub.called()


# AC-3.5

def test_contacts_disabled_reads_nothing(clean_view, sendmail, stub, spies, sandbox):
    folder = plugin_data_dir(sandbox['Alpha'], 'MiAZContacts')
    os.makedirs(folder, exist_ok=True)
    card = os.path.join(folder, 'ACME.vcf')
    with open(card, 'w', encoding='utf-8') as handle:
        handle.write('BEGIN:VCARD\r\nVERSION:4.0\r\nFN:Acme\r\n'
                     'EMAIL:bills@acme.example\r\nEND:VCARD\r\n')
    try:
        assert clean_view.widget('plugin-MiAZContacts') is None
        clean_view.select_documents(ELECTRICITY)
        _send(clean_view, sendmail)
        assert clean_view.widget('plugin-sendmail-sendto') is None
        _wait_for_call(clean_view, stub)
        assert stub.args()[-2] == '--attach'
    finally:
        os.remove(card)


# AC-4.1

def test_no_address_skips_the_dialog(clean_view, sendmail, contacts_without_addresses,
                                     stub, spies):
    clean_view.select_documents(MORTGAGE)
    _send(clean_view, sendmail)
    assert clean_view.widget('plugin-sendmail-sendto') is None
    _wait_for_call(clean_view, stub)
    assert stub.args()[-2] == '--attach'


# AC-6.1

def test_nothing_selected_starts_nothing(clean_view, sendmail, stub, spies):
    clean_view.select_documents()
    _send(clean_view, sendmail)
    clean_view.pump(1.0)
    assert not stub.called()


# AC-7.1

def test_missing_file_is_named(clean_view, sendmail, stub, spies, sandbox):
    clean_view.select_documents(PERMIT)
    path = _path(sandbox, PERMIT)
    hidden = path + '.away'
    os.rename(path, hidden)
    try:
        sendmail.send()
    finally:
        os.rename(hidden, path)
    clean_view.pump(1.0)
    assert not stub.called()
    assert len(spies['error'].calls) == 1
    assert PERMIT in json.dumps(spies['error'].calls[0])


# AC-8.1

def test_client_that_does_not_start_is_reported(clean_view, sendmail, stub, spies):
    stub.exit_with(3)
    clean_view.select_documents(MORTGAGE)
    _send(clean_view, sendmail)
    _wait_for_call(clean_view, stub)
    clean_view.wait_until(lambda: spies['error'].calls, timeout=10,
                          message='the failure is reported')
    assert 'The mail client did not start' in json.dumps(spies['error'].calls[0])
    assert spies['toast'].calls == []


# AC-9.1

def test_no_xdg_email(clean_view, sendmail, stub, spies, tmp_path, monkeypatch):
    empty = tmp_path / 'empty'
    empty.mkdir()
    monkeypatch.setenv('PATH', str(empty))
    clean_view.select_documents(MORTGAGE)
    _send(clean_view, sendmail)
    clean_view.pump(0.5)
    assert not stub.called()
    assert len(spies['error'].calls) == 1
    assert 'xdg-utils' in json.dumps(spies['error'].calls[0])


# AC-11.1

def test_large_attachments_ask_first(clean_view, sendmail, stub, spies, monkeypatch):
    compose = sys.modules['mailout.compose']
    monkeypatch.setattr(compose, 'LARGE', 1)
    clean_view.select_documents(MORTGAGE)
    _send(clean_view, sendmail)
    question = clean_view.widget('plugin-sendmail-size-question')
    assert question is not None, 'the size was not asked about'
    question.emit('response', 'cancel')
    clean_view.pump(1.0)
    assert not stub.called()

    _send(clean_view, sendmail)
    clean_view.widget('plugin-sendmail-size-question').emit('response', 'apply')
    _wait_for_call(clean_view, stub)


# AC-12.1

def test_toast_after_opening(clean_view, sendmail, stub, spies):
    clean_view.select_documents(MORTGAGE, ELECTRICITY, PERMIT)
    _send(clean_view, sendmail)
    _wait_for_call(clean_view, stub)
    clean_view.wait_until(lambda: spies['toast'].calls, timeout=10,
                          message='the toast')
    assert 'Opened a new message with 3 documents' in json.dumps(spies['toast'].calls)
    assert spies['error'].calls == []


# Spec 003 AC-13.2

T8 = pytest.mark.xfail(strict=True, reason='spec 003 T-8: people in Send to')


@T8
def test_two_people_of_one_sender(clean_view, sendmail, contacts_with_people, stub, spies):
    clean_view.select_documents(ELECTRICITY)
    _send(clean_view, sendmail)
    dialog = clean_view.widget('plugin-sendmail-sendto')
    assert dialog is not None, 'Send to was not asked'
    # The organisation's address first, then Ann Lee, then Ben Ode.
    clean_view.widget('plugin-sendmail-sendto-1').set_active(True)
    clean_view.widget('plugin-sendmail-sendto-2').set_active(True)
    dialog.emit('response', 'apply')
    _wait_for_call(clean_view, stub)
    assert stub.args()[-2:] == ['ann@acme.example', 'ben@acme.example']
