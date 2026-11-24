# File: store.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: One vCard file per person key, and the import and export of them

import os
import re
import glob
import unicodedata
from dataclasses import dataclass, field

from contacts import vcard
from contacts.model import Contact

EXTENSION = '.vcf'

# What a key is made of once a name has been folded down to it.
KEY_CHARS = re.compile(r'[^A-Z0-9]')

# The key a card with no usable name gets, before any collision suffix.
FALLBACK_KEY = 'CONTACT'


@dataclass
class ImportResult:
    """What one import did, so the user can be told in one line."""
    added: list = field(default_factory=list)
    updated: list = field(default_factory=list)
    failed: list = field(default_factory=list)

    @property
    def total(self):
        return len(self.added) + len(self.updated)


def mint_key(name, taken, valid_key=None):
    """A key for a card that arrived without one, unique among those taken.

    With valid_key given, the result is shaped like util.valid_key would shape
    it, so a minted key and one typed by hand never diverge for the same name.
    """
    folded = unicodedata.normalize('NFKD', str(name or ''))
    stripped = ''.join(char for char in folded if not unicodedata.combining(char))
    if valid_key is not None:
        base = valid_key(stripped).upper() or FALLBACK_KEY
    else:
        base = KEY_CHARS.sub('', stripped.upper()) or FALLBACK_KEY
    base = base[:32]
    if base not in taken:
        return base
    number = 2
    while f'{base}{number}' in taken:
        number += 1
    return f'{base}{number}'


def _same_person(one, other):
    """Two people are the same by UID when both have one, else by name."""
    if one.uid and other.uid:
        return one.uid == other.uid
    name = one.person_name().strip().lower()
    return bool(name) and name == other.person_name().strip().lower()


def _is_organisation(card, contact, description, existing):
    """Whether an imported card is the organisation card of its key.

    It says so (KIND:org), or its name is its company's, or its name is the
    description the documents use for the key. A card that is the existing
    organisation card again, by UID or by name, is it too, so importing a
    file twice does not turn the organisation into one of its own people.
    """
    kind = card.get('KIND')
    if kind is not None and kind.text().strip().lower() == 'org':
        return True
    name = contact.fn.strip().lower()
    if not name:
        return False
    if contact.org and name == contact.org.strip().lower():
        return True
    if description and name == description.strip().lower():
        return True
    if existing is not None:
        if contact.uid and existing.uid:
            return contact.uid == existing.uid
        return name == existing.fn.strip().lower()
    return False


def merge_cards(existing, members, description=''):
    """One key's contact after importing members, a list of (card, contact).

    The organisation card is the first member that is one; else the existing
    contact stays, and a key with none takes the first member. Every other
    member is a person: it replaces the person it matches or is appended.
    """
    organisation = next((contact for card, contact in members
                         if _is_organisation(card, contact, description, existing)), None)
    if organisation is not None:
        organisation.people = list(existing.people) if existing is not None else []
    elif existing is not None:
        organisation = existing
    else:
        organisation = members[0][1]
        organisation.people = []
    for _card, contact in members:
        if contact is organisation:
            continue
        contact.people = []
        for position, person in enumerate(organisation.people):
            if _same_person(person, contact):
                organisation.people[position] = contact
                break
        else:
            organisation.people.append(contact)
    return organisation


