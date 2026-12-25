# File: projects.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Projects: storage, rules, expected documents, templates. No GTK.

"""A project is a set of documents with a purpose: a tax return, a car, a trip.

Each project is one file, <repo>/.conf/projects/<KEY>.json. A document belongs
to a project because it matches the project's rule, because somebody put it
there, or both:

    members = (documents matching any clause of the rule)
            + (documents added by hand)
            - (documents excluded by hand)

A clause is a DocumentQuery, so a rule means exactly what the same filters mean
in the sidebar and in `miaz search`. Clauses are ORed, which the sidebar
cannot say.

A project may also list the documents it expects. Each expected document has a
label and an optional rule of its own, and is received once a document is
linked to it.

Nothing here imports Gtk, Adw or Gdk: `miaz project` runs with no display.
"""

import calendar
import copy
import glob
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.projectnotes import ProjectNotes
from MiAZ.backend.query import (DATE_ALL, DATE_RANGE, DocumentQuery,
                                parse_date, preset_year)
from MiAZ.backend.util import atomic_json_save

FORMAT = 1
DIRNAME = 'projects'
TEMPLATES_DIRNAME = 'project-templates'

OPEN, WAITING, DONE, ARCHIVED = 'open', 'waiting', 'done', 'archived'
STATUSES = (OPEN, WAITING, DONE, ARCHIVED)

# What is stored for an expected document...
EXPECTED_OPEN, RECEIVED, NOT_NEEDED = 'open', 'received', 'not-needed'
# ...and the two things an open one can turn out to be.
MISSING, SUGGESTED = 'missing', 'suggested'

BY_RULE, BY_HAND = 'rule', 'hand'

# The key the plugin used for "belongs to no project". Never a real project.
NO_PROJECT = 'None'

# The fields of a clause a person can set, in the order they are read out.
CLAUSE_FIELDS = ('search', 'concept', 'country', 'group', 'sentby', 'purpose',
                 'sentto')


class ProjectError(ValueError):
    """Something the user asked for that a project cannot do. `reason` is a
    token the frontend turns into words."""

    RELATIVE_DATE = 'relative-date'
    EMPTY_RULE = 'empty-rule'

    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def projects_dir(conf_dir: str) -> str:
    return os.path.join(conf_dir, DIRNAME)


# Clauses

def clause_from_query(query: DocumentQuery) -> dict:
    """The clause that means what this query shows, smallest form.

    Raises ProjectError for a relative date ("last 3 months"), under which
    documents would leave the project as time passes, and for a query that
    narrows nothing, which would take the whole repository.
    """
    default = DocumentQuery().to_dict()
    data = query.to_dict()
    clause = {name: data[name] for name in CLAUSE_FIELDS
              if data[name] and data[name] != default[name]}
    if data['date_mode'] == DATE_RANGE:
        if query.date_preset and preset_year(query.date_preset) is None:
            raise ProjectError(ProjectError.RELATIVE_DATE)
        clause['date_mode'] = DATE_RANGE
        for name in ('date_since', 'date_until'):
            if data[name]:
                clause[name] = data[name]
    elif data['date_mode'] != DATE_ALL:
        clause['date_mode'] = data['date_mode']
    if not clause:
        raise ProjectError(ProjectError.EMPTY_RULE)
    return clause


def clause_query(clause: dict) -> DocumentQuery:
    """A clause as the query it is. The active check is lifted: a document
    whose values are not enabled yet belongs all the same."""
    return DocumentQuery.from_dict({**clause, 'ignore_active': True})


def rule_matches(rule: List[dict], item) -> bool:
    """Whether any clause takes this document."""
    return any(clause_query(clause).matches(item) for clause in rule)


# Starting from a document

def concept_words(item, dated: bool = True) -> List[str]:
    """The words of its concept, once each. Without the years and dates when
    `dated` is off: next year's document has others."""
    found = {}
    for word in re.split(r'[_\s]+', item.subtitle or ''):
        if word and (dated or not _is_dated(word)):
            found.setdefault(word.upper(), word)
    return list(found.values())


