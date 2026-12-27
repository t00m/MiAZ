# File: parties.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The distinct senders and recipients of a set of documents

import unicodedata
from dataclasses import dataclass, field


@dataclass
class Party:
    """One person or organisation, and how the documents name it."""
    key: str
    description: str = ''
    sent: int = 0
    received: int = 0

    @property
    def total(self):
        return self.sent + self.received


@dataclass
class Summary:
    """One party of some documents, with what is needed to reach it."""
    key: str
    name: str
    description: str = ''
    documents: list = field(default_factory=list)
    phone: str = ''
    email: str = ''
    people: int = 0
    # Whether MiAZ has details of it at all.
    known: bool = False
    # Whether it receives more documents than it sends, in the repository.
    receives: bool = False


def sort_key(text):
    """Alphabetical the way a person reads it.

    Case folded, so Bank X and BANKX sort together rather than every capital
    coming before every small letter. Accents folded too: Ecole and École are
    the same word and belong next to each other, not one of them after Z.
    """
    decomposed = unicodedata.normalize('NFKD', text or '')
    unaccented = ''.join(c for c in decomposed if not unicodedata.combining(c))
    return unaccented.casefold()


def parties(items, name_of=None):
    """One entry per distinct party, in alphabetical order.

    A party that both sends and receives is one entry, not two: the cards are
    about people, and a person is not two people for having answered.

    `name_of` says what a card will call the party, so the order matches what
    is read on screen. A party with a contact record is shown under the name
    on the record, which is not always the description the documents use, and
    sorting on the description would then put the cards in an order the names
    on them do not explain. Without it the description is used.
    """
    found = {}
    for item in items:
        for key, description, sent in (
                (item.sentby_id, item.sentby_dsc, True),
                (item.sentto_id, item.sentto_dsc, False)):
            if not key:
                continue
            party = found.get(key)
            if party is None:
                party = Party(key=key, description=description or key)
                found[key] = party
            if sent:
                party.sent += 1
            else:
                party.received += 1
    if name_of is None:
        def name_of(party):
            return party.description
    # The key breaks a tie between two parties shown under the same name, so
    # the order is the same on every rebuild rather than however the dict fell.
    return sorted(found.values(),
                  key=lambda one: (sort_key(name_of(one)), one.key))


def documents_for(key, items):
    """The documents this party is named in, either way round."""
    names = {item.id for item in items
             if key in (item.sentby_id, item.sentto_id)}
    return sorted(names)


def _first(entries):
    """The preferred value of a kind, else the first one, else ''."""
    entries = [entry for entry in entries if entry.value]
    return next((entry.value for entry in entries if entry.pref),
                entries[0].value if entries else '')


def summaries(items, every_item, contact_of):
    """A Summary of each party of these documents, most documents first.

    `every_item` is the whole repository: a few documents say little about who
    mostly receives. `contact_of(key)` gives the contact record, or None.
    """
    receivers = {party.key for party in parties(every_item)
                 if party.received > party.sent}
    found = []
    for party in parties(items):
        contact = contact_of(party.key)
        known = contact is not None and not contact.is_empty()
        summary = Summary(
            key=party.key, name=party.description, description=party.description,
            documents=documents_for(party.key, items), known=known,
            receives=party.key in receivers)
        if known:
            summary.name = contact.fn or contact.org or party.description
            summary.people = len(contact.people)
            # A company without a number of its own is reached through its people.
            cards = [contact, *contact.people]
            summary.phone = next(filter(None, (_first(one.phones) for one in cards)), '')
            summary.email = next(filter(None, (_first(one.emails) for one in cards)), '')
        found.append(summary)
    return sorted(found, key=lambda one: (-len(one.documents),
                                          sort_key(one.name), one.key))
