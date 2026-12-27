# File: reach.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: What can be copied, opened or written to in a contact, no GTK

from contacts import iban as ibanlib


def known(contact):
    """Whether there is anything to read about this contact."""
    return contact is not None and not contact.is_empty()


def first(entries):
    """The preferred value of a kind, else the first one, else ''."""
    entries = [entry for entry in entries if entry.value]
    return next((entry.value for entry in entries if entry.pref),
                entries[0].value if entries else '')


def _cards(contact):
    """The contact, then its people: a company without a number of its own is
    reached through them."""
    return [contact, *contact.people]


def emails(contact):
    """Every address to write to, once, as (person, address). The contact's own
    come first, with no person."""
    found, seen = [], set()
    for card in _cards(contact):
        person = '' if card is contact else card.person_name()
        for entry in card.emails:
            address = entry.value.strip()
            if address and address.casefold() not in seen:
                seen.add(address.casefold())
                found.append((person, address))
    return found


def address_text(address):
    """An address as on an envelope, one part per line."""
    return '\n'.join(address.lines())


def main_values(contact):
    """The value of each kind the Copy menu offers, only the kinds it has."""
    cards = _cards(contact)
    addresses = [one for one in contact.addresses if one.lines()]
    addresses.sort(key=lambda one: not one.pref)
    values = {
        'email': next(filter(None, (first(one.emails) for one in cards)), ''),
        'phone': next(filter(None, (first(one.phones) for one in cards)), ''),
        'address': address_text(addresses[0]) if addresses else '',
        # Without spaces, the form a bank asks for.
        'iban': next(filter(None, (ibanlib.normalise(one.iban)
                                   for one in contact.accounts)), ''),
    }
    return {kind: value for kind, value in values.items() if value}


def as_text(contact):
    """All the details as plain text, to paste in a letter or a message."""
    blocks = []
    for card in _cards(contact):
        name = contact.display_name() if card is contact else card.person_name()
        lines = [name]
        if card is contact and card.org != name:
            lines.append(card.org)
        lines.append(card.title)
        lines += [address_text(one) for one in card.addresses]
        for entries in (card.phones, card.emails, card.urls, card.socials):
            lines += [entry.value for entry in entries]
        for account in card.accounts:
            lines += [account.holder, ibanlib.display(account.iban), account.bic]
        lines.append(card.note)
        blocks.append('\n'.join(line for line in lines if line))
    return '\n\n'.join(block for block in blocks if block)


def web_uri(value):
    """The address to open for a web page, or '' when it is not one.

    A contact can come from a file somebody else wrote: only web pages open,
    never a local file or a program.
    """
    value = value.strip()
    if not value or any(char.isspace() for char in value):
        return ''
    if value.lower().startswith(('http://', 'https://')):
        return value
    # A name such as example.org, or with a port or a path.
    host = value.split('/')[0]
    name, _colon, port = host.partition(':')
    if '.' in name.strip('.') and '@' not in host and (not port or port.isdigit()):
        return f'https://{value}'
    return ''