def _is_dated(word: str) -> bool:
    return bool(re.fullmatch(r'(19|20)\d\d', word)
                or re.fullmatch(r'(19|20)\d{6}', word) and parse_date(word))


def clause_like(item, project=None) -> dict:
    """A clause for documents like this one: who sent it and what for, inside
    the period of the project."""
    clause = {name: value for name, value in (
        ('sentby', item.sentby_id), ('purpose', item.purpose)) if value}
    if clause and project is not None and (project.period_from or project.period_to):
        clause['date_mode'] = DATE_RANGE
        if project.period_from:
            clause['date_since'] = project.period_from
        if project.period_to:
            clause['date_until'] = project.period_to
    return clause


def label_like(item) -> str:
    """What to call the next document like this one."""
    return ' '.join(concept_words(item, dated=False) or concept_words(item))


@dataclass
class Expected:
    """One document a project is waiting for."""

    id: str
    label: str
    rule: List[dict] = field(default_factory=list)
    state: str = EXPECTED_OPEN
    document: str = ''
    reason: str = ''
    # The day it is needed by, YYYYMMDD, when that is not the deadline.
    due: str = ''
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {**self.extra, 'id': self.id, 'label': self.label,
                'rule': self.rule, 'state': self.state,
                'document': self.document, 'reason': self.reason,
                'due': self.due}

    @classmethod
    def from_dict(cls, data: dict):
        known = {'id', 'label', 'rule', 'state', 'document', 'reason', 'due'}
        return cls(id=str(data.get('id') or ''), label=str(data.get('label') or ''),
                   rule=list(data.get('rule') or []),
                   state=data.get('state') or EXPECTED_OPEN,
                   document=data.get('document') or '',
                   reason=data.get('reason') or '',
                   due=data.get('due') or '',
                   extra={k: v for k, v in data.items() if k not in known})


@dataclass
class Progress:
    """How far the expected documents have got."""

    total: int = 0
    received: int = 0
    not_needed: int = 0

    @property
    def missing(self) -> int:
        return self.total - self.received - self.not_needed

    @property
    def fraction(self) -> float:
        return (self.total - self.missing) / self.total if self.total else 0.0


