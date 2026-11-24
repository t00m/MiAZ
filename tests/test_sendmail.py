#!/usr/bin/python3

"""What MiAZSendMail builds before it starts the mail client (spec 002).

`mailout` lives under the plugin directory, which is not on the default path,
so the test inserts it the way the plugin system does at runtime. Nothing here
needs a display: the package holds no GTK.

Tests that fail today carry a strict xfail naming the task of
docs/specs/changes/002 that makes them pass; that task removes the marker.
"""

import ast
import configparser
import os
import sys
from types import SimpleNamespace

import gi
import pytest

# body() reads document_names_text from the actions service, which imports
# GTK and Adw, so the versions are set first, as tests/test_actions.py does.
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(ROOT, 'data', 'resources', 'plugins', 'MiAZSendMail')



@pytest.fixture(autouse=True)
def _plugin_path():
    if PLUGIN_DIR not in sys.path:
        sys.path.insert(0, PLUGIN_DIR)


def doc(name, concept='Q1_invoice', sentby='BANK', sentto='ME'):
    """The MiAZItem fields the plugin reads."""
    return SimpleNamespace(id=name, subtitle=concept,
                           sentby_id=sentby, sentto_id=sentto)


A = '20240315-ES-HOU-BANK-INV-Q1_invoice-ME.pdf'
B = '20240401-ES-HOU-BANK-INV-Q2_invoice-ME.pdf'


# AC-2.1

def test_command_attaches_every_document():
    from mailout import compose
    argv = compose.build_command(['/repo/a.pdf', '/repo/b.pdf'],
                                 'Subject', 'Body', recipients=['x@example.org'])
    assert argv == ['xdg-email', '--utf8',
                    '--subject', 'Subject', '--body', 'Body',
                    '--attach', '/repo/a.pdf', '--attach', '/repo/b.pdf',
                    'x@example.org']


# AC-2.2

def test_awkward_names_stay_one_argument():
    from mailout import compose
    path = "/repo/20240315-ES-HOU-BANK-INV-a, b 'c'-ME.pdf"
    argv = compose.build_command([path], 'S', 'B')
    assert argv.count(path) == 1
    assert argv[argv.index(path) - 1] == '--attach'


# AC-2.3a

def test_no_recipient_adds_no_argument():
    from mailout import compose
    argv = compose.build_command(['/repo/a.pdf'], 'S', 'B')
    assert argv[-2:] == ['--attach', '/repo/a.pdf']
    assert '' not in argv
    assert None not in argv


def test_several_recipients_each_one_argument_once():
    from mailout import compose
    argv = compose.build_command(['/repo/a.pdf'], 'S', 'B',
                                 recipients=['a@example.org', 'b@example.org',
                                             'a@example.org', ''])
    assert argv[-4:] == ['--attach', '/repo/a.pdf', 'a@example.org', 'b@example.org']


# AC-3.1

def test_candidates_list_every_address():
    from mailout import compose
    items = [doc(A, sentby='BANK', sentto='ACCOUNTANT'),
             doc(B, sentby='BANK', sentto='ACCOUNTANT')]
    contacts = {'ACCOUNTANT': ('Ana Accountant', ['ana@work.org', 'ana@home.org']),
                'BANK': ('The Bank', ['help@bank.example'])}
    found = compose.candidates(items, contacts)
    assert [(c.key, c.address, c.roles) for c in found] == [
        ('ACCOUNTANT', 'ana@work.org', ('recipient',)),
        ('ACCOUNTANT', 'ana@home.org', ('recipient',)),
        ('BANK', 'help@bank.example', ('sender',)),
    ]
    assert found[0].name == 'Ana Accountant'


# AC-3.2

def test_a_key_in_both_fields_is_listed_once():
    from mailout import compose
    items = [doc(A, sentby='ANA', sentto='ME'), doc(B, sentby='BANK', sentto='ANA')]
    contacts = {'ANA': ('Ana', ['ana@example.org'])}
    found = compose.candidates(items, contacts)
    assert [(c.key, c.roles) for c in found] == [('ANA', ('recipient', 'sender'))]


def test_keys_without_a_contact_or_an_address_give_no_candidate():
    from mailout import compose
    items = [doc(A, sentby='BANK', sentto='ME')]
    assert compose.candidates(items, {'ME': ('Me', [])}) == []
    assert compose.candidates(items, {}) == []


# Spec 003: the people of a key. A contact may be a list of (name, addresses),
# the organisation first, then each person as "Person, Organisation".

T8 = pytest.mark.xfail(strict=True, reason='spec 003 T-8: people in Send to')

ENPAL_PEOPLE = [('Enpal', ['info@enpal.example']),
                ('Arwa Mohamed, Enpal', ['arwa@enpal.example']),
                ('Bob Smith, Enpal', ['bob@enpal.example'])]


# spec 003 AC-13.1

