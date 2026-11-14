# File: doctor.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Every repository health check in one pass. No GTK imports.

"""What is wrong with a repository, gathered once and reported together.

The checks live here rather than in the plugin so they can run without a
display, and so the plugin is only the part that draws them. Reading the
repository is the caller's job: everything below takes data already gathered,
which is what makes it testable and what keeps one slow check from deciding
how the rest are written.
"""

from MiAZ.backend.util import date_is_valid
from MiAZ.backend.vocabhealth import (
    analyse, documents_using, fields, FIELD_POSITION)

def N_(message):
    """Mark a string for extraction. The plugin translates it when it shows it."""
    return message


# How much a finding matters. A problem stops documents being usable, a
# warning is drift worth cleaning, a note is informational.
PROBLEM = 'problem'
WARNING = 'warning'
NOTE = 'note'

# Ordered worst first, which is the order a report should be read in.
SEVERITY_ORDER = (PROBLEM, WARNING, NOTE)


class Finding:
    """One check's answer: what it looked at and what it found."""

    def __init__(self, check, severity, summary, items=None, hint='',
                 documents=None, keep=None, reasons=None):
        self.check = check
        self.severity = severity
        self.summary = summary
        self.items = items or []
        self.hint = hint
        # The documents this finding is about, so the view can be narrowed to
        # them. Empty when a finding is about the vocabulary and no document
        # is involved, which is the case for a value nothing references.
        self.documents = sorted(documents or [])
        # For the duplicates finding: the copy suggested to keep in each
        # group, in the same order as `items`. Empty for every other check.
        self.keep = list(keep or [])
        # Why the other copies were not suggested: one {copy: reason} per group.
        self.reasons = list(reasons or [])

    @property
    def count(self):
        return len(self.items)

    def __repr__(self):
        return f"<Finding {self.check} {self.severity} {self.count}>"


def check_names(filenames):
    """Documents whose name is not the seven-field convention."""
    bad = []
    for filename in sorted(filenames):
        parts = fields(filename)
        if len(parts) != 7 or not all(part.strip() for part in parts):
            bad.append(filename)
    return bad


def check_dates(filenames):
    """Documents named in seven fields whose first field is not a date."""
    bad = []
    for filename in sorted(filenames):
        parts = fields(filename)
        if (len(parts) == 7 and all(part.strip() for part in parts)
                and not date_is_valid(parts[0])):
            bad.append(filename)
    return bad


def check_vocabulary(filenames, vocabularies):
    """The three vocabulary problems, flattened to (field, code, count)."""
    report = analyse(filenames, vocabularies)
    found = {'unknown': [], 'undescribed': [], 'unused': []}
    naming = {'unknown': 'unknown', 'unnamed': 'undescribed', 'unused': 'unused'}
    for field in sorted(report):
        for problem, target in naming.items():
            for code, _description, count in report[field][problem]:
                found[target].append((field, code, count))
    return found


def documents_for(filenames, entries):
    """Every document using any of these (field, code, count) entries."""
    found = set()
    for field, code, count in entries:
        if not count:
            continue
        position = FIELD_POSITION.get(field)
        if position is not None:
            found.update(documents_using(filenames, position, [code]))
    return found


def _is_numbered_copy(name, group):
    """True when this name is another member's name with `_N` added to the
    concept, which is how an import names a copy whose name was taken."""
    parts = fields(name)
    if len(parts) != 7:
        return False
    concept, _sep, number = parts[5].rpartition('_')
    if not concept or not number.isdigit():
        return False
    for other in group:
        theirs = fields(other)
        if (other != name and len(theirs) == 7 and theirs[5] == concept
                and theirs[:5] == parts[:5] and theirs[6] == parts[6]):
            return True
    return False


def suggest_keep(group, flagged=(), preferred=()):
    """The copy of a duplicate group most worth keeping.

    Every copy holds the same content, so the choice is about the name. A copy
    whose name MiAZ can file (`flagged` holds the ones it cannot: wrong shape,
    or a value missing from the vocabulary) beats one that would sit in
    Review. Then a copy in `preferred` (the caller's say, for example one with
    notes attached). Then an original over its numbered copy: an import under
    a taken name adds `_2` to the concept. The alphabetical order settles the
    rest, so the answer never depends on the order the scan returned.
    """
    flagged = set(flagged)
    preferred = set(preferred)
    return min(group, key=lambda name: _keep_key(name, group, flagged, preferred))


def _keep_key(name, group, flagged, preferred):
    # The ranking suggest_keep sorts by; lower is better.
    return (name in flagged, name not in preferred,
            _is_numbered_copy(name, group), name)


# Why a copy was not the one suggested, in the order the ranking checks.
REASON_BAD_NAME = 'bad-name'
REASON_UNKNOWN_VALUE = 'unknown-value'
REASON_NO_NOTES = 'no-notes'
REASON_NUMBERED_COPY = 'numbered-copy'
REASON_ALPHABETICAL = 'alphabetical'