@dataclass
class Project:
    """One project, as its file holds it."""

    key: str
    title: str = ''
    icon: str = ''
    period_from: str = ''
    period_to: str = ''
    deadline: str = ''
    status: str = OPEN
    notes: str = ''
    rule: List[dict] = field(default_factory=list)
    members: List[str] = field(default_factory=list)
    excluded: List[str] = field(default_factory=list)
    expected: List[Expected] = field(default_factory=list)
    created: str = ''
    # Months between one project like this and the next, 0 for one that does
    # not come back, and the key of the next one once it was made.
    repeat: int = 0
    successor: str = ''
    # Fields a newer MiAZ wrote. Kept and written back untouched.
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {**self.extra,
                'format': FORMAT, 'key': self.key, 'title': self.title,
                'icon': self.icon,
                'period': {'from': self.period_from, 'to': self.period_to},
                'deadline': self.deadline, 'status': self.status,
                'notes': self.notes, 'rule': self.rule,
                'members': self.members, 'excluded': self.excluded,
                'expected': [item.to_dict() for item in self.expected],
                'created': self.created, 'repeat': self.repeat,
                'successor': self.successor}

    @classmethod
    def from_dict(cls, data: dict):
        """Rebuild a project. Raises KeyError or TypeError when it is not one."""
        known = {'format', 'key', 'title', 'icon', 'period', 'deadline',
                 'status', 'notes', 'rule', 'members', 'excluded', 'expected',
                 'created', 'repeat', 'successor'}
        period = data.get('period') or {}
        members = data['members']
        repeat = data.get('repeat')
        if not isinstance(data['key'], str) or not isinstance(members, list):
            raise TypeError('key or members have the wrong type')
        return cls(
            key=data['key'], title=data.get('title') or data['key'],
            icon=data.get('icon') or '',
            period_from=period.get('from') or '',
            period_to=period.get('to') or '',
            deadline=data.get('deadline') or '',
            status=data.get('status') or OPEN,
            notes=data.get('notes') or '',
            rule=list(data.get('rule') or []), members=list(members),
            excluded=list(data.get('excluded') or []),
            expected=[Expected.from_dict(item)
                      for item in data.get('expected') or []],
            created=data.get('created') or '',
            repeat=repeat if isinstance(repeat, int) and repeat > 0 else 0,
            successor=data.get('successor') or '',
            extra={k: v for k, v in data.items() if k not in known})

    # Membership
    def matcher(self):
        """A function telling why a document is in the project, for asking
        about many: the rule is read once."""
        excluded, members = frozenset(self.excluded), frozenset(self.members)
        queries = [clause_query(clause) for clause in self.rule]

        def reasons(item) -> frozenset:
            if item.id in excluded:
                return frozenset()
            found = set()
            if item.id in members:
                found.add(BY_HAND)
            if any(query.matches(item) for query in queries):
                found.add(BY_RULE)
            return frozenset(found)
        return reasons

    def reasons(self, item) -> frozenset:
        """Why this document is in the project. Empty when it is not."""
        return self.matcher()(item)

    def includes(self, item) -> bool:
        return bool(self.reasons(item))

    def documents(self, items) -> list:
        """The members among these documents, newest first."""
        reasons = self.matcher()
        found = [item for item in items if reasons(item)]
        found.sort(key=lambda item: (item.date, item.id), reverse=True)
        return found

    def lost(self, items) -> List[str]:
        """Names put here by hand that no document has any more: renamed or
        deleted outside MiAZ."""
        present = {item.id for item in items}
        return [name for name in self.members if name not in present]

    # Expected documents
    def progress(self) -> Progress:
        states = [item.state for item in self.expected]
        return Progress(total=len(states), received=states.count(RECEIVED),
                        not_needed=states.count(NOT_NEEDED))

    def get_expected(self, expected_id: str) -> Optional[Expected]:
        return next((item for item in self.expected if item.id == expected_id),
                    None)

    def expected_matcher(self, expected: Expected):
        """A function telling whether a document fits an expected one, inside
        the period, for asking about many."""
        queries = []
        for clause in expected.rule:
            if clause.get('date_mode', DATE_ALL) == DATE_ALL and (
                    self.period_from or self.period_to):
                clause = {**clause, 'date_mode': DATE_RANGE,
                          'date_since': self.period_from or None,
                          'date_until': self.period_to or None}
            queries.append(clause_query(clause))
        return lambda item: any(query.matches(item) for query in queries)

    def expected_matches(self, expected: Expected, item) -> bool:
        return self.expected_matcher(expected)(item)

    def _taken(self) -> set:
        """Documents never suggested: they fill an expected one already, or
        were taken out of the project."""
        return {*self.excluded,
                *(item.document for item in self.expected if item.document)}

    def fits(self, item) -> List[Expected]:
        """The missing documents this one may be."""
        if item.id in self._taken():
            return []
        return [expected for expected in self.expected
                if expected.state == EXPECTED_OPEN
                and self.expected_matches(expected, item)]

    def suggestions(self, items) -> Dict[str, str]:
        """{expected id: document} for the open ones a document fits.

        A document is suggested once, and never when it already fills another
        expected one or was taken out of the project.
        """
        taken = self._taken()
        found = {}
        ordered = sorted(items, key=lambda item: (item.date, item.id), reverse=True)
        for expected in self.expected:
            if expected.state != EXPECTED_OPEN or not expected.rule:
                continue
            matches = self.expected_matcher(expected)
            for item in ordered:
                if item.id not in taken and matches(item):
                    found[expected.id] = item.id
                    taken.add(item.id)
                    break
        return found

    def filled_by(self, document: str) -> Optional[Expected]:
        """The expected document this one is linked to."""
        return next((item for item in self.expected
                     if item.document == document), None)

    def days_left(self, today=None) -> Optional[int]:
        """Days to the deadline, negative once it is past. None without one."""
        return days_until(self.deadline, today)

    @property
    def active(self) -> bool:
        """Whether there is still work to do on it."""
        return self.status in (OPEN, WAITING)

    def due_dates(self) -> List[tuple]:
        """[(YYYYMMDD, expected document or None for the deadline)] of what is
        still to be done, the nearest first. Empty once the project is over."""
        if not self.active:
            return []
        dates = [(self.deadline, None)]
        dates += [(item.due, item) for item in self.expected
                  if item.state == EXPECTED_OPEN]
        # Sorted by date alone: on one day the deadline comes before the rest.
        return sorted((pair for pair in dates if days_until(pair[0]) is not None),
                      key=lambda pair: pair[0])


