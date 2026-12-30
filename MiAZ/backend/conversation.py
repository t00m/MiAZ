# File: conversation.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The documents read as exchanges between parties. Pure Python.

"""A document is a letter: something one party sent another about a concept.

Read that way, a repository is a set of conversations, one per matter (what
the concept starts with, see `concept_key`), each a run of documents going back and forth. This works out those
conversations and which side of the exchange each document sits on, with no
GTK in it, so it can be tested headless.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import List, Optional, Sequence

from MiAZ.backend.util import UNKNOWN_DATE


# Words with four digits or more that say when, not which one: 2024, 202411,
# 20241103, 20232025 (two years), OCT2022, 03.11.2024.
_YEAR = r'(?:19|20)\d\d'
_DATE = re.compile(
    rf'{_YEAR}(?:(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])?)?|{_YEAR}{_YEAR}'
    rf'|[^\W\d_]{{3,}}{_YEAR}|\d\d?\.\d\d?\.(?:{_YEAR}|\d\d)')


def _words(concept):
    return concept.replace('_', ' ').split()


def _is_reference(word):
    """A contract, policy or invoice number, rather than a word or a date."""
    return sum(c.isdigit() for c in word) >= 4 and not _DATE.fullmatch(word)


def _matter(concept):
    """The words of a concept that say which matter it is about.

    People put the subject first and the details after it, so the first word
    is enough. When it only labels the number behind it (RNR 12345, where
    every invoice has an RNR), the number is taken too.
    """
    words = _words(concept)
    if len(words) > 1 and _is_reference(words[1]) and not _is_reference(words[0]):
        return ' '.join(words[:2])
    return words[0] if words else ''


def concept_key(concept):
    """What documents about the same matter have in common.

    Case and the underscores that stand in for spaces make no difference.
    """
    return _matter(concept).upper()


def _title(messages):
    """What to call a conversation, as its newest document writes it.

    The whole concept when all of them share it, else what they have in
    common.
    """
    concept = messages[-1].concept
    if len({' '.join(_words(m.concept)).upper() for m in messages}) == 1:
        return ' '.join(_words(concept))
    return _matter(concept)


@dataclass
class Message:
    """One document in a conversation; `payload` is whatever the caller keeps."""
    date: str
    sentby: str
    sentto: str
    concept: str = ''
    payload: object = None


@dataclass
class Conversation:
    key: str
    title: str
    messages: List[Message] = field(default_factory=list)

    @property
    def first_date(self):
        return self.messages[0].date if self.messages else ''

    @property
    def last_date(self):
        """The newest known date; the unknown one only when there is no other."""
        for message in reversed(self.messages):
            if message.date != UNKNOWN_DATE:
                return message.date
        return self.messages[-1].date if self.messages else ''

    def newest_first(self):
        """The messages the way they are read, those without a date at the end."""
        return sorted(reversed(self.messages), reverse=True,
                      key=lambda m: '' if m.date == UNKNOWN_DATE else m.date)

    @property
    def parties(self):
        """Everyone in the exchange, in order of appearance."""
        seen = []
        for message in self.messages:
            for party in (message.sentby, message.sentto):
                if party not in seen:
                    seen.append(party)
        return seen


def owner_of(messages: Sequence[Message]) -> Optional[str]:
    """The party the collection belongs to: the one on the most documents.

    A personal archive has its keeper on nearly every document, as sender or
    as recipient, so the most frequent party is who "me" is. Nobody has to
    configure it. Ties go to the first name alphabetically, so the answer is
    stable between runs.
    """
    counts = Counter()
    for message in messages:
        counts[message.sentby] += 1
        counts[message.sentto] += 1
    if not counts:
        return None
    most = max(counts.values())
    return sorted(party for party, count in counts.items() if count == most)[0]


def home_party(conversation: 'Conversation', owner: Optional[str]) -> Optional[str]:
    """Whose side of this exchange is "mine".

    The owner, when they are in it. When they are not (a family member's
    letters kept in the same archive), the party who received most of it
    stands in: letters are kept by the one they were sent to.
    """
    parties = conversation.parties
    if owner in parties:
        return owner
    received = Counter(message.sentto for message in conversation.messages)
    if not received:
        return None
    most = max(received.values())
    return sorted(party for party, count in received.items() if count == most)[0]


def is_outgoing(message: Message, home: Optional[str]) -> bool:
    """Whether the home party sent it. Outgoing goes right, the way a chat reads."""
    return home is not None and message.sentby == home


def conversations(messages: Sequence[Message]) -> List[Conversation]:
    """Group messages by matter, most recent conversation first.

    Messages inside a conversation are kept oldest to
    newest; `newest_first()` is the order to show them in. Conversations are ordered by their
    latest message, newest first, the way a chat list is: what moved last is
    what the reader most likely wants.
    """
    grouped = {}
    for message in messages:
        grouped.setdefault(concept_key(message.concept), []).append(message)
    result = []
    for key, items in grouped.items():
        items.sort(key=lambda m: (m.date, m.sentby, m.sentto))
        result.append(Conversation(key=key, title=_title(items), messages=items))
    # A document with no date is filed as 9999-12-31, which would put every
    # undated conversation at the top of the list. They go to the bottom.
    def recency(conversation):
        last = conversation.last_date
        return ('' if last == UNKNOWN_DATE else last, conversation.title)

    result.sort(key=recency, reverse=True)
    return result


def exchanges(items: Sequence[Conversation]) -> List[Conversation]:
    """Only the conversations with more than one document.

    Many matters are held by a single document, which leaves entries with
    nothing to read as an exchange. This is the list without
    them.
    """
    return [conversation for conversation in items if len(conversation.messages) > 1]