def explain_keep(group, keep, bad_names=(), unknown=(), preferred=()):
    """{copy: reason} for every copy of the group except `keep`.

    The reason is the first rule of suggest_keep where that copy lost to the
    kept one, so it says what actually decided, not every difference.
    """
    bad_names, unknown = set(bad_names), set(unknown)
    flagged = bad_names | unknown
    preferred = set(preferred)
    kept = _keep_key(keep, group, flagged, preferred)
    reasons = {}
    for name in group:
        if name == keep:
            continue
        theirs = _keep_key(name, group, flagged, preferred)
        if theirs[0] != kept[0]:
            reasons[name] = (REASON_BAD_NAME if name in bad_names
                             else REASON_UNKNOWN_VALUE)
        elif theirs[1] != kept[1]:
            reasons[name] = REASON_NO_NOTES
        elif theirs[2] != kept[2]:
            reasons[name] = REASON_NUMBERED_COPY
        else:
            reasons[name] = REASON_ALPHABETICAL
    return reasons


def build_report(filenames, vocabularies, duplicates=None, unreadable=None,
                 empty=None, duplicates_checked=True, preferred=()):
    """Every finding, worst first.

    `duplicates` is the list of groups the duplicate scan returned, `empty` the
    documents of zero length and `unreadable` the ones that could not be read.
    A check with nothing to say is left out: a report should be what needs
    attention, not a list of things that are fine.

    `duplicates_checked` is False when the scan was skipped, which is what a
    remote repository does. The note saying so carries one item, because a
    finding with none is filtered out below, and a report that did not look
    must not read as a report that found nothing.

    `preferred` names documents to favour when suggesting which copy of a
    duplicate group to keep (see suggest_keep).
    """
    vocabulary = check_vocabulary(filenames, vocabularies)
    bad_names = check_names(filenames)
    bad_dates = check_dates(filenames)
    duplicates = list(duplicates or [])
    unreadable = list(unreadable or [])
    empty = list(empty or [])

    in_groups = {member for group in duplicates for member in group}
    unknown_documents = documents_for(filenames, vocabulary['unknown'])
    flagged = set(bad_names) | set(bad_dates) | unknown_documents
    keep = [suggest_keep(group, flagged, preferred) for group in duplicates]
    reasons = [explain_keep(group, kept, set(bad_names) | set(bad_dates),
                            unknown_documents, preferred)
               for group, kept in zip(duplicates, keep)]
    candidates = [
        Finding('unreadable', PROBLEM,
                N_('Documents that cannot be read'), unreadable,
                N_('Check the permissions, or whether the file is still there.'),
                documents=unreadable),
        Finding('names', PROBLEM,
                N_('Documents not named in seven fields'), bad_names,
                N_('Rename them, or MiAZ cannot file them.'),
                documents=bad_names),
        Finding('dates', PROBLEM,
                N_('Documents with an invalid date'), bad_dates,
                N_('The first field is not a date. Rename them with a real date.'),
                documents=bad_dates),
        Finding('unknown-codes', PROBLEM,
                N_('Values used by documents and missing from the vocabulary'),
                vocabulary['unknown'],
                N_('Add them to the repository, or those documents stay in Review.'),
                documents=unknown_documents),
        Finding('empty', WARNING,
                N_('Documents of zero length'), empty,
                N_('Nothing was copied. Import them again.'),
                documents=empty),
        Finding('duplicates', WARNING,
                N_('Groups of documents with identical content'),
                duplicates if duplicates_checked else [],
                N_('The same file saved more than once. In each group, choose '
                   'the copy to keep and delete the others.'),
                documents=in_groups,
                keep=keep if duplicates_checked else [],
                reasons=reasons if duplicates_checked else []),
        Finding('duplicates-skipped', NOTE,
                N_('Duplicate check not run on a remote repository'),
                [] if duplicates_checked else ['Not checked'],
                N_('Unmark the repository as remote to check for copies.')),
        Finding('undescribed-codes', WARNING,
                N_('Values described by nothing but themselves'),
                vocabulary['undescribed'],
                N_('Name them and every list in MiAZ reads better.'),
                documents=documents_for(filenames, vocabulary['undescribed'])),
        Finding('unused-codes', NOTE,
                N_('Values in the vocabulary that no document uses'),
                vocabulary['unused'],
                N_('Removing them shortens every dropdown.')),
    ]
    found = [finding for finding in candidates if finding.count]
    return sorted(found, key=lambda f: (SEVERITY_ORDER.index(f.severity), f.check))


def summarise(report):
    """How many findings of each severity, for a one line verdict."""
    counted = {PROBLEM: 0, WARNING: 0, NOTE: 0}
    for finding in report:
        counted[finding.severity] += 1
    return counted


def is_healthy(report):
    return not report