def days_until(value: str, today=None) -> Optional[int]:
    """Days to a YYYYMMDD date, negative once it is past. None without one."""
    day = parse_date(value) if value else None
    if day is None:
        return None
    return (day - (today or datetime.now().date())).days


# Keys

def make_key(title: str, taken=()) -> str:
    """A key for a title: 'Taxes 2025' gives TAXES2025, or TAXES2025_2."""
    plain = unicodedata.normalize('NFKD', title or '')
    base = re.sub(r'[^A-Za-z0-9]+', '', plain).upper() or 'PROJECT'
    if base == NO_PROJECT.upper():
        base = 'PROJECT'
    used = {name.upper() for name in taken}
    key, counter = base, 2
    while key in used:
        key = f'{base}_{counter}'
        counter += 1
    return key


def _filename(key: str) -> str:
    """The file of a key. Old keys came from a free text box."""
    return re.sub(r'[/\\:]|^\.', '_', key) + '.json'


# Moving a project in time

def shift_date(value: str, months: int) -> str:
    """A YYYYMMDD date moved by whole months, kept inside its month."""
    parsed = parse_date(value) if value else None
    if parsed is None or not months:
        return value
    index = parsed.year * 12 + parsed.month - 1 + months
    year, month = divmod(index, 12)
    month += 1
    if not 1 <= year <= 9999:
        return value
    last = calendar.monthrange(year, month)[1]
    # The end of February has to become the end of the month it lands in.
    was_last = parsed.day == calendar.monthrange(parsed.year, parsed.month)[1]
    day = last if was_last and parsed.month == 2 else min(parsed.day, last)
    return f'{year:04d}{month:02d}{day:02d}'


def shift_rule(rule: List[dict], months: int) -> List[dict]:
    moved = copy.deepcopy(rule)
    for clause in moved:
        for name in ('date_since', 'date_until'):
            if clause.get(name):
                clause[name] = shift_date(clause[name], months)
    return moved


def shift_title(title: str, months: int) -> str:
    """'Taxes 2025' a year later is 'Taxes 2026'."""
    if months % 12:
        return title
    years = months // 12
    return re.sub(r'\b(?:19|20)\d\d\b',
                  lambda found: str(int(found.group()) + years), title)


def new_from(source: Project, key: str, title: str, months: int = 0,
             expect_members=None) -> Project:
    """A new project with the shape of another and none of its documents.

    The rule, the period, the deadline and the expected documents come along,
    dates moved by `months`, every expected document missing again.
    `expect_members` are documents of the source to expect again: a tax
    return filled by hand last year is next year's checklist.
    """
    expected = [Expected(id=item.id, label=item.label,
                         rule=shift_rule(item.rule, months),
                         due=shift_date(item.due, months))
                for item in source.expected]
    linked = {item.document for item in source.expected}
    used = {item.id for item in expected}
    seen = set()
    for item in expect_members or ():
        rule = {'sentby': item.sentby_id, 'purpose': item.purpose}
        label = (item.subtitle or item.id).replace('_', ' ')
        identity = (item.sentby_id, item.purpose, label.lower())
        if item.id in linked or identity in seen:
            continue
        seen.add(identity)
        expected.append(Expected(id=expected_id(label, used), label=label,
                                 rule=[rule]))
        used.add(expected[-1].id)
    return Project(
        key=key, title=title, icon=source.icon,
        period_from=shift_date(source.period_from, months),
        period_to=shift_date(source.period_to, months),
        deadline=shift_date(source.deadline, months),
        rule=shift_rule(source.rule, months), expected=expected,
        repeat=source.repeat, created=datetime.now().strftime('%Y%m%d'))