class ContactStore:
    """Every contact of one repository, one file per person key."""

    def __init__(self, data_dir, log=None):
        self.data_dir = data_dir
        self.log = log
        self._contacts = None
        self._broken = {}
        os.makedirs(self.data_dir, exist_ok=True)

    def path_for(self, key):
        # An imported key is untrusted, so only a bare filename may pass.
        if not key or key.startswith('.') or os.path.basename(key) != key:
            raise ValueError(f"'{key}' is not a usable contact key")
        return os.path.join(self.data_dir, f'{key}{EXTENSION}')

    def load(self, force=False):
        """Every contact on disk, read once and remembered.

        The first card of a file is the contact and every other card one of
        its people. A card that cannot be read is reported and left out; the
        cards around it are kept.
        """
        if self._contacts is not None and not force:
            return self._contacts
        contacts = {}
        self._broken = {}
        for path in sorted(glob.glob(os.path.join(self.data_dir, f'*{EXTENSION}'))):
            key = os.path.basename(path)[:-len(EXTENSION)]
            try:
                with open(path, encoding='utf-8') as handle:
                    cards = vcard.parse(handle.read())
                if not cards:
                    raise ValueError('no card in the file')
            except (OSError, ValueError, UnicodeError) as error:
                self._broken[key] = str(error)
                if self.log is not None:
                    self.log.warning(f"Contact '{key}' could not be read: {error}")
                continue
            read = []
            for position, card in enumerate(cards, start=1):
                try:
                    read.append(Contact.from_card(card, key=key))
                except (ValueError, UnicodeError, IndexError, TypeError) as error:
                    self._broken[key] = f'card {position}: {error}'
                    if self.log is not None:
                        self.log.warning(f"Card {position} of '{os.path.basename(path)}' "
                                         f"could not be read: {error}")
            if read:
                contact = read[0]
                contact.people = read[1:]
                contacts[key] = contact
        self._contacts = contacts
        return contacts

    def keys(self):
        return sorted(self.load())

    def get(self, key):
        return self.load().get(key)

    def broken(self):
        self.load()
        return dict(self._broken)

    def save(self, contact):
        """Write one contact, atomically, and return where it went."""
        path = self.path_for(contact.key)
        temporary = f'{path}.tmp'
        text = vcard.serialize(contact.to_cards())
        with open(temporary, 'w', encoding='utf-8', newline='') as handle:
            handle.write(text)
        os.replace(temporary, path)
        self.load()[contact.key] = contact
        return path

    def delete(self, key):
        """Remove one contact. The person stays in the vocabulary."""
        path = self.path_for(key)
        if not os.path.exists(path):
            return False
        os.unlink(path)
        self.load().pop(key, None)
        return True

    def import_file(self, path, known_names=None, valid_key=None):
        """Read a file of cards into the store, matching each to a key.

        Cards are grouped by key and each key is saved once: one card can be
        its organisation card and every other card is one of its people.
        """
        result = ImportResult()
        names = {name.lower(): key for name, key in (known_names or {}).items()}
        descriptions = {key: name for name, key in (known_names or {}).items()}
        try:
            with open(path, encoding='utf-8', errors='replace') as handle:
                cards = vcard.parse(handle.read())
        except OSError as error:
            if self.log is not None:
                self.log.error(f"Could not read '{path}': {error}")
            result.failed.append(os.path.basename(path))
            return result
        grouped = {}
        for card in cards:
            try:
                contact = Contact.from_card(card)
                key = contact.key
                name = (card.get('FN').text() if card.get('FN') else '')
                if not key:
                    key = names.get(name.lower(), '')
                if not key and contact.org:
                    # A card from another address book names its company in
                    # ORG; that finds the key when the person's name does not.
                    key = names.get(contact.org.lower(), '')
                if not key:
                    taken = set(self.load()) | set(names.values()) | set(grouped)
                    key = mint_key(name, taken, valid_key=valid_key)
                self.path_for(key)
                contact.key = key
                grouped.setdefault(key, []).append((card, contact))
            except (ValueError, OSError, UnicodeError) as error:
                if self.log is not None:
                    self.log.warning(f"A card could not be imported: {error}")
                result.failed.append(str(error))
        for key, members in grouped.items():
            try:
                existing = self.load().get(key)
                merged = merge_cards(existing, members, descriptions.get(key, ''))
                self.save(merged)
                (result.updated if existing is not None else result.added).append(key)
            except (ValueError, OSError, UnicodeError) as error:
                if self.log is not None:
                    self.log.warning(f"The cards of '{key}' could not be imported: {error}")
                result.failed.append(str(error))
        return result

    def export_file(self, path, keys=None):
        """Write contacts, people included, as one file of cards.

        Returns how many contacts were written, not how many cards.
        """
        contacts = self.load()
        chosen = [key for key in (sorted(keys) if keys is not None else sorted(contacts))
                  if key in contacts]
        cards = [card for key in chosen for card in contacts[key].to_cards()]
        with open(path, 'w', encoding='utf-8', newline='') as handle:
            handle.write(vcard.serialize(cards))
        return len(chosen)