@T8
def test_candidates_list_each_person():
    from mailout import compose
    found = compose.candidates([doc(A, sentby='ENPAL', sentto='ME')],
                               {'ENPAL': ENPAL_PEOPLE})
    assert [(c.key, c.name, c.address, c.roles) for c in found] == [
        ('ENPAL', 'Enpal', 'info@enpal.example', ('sender',)),
        ('ENPAL', 'Arwa Mohamed, Enpal', 'arwa@enpal.example', ('sender',)),
        ('ENPAL', 'Bob Smith, Enpal', 'bob@enpal.example', ('sender',)),
    ]


# spec 003 AC-14.1

@T8
def test_people_keep_the_recipient_first_order():
    from mailout import compose
    contacts = {'ENPAL': ENPAL_PEOPLE,
                'ZETA': [('Zeta Power', []),
                         ('Zoe Ward, Zeta Power', ['zoe@zeta.example'])]}
    found = compose.candidates([doc(A, sentby='ENPAL', sentto='ZETA')], contacts)
    assert [c.name for c in found] == ['Zoe Ward, Zeta Power', 'Enpal',
                                       'Arwa Mohamed, Enpal', 'Bob Smith, Enpal']
    assert found[0].roles == ('recipient',)


# AC-5.1

def test_subject_of_one_document():
    from mailout import compose
    assert compose.subject([doc(A, concept='Q1_invoice')]) == 'Q1 invoice'


# AC-5.2

def test_subject_of_several_documents():
    from mailout import compose
    assert compose.subject([doc(A), doc(B), doc('c.pdf')]) == '3 documents'


# AC-5.3

def test_body_lists_the_names():
    from mailout import compose
    assert compose.body([doc(B), doc(A)]) == f'{B}\n{A}'


# The size check behind R-11.

def test_size_threshold_is_25_megabytes():
    from mailout import compose
    assert compose.LARGE == 25 * 1024 * 1024
    assert compose.total_size([10, 20, 30]) == 60
    assert not compose.is_large([compose.LARGE])
    assert compose.is_large([compose.LARGE, 1])


# AC-8.2

def test_exit_status_reasons():
    from mailout import compose
    reasons = {status: compose.exit_reason(status, 'boom')
               for status in (2, 3, 4, 9)}
    assert len(set(reasons.values())) == 4
    assert '9' in reasons[9] and 'boom' in reasons[9]
    for status in (2, 3, 4):
        assert 'boom' not in reasons[status]


# AC-13.1

NETWORK_MODULES = {'smtplib', 'imaplib', 'poplib', 'http.client', 'urllib.request',
                   'socket', 'ssl'}


def _plugin_sources():
    for folder, _dirs, files in os.walk(PLUGIN_DIR):
        for name in files:
            if name.endswith('.py'):
                yield os.path.join(folder, name)


def test_no_network_and_no_secrets():
    sources = list(_plugin_sources())
    assert sources, 'the plugin has no Python file yet'
    offenders = []
    for path in sources:
        with open(path, encoding='utf-8') as handle:
            text = handle.read()
        tree = ast.parse(text)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f'{node.module}.{a.name}' for a in node.names]
            for name in names:
                if name in NETWORK_MODULES or name.startswith('MiAZ.backend.secrets'):
                    offenders.append(f'{os.path.relpath(path, ROOT)}: {name}')
        if "get_service('secrets')" in text:
            offenders.append(f'{os.path.relpath(path, ROOT)}: secrets service')
    assert offenders == []


def test_compose_imports_no_toolkit():
    from mailout import compose
    with open(compose.__file__, encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
            imported.update(f'{node.module}.{a.name}' for a in node.names)
    gui = {'gi.repository.Gtk', 'gi.repository.Adw', 'gi.repository.Gdk'}
    assert not imported & gui


# AC-3.6, and the category pair of R-1

def _plugin_file():
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read(os.path.join(PLUGIN_DIR, 'sendmail.plugin'), encoding='utf-8')
    return parser['Plugin']


def _plugin_info():
    with open(os.path.join(PLUGIN_DIR, 'sendmail.py'), encoding='utf-8') as handle:
        tree = ast.parse(handle.read())
    for node in tree.body:
        if (isinstance(node, ast.Assign)
                and any(getattr(t, 'id', None) == 'plugin_info' for t in node.targets)):
            return {k.value: v for k, v in zip(node.value.keys, node.value.values)}
    raise AssertionError('no plugin_info in sendmail.py')


def test_no_dependencies():
    assert 'Dependencies' not in _plugin_file()
    assert 'Dependencies' not in _plugin_info()


def test_documents_export_in_both_halves():
    section = _plugin_file()
    info = _plugin_info()
    assert (section['Category'], section['Subcategory']) == ('Documents', 'Export')
    assert (info['Category'].value, info['Subcategory'].value) == ('Documents', 'Export')
    assert section['Name'] == info['Name'].value == 'MiAZSendMail'
    assert section['MenuEntry-send'] == 'Send by email…'