def expected_id(label: str, taken=()) -> str:
    return make_key(label, taken).lower()


class ProjectStore:
    """The projects of one repository."""

    def __init__(self, docs: str, conf_dir: str, log=None):
        self.docs = docs
        self.conf_dir = conf_dir
        self.path = projects_dir(conf_dir)
        self.log = log or MiAZLog('MiAZ.Projects')
        # Goes up on every change, so a cache knows when it is stale.
        self.revision = 0
        # Called with no arguments after a change.
        self.on_changed = None
        self._projects: Dict[str, Project] = {}
        self._files: Dict[str, str] = {}
        self._signature = None
        self._disposed = False
        self.load()

    def dispose(self):
        """The repository was closed. A copy somebody kept must not write."""
        self._disposed = True

    # Files
    def _read_signature(self):
        found = []
        for path in sorted(glob.glob(os.path.join(glob.escape(self.path), '*.json'))):
            try:
                stat = os.stat(path)
            except OSError:
                continue
            found.append((path, stat.st_mtime_ns, stat.st_size))
        return found

    def load(self):
        self._projects, self._files = {}, {}
        self._signature = self._read_signature()
        for path, _mtime, _size in self._signature:
            try:
                with open(path, encoding='utf-8') as fin:
                    project = Project.from_dict(json.load(fin))
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
                self.log.warning(f"Project file '{path}' skipped: {error!r}")
                continue
            if project.key in self._projects:
                self.log.warning(f"Project file '{path}' skipped: its key "
                                 f"'{project.key}' is taken")
                continue
            self._projects[project.key] = project
            self._files[project.key] = path
        self.revision += 1

    def reload_if_changed(self) -> bool:
        """Read again when the files changed under us: undo, or a sync tool."""
        if self._disposed or self._read_signature() == self._signature:
            return False
        self.load()
        self._notify()
        return True

    def _notify(self):
        if self.on_changed is not None:
            self.on_changed()

    def _write(self, project: Project) -> bool:
        if self._disposed:
            self.log.warning(f"Not writing project '{project.key}': its "
                             f"repository '{self.docs}' is no longer open")
            return False
        path = self._files.get(project.key) or os.path.join(
            self.path, _filename(project.key))
        try:
            os.makedirs(self.path, exist_ok=True)
            atomic_json_save(path, project.to_dict())
        except OSError as error:
            self.log.error(f"Could not save project '{project.key}': {error}")
            return False
        self._projects[project.key] = project
        self._files[project.key] = path
        return True

    def save(self, *projects) -> bool:
        """Write these projects and announce one change."""
        written = [self._write(project) for project in projects]
        if not any(written):
            return False
        self._signature = self._read_signature()
        self.revision += 1
        self._notify()
        return all(written)

    # Projects
    def all(self, archived: bool = True) -> List[Project]:
        """Every project, by title."""
        found = [project for project in self._projects.values()
                 if archived or project.status != ARCHIVED]
        return sorted(found, key=lambda project: (project.title.casefold(),
                                                  project.key))

    def get(self, key: str) -> Optional[Project]:
        return self._projects.get(key)

    def keys(self) -> list:
        return list(self._projects)

    def find(self, text: str) -> List[Project]:
        """The projects a typed word means: the exact key, else every project
        with it in the key or the title."""
        wanted = (text or '').strip().casefold()
        if not wanted:
            return []
        exact = [project for project in self.all()
                 if project.key.casefold() == wanted
                 or project.title.casefold() == wanted]
        if exact:
            return exact
        return [project for project in self.all()
                if wanted in project.key.casefold()
                or wanted in project.title.casefold()]

    def create(self, title: str, **fields) -> Optional[Project]:
        # A deleted project whose notes were kept still owns its key, or the
        # new one would open with the notes of the old one.
        taken = {*self._projects, *ProjectNotes(self.docs, self.log).keys()}
        project = Project(key=make_key(title, taken),
                          title=title.strip(),
                          created=datetime.now().strftime('%Y%m%d'), **fields)
        return project if self.save(project) else None

    def delete(self, key: str) -> bool:
        path = self._files.get(key)
        if path is None or self._disposed:
            return False
        try:
            os.unlink(path)
        except OSError as error:
            self.log.error(f"Could not delete project '{key}': {error}")
            return False
        project = self._projects.pop(key)
        self._files.pop(key)
        ProjectNotes(self.docs, self.log).remember(key, project.title)
        self._signature = self._read_signature()
        self.revision += 1
        self._notify()
        return True

    # Membership
    def projects_of(self, item, archived: bool = True) -> List[Project]:
        """The projects a document is in."""
        return [project for project in self.all(archived)
                if project.includes(item)]

    def add(self, key: str, documents) -> int:
        """Put documents in a project by hand. Returns how many were not there."""
        project = self.get(key)
        if project is None:
            return 0
        added = 0
        for name in documents:
            if name in project.excluded:
                project.excluded.remove(name)
            if name not in project.members:
                project.members.append(name)
                added += 1
        self.save(project)
        return added

    def remove(self, key: str, items) -> int:
        """Take documents out of a project, and keep them out.

        One the rule matches goes on the excluded list, or it would be back at
        once. Returns how many left.
        """
        project = self.get(key)
        if project is None:
            return 0
        removed = 0
        for item in items:
            reasons = project.reasons(item)
            if not reasons:
                continue
            if BY_HAND in reasons:
                project.members.remove(item.id)
            if BY_RULE in reasons:
                project.excluded.append(item.id)
            self._unlink(project, item.id)
            removed += 1
        if removed:
            self.save(project)
        return removed

    @staticmethod
    def _unlink(project: Project, document: str) -> bool:
        expected = project.filled_by(document)
        if expected is None:
            return False
        expected.document, expected.state = '', EXPECTED_OPEN
        return True

    def set_rule(self, key: str, rule: List[dict], keep=()) -> bool:
        """Change the rule. `keep` are names to hold on to by hand."""
        project = self.get(key)
        if project is None:
            return False
        project.rule = rule
        project.members.extend(name for name in keep
                               if name not in project.members)
        return self.save(project)

    def link(self, key: str, expected_id_: str, document: str) -> bool:
        """This document is the expected one. It joins the project by hand."""
        project = self.get(key)
        expected = project.get_expected(expected_id_) if project else None
        if expected is None:
            return False
        self._unlink(project, document)
        expected.document, expected.state, expected.reason = document, RECEIVED, ''
        if document in project.excluded:
            project.excluded.remove(document)
        if document not in project.members:
            project.members.append(document)
        return self.save(project)

    def replace_member(self, key: str, old: str, new: Optional[str]) -> bool:
        """A document that went away is this one now, or nothing any more."""
        project = self.get(key)
        if project is None or old not in project.members:
            return False
        project.members.remove(old)
        expected = project.filled_by(old)
        if new is None:
            self._unlink(project, old)
        else:
            if expected is not None:
                expected.document = new
            if new in project.excluded:
                project.excluded.remove(new)
            if new not in project.members:
                project.members.append(new)
        return self.save(project)

    def next_is_due(self, project: Project) -> bool:
        """Whether a project that comes back is over and the next one was not
        made, or was deleted since."""
        return bool(project.repeat and not project.active
                    and project.successor not in self._projects)

    # Keeping names in step
    def rename_document(self, old: str, new: str) -> int:
        """A document has a new name. Returns how many projects held it."""
        touched = []
        for project in self._projects.values():
            hit = False
            for names in (project.members, project.excluded):
                if old in names:
                    position = names.index(old)
                    if new in names:
                        names.pop(position)
                    else:
                        names[position] = new
                    hit = True
            for expected in project.expected:
                if expected.document == old:
                    expected.document = new
                    hit = True
            if hit:
                touched.append(project)
        if touched:
            self.save(*touched)
        return len(touched)

    def forget_documents(self, names) -> int:
        """Documents deleted in MiAZ leave their projects."""
        names = set(names)
        touched = []
        for project in self._projects.values():
            hit = False
            for listed in (project.members, project.excluded):
                for name in [name for name in listed if name in names]:
                    listed.remove(name)
                    hit = True
            for name in names:
                hit = self._unlink(project, name) or hit
            if hit:
                touched.append(project)
        if touched:
            self.save(*touched)
        return len(touched)

    # Templates
    def as_template(self, key: str) -> Optional[Project]:
        """A project without anything that belongs to this one alone."""
        project = self.get(key)
        return new_from(project, project.key, project.title) if project else None


