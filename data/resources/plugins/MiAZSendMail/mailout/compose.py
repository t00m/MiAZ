"""
# File: compose.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The xdg-email command, its subject and body, the recipients, the size check

Pure Python: no GTK, no files read, no application. The plugin gathers the
selection, the contacts and the file sizes and asks this module what to run,
which is what makes all of it answerable in a test.
"""

from collections import namedtuple
from gettext import gettext as _
from gettext import ngettext

# Many mail servers refuse a message above this. Not a limit of MiAZ: the
# plugin asks before going on (R-11).
LARGE = 25 * 1024 * 1024

Candidate = namedtuple('Candidate', ['key', 'name', 'address', 'roles'])

RECIPIENT = 'recipient'
SENDER = 'sender'


def subject(items):
    """The concept of one document, with spaces, or how many there are."""
    if len(items) == 1:
        return items[0].subtitle.replace('_', ' ')
    count = len(items)
    return ngettext('{count} document', '{count} documents', count).format(count=count)


def body(items):
    """The attached file names, one per line, as Copy names writes them."""
    # Imported here so that loading this module does not load the toolkit;
    # the text itself has one definition, in the actions service.
    from MiAZ.frontend.desktop.services.actions import document_names_text
    return document_names_text(items)


def build_command(paths, subject, body, recipients=()):
    """The argv for xdg-email. A list, so no name is ever split or quoted.

    xdg-email takes each address as an argument of its own, after the
    options. An address given twice is passed once, in its first place.
    """
    argv = ['xdg-email', '--utf8', '--subject', subject, '--body', body]
    for path in paths:
        argv += ['--attach', path]
    for address in dict.fromkeys(recipients):
        if address:
            argv.append(address)
    return argv


def candidates(items, contacts):
    """Every address of every SentBy and SentTo key that has a contact.

    contacts maps a key to (name, [addresses]), or to a list of them: the
    organisation first, then each of its people. A key found in both fields
    is listed once, with both roles. Recipients come first, then by the name
    of the key's first entry; within a key the entries and their addresses
    keep their order.
    """
    roles = {}
    for item in items:
        for key, role in ((item.sentto_id, RECIPIENT), (item.sentby_id, SENDER)):
            if key not in contacts:
                continue
            found = roles.setdefault(key, [])
            if role not in found:
                found.append(role)

    def entries(key):
        value = contacts[key]
        return value if isinstance(value, list) else [value]

    def order(key):
        name = entries(key)[0][0]
        return (RECIPIENT not in roles[key], name.casefold(), key)

    result = []
    for key in sorted(roles, key=order):
        held = tuple(role for role in (RECIPIENT, SENDER) if role in roles[key])
        for name, addresses in entries(key):
            for address in addresses:
                if address:
                    result.append(Candidate(key, name, address, held))
    return result


def total_size(sizes):
    """The bytes the attachments add up to."""
    return sum(sizes)


def is_large(sizes):
    """True when the attachments go over LARGE."""
    return total_size(sizes) > LARGE


def exit_reason(status, stderr):
    """Why xdg-email ended with this status, in words (R-8)."""
    if status == 2:
        return _('One of the documents could not be read.')
    if status == 3:
        return _('No mail client is set up on this desktop.')
    if status == 4:
        return _('The mail client failed.')
    text = _('xdg-email ended with status {status}.').format(status=status)
    stderr = (stderr or '').strip()
    if stderr:
        text = f'{text}\n{stderr}'
    return text