class TemplateStore(ProjectStore):
    """The user's own templates, shared by every repository.

    A template is a project with no documents, so it is stored as one.
    """

    def __init__(self, etc_dir: str, log=None):
        self._etc = etc_dir
        super().__init__(etc_dir, etc_dir, log)

    def load(self):
        self.path = os.path.join(self._etc, TEMPLATES_DIRNAME)
        super().load()

    def add_template(self, project: Project, title: str) -> bool:
        template = new_from(project, make_key(title, self.keys()), title)
        return self.save(template)


# From the plugin's files to one file per project

def _read_json(path: str, log):
    try:
        with open(path, encoding='utf-8') as fin:
            data = json.load(fin)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        log.warning(f"Could not read '{path}': {error}")
        return {}
    return data if isinstance(data, dict) else {}


def migrate_projects(conf_dir: str, log=None) -> int:
    """Turn the MiAZProjectMgt files into one file per project, once.

    The old files are left as they are, so an older MiAZ still opens the
    repository. Everything is written to a folder beside the final one and
    renamed into place: either all the projects are there or none is, and the
    next opening tries again.
    """
    log = log or MiAZLog('MiAZ.Projects')
    target = projects_dir(conf_dir)
    if os.path.isdir(target) or not os.path.isdir(conf_dir):
        return 0
    plugin = os.path.join(conf_dir, 'plugins', 'MiAZProjectMgt', 'conf')
    used = _read_json(os.path.join(plugin, 'projects-used.json'), log)
    available = _read_json(os.path.join(plugin, 'projects-available.json'), log)
    assigned = _read_json(os.path.join(conf_dir, 'projects.json'), log)

    staging = target + '.new'
    count = 0
    path = staging
    try:
        os.makedirs(staging, exist_ok=True)
        for leftover in os.listdir(staging):
            os.unlink(os.path.join(staging, leftover))
        for key in sorted({*used, *available, *assigned} - {NO_PROJECT}):
            members = [name for name in assigned.get(key) or []
                       if isinstance(name, str)]
            title = str(used.get(key) or available.get(key) or key)
            # Neither enabled nor in use: it was out of sight, and stays so.
            shelved = key not in used and not members
            project = Project(key=key, title=title, members=members,
                              status=ARCHIVED if shelved else OPEN)
            path = os.path.join(staging, _filename(key))
            atomic_json_save(path, project.to_dict())
            count += 1
        os.rename(staging, target)
    except OSError as error:
        log.error(f"Projects were not migrated, could not write '{path}': {error}")
        for leftover in glob.glob(os.path.join(glob.escape(staging), '*')):
            try:
                os.unlink(leftover)
            except OSError:
                pass
        try:
            os.rmdir(staging)
        except OSError:
            pass
        return 0
    if count:
        log.info(f"{count} projects migrated to '{target}'")
    return count


RENAMES_POSITION = '.renames-position'


def follow_renames(store: ProjectStore, journal) -> int:
    """Apply the renames made since the store last looked.

    MiAZ renames are followed as they happen. This is for the ones an older
    MiAZ made in between, with the plugin turned off.
    """
    marker = os.path.join(store.path, RENAMES_POSITION)
    upto = journal.position()
    try:
        with open(marker, encoding='utf-8') as fin:
            position = int(fin.read().strip() or 0)
    except (OSError, ValueError):
        position = 0
    if position == upto:
        return 0
    moved = 0
    for old, new in journal.since(position):
        if os.path.exists(os.path.join(store.docs, old)):
            continue
        moved += store.rename_document(old, new)
    try:
        with open(marker, 'w', encoding='utf-8') as fout:
            fout.write(f'{upto}\n')
    except OSError as error:
        store.log.warning(f"Could not record how far projects followed renames: {error}")
    return moved
