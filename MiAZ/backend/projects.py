# File: projects.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Projects: storage, members, tasks, templates. No GTK.

"""A project is a set of documents with a purpose: a tax return, a car, a trip.

Each project is one file, <repo>/.conf/projects/<KEY>.json. It holds the names
of its documents, put there by hand, and a list of tasks: lines of text the
user ticks. The user can link one document of the project to a task, which ticks
it. MiAZ adds and links no document on its own.

Nothing here imports Gtk, Adw or Gdk: `miaz project` runs with no display.
"""

import calendar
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
from MiAZ.backend.query import parse_date
from MiAZ.backend.util import atomic_json_save

FORMAT = 1
DIRNAME = 'projects'
TEMPLATES_DIRNAME = 'project-templates'

OPEN, WAITING, DONE, ARCHIVED = 'open', 'waiting', 'done', 'archived'
STATUSES = (OPEN, WAITING, DONE, ARCHIVED)

# The key the plugin used for "belongs to no project". Never a real project.
NO_PROJECT = 'None'

# What early 0.6 projects had and these do not. `expected` is read as tasks.
RETIRED = {'rule', 'excluded', 'expected', 'repeat', 'successor'}


def projects_dir(conf_dir: str) -> str:
    return os.path.join(conf_dir, DIRNAME)


@dataclass
class Task:
    """One line of the list of a project."""

    id: str
    text: str
    done: bool = False
    # The member it was waiting for, or none. A document is on one task only.
    document: str = ''
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        data = {**self.extra, 'id': self.id, 'text': self.text,
                'done': self.done}
        if self.document:
            data['document'] = self.document
        return data

    @classmethod
    def from_dict(cls, data: dict):
        known = {'id', 'text', 'done', 'document'}
        return cls(id=str(data.get('id') or ''), text=str(data.get('text') or ''),
                   done=data.get('done') is True,
                   document=str(data.get('document') or ''),
                   extra={k: v for k, v in data.items() if k not in known})

    @classmethod
    def from_expected(cls, data: dict):
        """An expected document of early 0.6, as a task. Its date and the
        reason it was not needed stay in the text."""
        text = str(data.get('label') or '')
        done = data.get('state') in ('received', 'not-needed')
        due = parse_date(data.get('due') or '')
        remark = data.get('reason') or (due.isoformat() if due and not done else '')
        return cls(id=str(data.get('id') or ''), done=done,
                   document=str(data.get('document') or '') if done else '',
                   text=f'{text} ({remark})' if remark else text)


@dataclass
class Project:
    """One project, as its file holds it."""

    key: str
    title: str = ''
    icon: str = ''
    # One name shared with other projects, or none. There is no list of them.
    category: str = ''
    period_from: str = ''
    period_to: str = ''
    deadline: str = ''
    status: str = OPEN
    notes: str = ''
    members: List[str] = field(default_factory=list)
    tasks: List[Task] = field(default_factory=list)
    created: str = ''
    # Fields a newer MiAZ wrote. Kept and written back untouched.
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {**self.extra,
                'format': FORMAT, 'key': self.key, 'title': self.title,
                'icon': self.icon, 'category': self.category,
                'period': {'from': self.period_from, 'to': self.period_to},
                'deadline': self.deadline, 'status': self.status,
                'notes': self.notes, 'members': self.members,
                'tasks': [task.to_dict() for task in self.tasks],
                'created': self.created}

    @classmethod
    def from_dict(cls, data: dict):
        """Rebuild a project. Raises KeyError or TypeError when it is not one."""
        known = {'format', 'key', 'title', 'icon', 'category', 'period',
                 'deadline', 'status', 'notes', 'members', 'tasks', 'created', *RETIRED}
        period = data.get('period') or {}
        members = data['members']
        expected = data.get('expected') or []
        if not isinstance(data['key'], str) or not isinstance(members, list):
            raise TypeError('key or members have the wrong type')
        members = list(members)
        members += [item['document'] for item in expected
                    if item.get('document') and item['document'] not in members]
        tasks = [Task.from_expected(item) for item in expected]
        tasks += [Task.from_dict(item) for item in data.get('tasks') or []]
        linked = set()
        for task in tasks:
            if task.document in linked:
                task.document = ''
            if task.document:
                linked.add(task.document)
                if task.document not in members:
                    members.append(task.document)
        return cls(
            key=data['key'], title=data.get('title') or data['key'],
            icon=data.get('icon') or '',
            category=str(data.get('category') or ''),
            period_from=period.get('from') or '',
            period_to=period.get('to') or '',
            deadline=data.get('deadline') or '',
            status=data.get('status') or OPEN,
            notes=data.get('notes') or '',
            members=members, tasks=tasks,
            created=data.get('created') or '',
            extra={k: v for k, v in data.items() if k not in known})

    # Membership
    def includes(self, item) -> bool:
        return item.id in self.members

    def documents(self, items) -> list:
        """The members among these documents, newest first."""
        members = frozenset(self.members)
        found = [item for item in items if item.id in members]
        found.sort(key=lambda item: (item.date, item.id), reverse=True)
        return found

    def lost(self, items) -> List[str]:
        """Members that no document is called any more: renamed or deleted
        outside MiAZ."""
        present = {item.id for item in items}
        return [name for name in self.members if name not in present]

    # Tasks
    @property
    def tasks_done(self) -> int:
        return sum(1 for task in self.tasks if task.done)

    @property
    def tasks_left(self) -> int:
        return len(self.tasks) - self.tasks_done

    def get_task(self, task_id: str) -> Optional[Task]:
        return next((task for task in self.tasks if task.id == task_id), None)

    def task_of(self, document: str) -> Optional[Task]:
        """The task a document is linked to."""
        return next((task for task in self.tasks
                     if document and task.document == document), None)

    def replace_link(self, old: str, new: str = ''):
        """A linked document is called `new` now, or left the project."""
        task = self.task_of(old)
        if task is None:
            return
        task.document = new if self.task_of(new) is None else ''
        if not task.document:
            task.done = False

    def add_task(self, text: str) -> Task:
        used = {task.id for task in self.tasks}
        number = len(used) + 1
        while f't{number}' in used:
            number += 1
        task = Task(f't{number}', text)
        self.tasks.append(task)
        return task

    def move_task(self, task_id: str, steps: int) -> bool:
        """Move a task down, or up with a negative number."""
        task = self.get_task(task_id)
        if task is None:
            return False
        position = self.tasks.index(task)
        target = position + steps
        if not 0 <= target < len(self.tasks):
            return False
        self.tasks.insert(target, self.tasks.pop(position))
        return True

    def days_left(self, today=None) -> Optional[int]:
        """Days to the deadline, negative once it is past. None without one."""
        return days_until(self.deadline, today)

    @property
    def active(self) -> bool:
        """Whether there is still work to do on it."""
        return self.status in (OPEN, WAITING)

    @property
    def due(self) -> str:
        """The deadline while it still counts, YYYYMMDD. Empty without a real
        one, and once the project is over."""
        return self.deadline if self.active and self.days_left() is not None else ''


def days_until(value: str, today=None) -> Optional[int]:
    """Days to a YYYYMMDD date, negative once it is past. None without one."""
    day = parse_date(value) if value else None
    if day is None:
        return None
    return (day - (today or datetime.now().date())).days


def title_key(title: str) -> str:
    """What titles are sorted by: case and accents make no difference."""
    plain = unicodedata.normalize('NFKD', title or '')
    return ''.join(char for char in plain
                   if not unicodedata.combining(char)).casefold()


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


def shift_title(title: str, months: int) -> str:
    """'Taxes 2025' a year later is 'Taxes 2026'."""
    if months % 12:
        return title
    years = months // 12
    return re.sub(r'\b(?:19|20)\d\d\b',
                  lambda found: str(int(found.group()) + years), title)


def new_from(source: Project, key: str, title: str, months: int = 0) -> Project:
    """A new project like another, without its documents and its notes.

    The description and the tasks come along, none of them ticked, and the
    dates, moved by `months`. So do the years in the tasks.
    """
    return Project(
        key=key, title=title, icon=source.icon, category=source.category,
        notes=source.notes,
        period_from=shift_date(source.period_from, months),
        period_to=shift_date(source.period_to, months),
        deadline=shift_date(source.deadline, months),
        tasks=[Task(task.id, shift_title(task.text, months))
               for task in source.tasks],
        created=datetime.now().strftime('%Y%m%d'))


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
        return sorted(found, key=lambda project: (title_key(project.title),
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

    # Categories
    def categories(self) -> List[str]:
        """The categories in use, by name."""
        return sorted({project.category for project in self._projects.values()
                       if project.category}, key=str.casefold)

    def in_category(self, name: str) -> List[Project]:
        return [project for project in self.all() if project.category == name]

    def spell_category(self, name: str, leaving: str = '') -> str:
        """A typed category the way it is written already: 'taxes' is Taxes.
        `leaving` is one about to go, whose spelling does not count."""
        name = ' '.join((name or '').split())
        return next((known for known in self.categories() if known != leaving
                     and known.casefold() == name.casefold()), name)

    def rename_category(self, old: str, new: str) -> bool:
        """Change a category in all its projects. The name of another one
        joins both."""
        new, projects = self.spell_category(new, leaving=old), self.in_category(old)
        if not old or not new or new == old or not projects:
            return False
        for project in projects:
            project.category = new
        return self.save(*projects)

    def choose_category(self, name: str, keys, leaving=()) -> bool:
        """Put these projects in a category, whatever theirs was, and take
        the `leaving` ones out of it."""
        name = self.spell_category(name)
        if not name:
            return False
        touched = []
        for project in self.all():
            wanted = (name if project.key in keys
                      else '' if project.key in leaving and project.category == name
                      else project.category)
            if wanted != project.category:
                project.category = wanted
                touched.append(project)
        return not touched or self.save(*touched)

    def remove_category(self, name: str) -> List[str]:
        """Its projects stay, without a category. Returns their keys."""
        projects = self.in_category(name) if name else []
        for project in projects:
            project.category = ''
        if projects:
            self.save(*projects)
        return [project.key for project in projects]

    def put_in_category(self, name: str, keys) -> bool:
        """Give a category to those of these projects that have none."""
        projects = [project for project in map(self.get, keys)
                    if project is not None and not project.category]
        for project in projects:
            project.category = self.spell_category(name)
        return bool(projects) and self.save(*projects)

    # Membership
    def projects_of(self, item, archived: bool = True) -> List[Project]:
        """The projects a document is in."""
        return [project for project in self.all(archived)
                if project.includes(item)]

    def add(self, key: str, documents) -> int:
        """Put documents in a project. Returns how many were not there."""
        project = self.get(key)
        if project is None:
            return 0
        added = [name for name in dict.fromkeys(documents)
                 if name not in project.members]
        if added:
            project.members.extend(added)
            self.save(project)
        return len(added)

    def remove(self, key: str, documents) -> int:
        """Take documents out of a project. Returns how many left."""
        project = self.get(key)
        if project is None:
            return 0
        removed = [name for name in documents if name in project.members]
        if removed:
            project.members = [name for name in project.members
                               if name not in removed]
            for name in removed:
                project.replace_link(name)
            self.save(project)
        return len(removed)

    def replace_member(self, key: str, old: str, new: Optional[str]) -> bool:
        """A document that went away is this one now, or nothing any more."""
        project = self.get(key)
        if project is None or old not in project.members:
            return False
        project.members.remove(old)
        if new is not None and new not in project.members:
            project.members.append(new)
        project.replace_link(old, new or '')
        return self.save(project)

    # Tasks with a document
    def link(self, key: str, task_id: str, document: str) -> bool:
        """Link a document to a task and tick it. The document joins the
        project, and leaves the task it was on. One that was here before stays
        in the project."""
        project = self.get(key)
        task = project.get_task(task_id) if project is not None else None
        if task is None or not document:
            return False
        if project.task_of(document) is not task:
            project.replace_link(document)
        task.document, task.done = document, True
        if document not in project.members:
            project.members.append(document)
        return self.save(project)

    def unlink(self, key: str, task_id: str) -> bool:
        """Take the document off a task, which is open again. The document
        stays in the project."""
        project = self.get(key)
        task = project.get_task(task_id) if project is not None else None
        if task is None or not task.document:
            return False
        project.replace_link(task.document)
        return self.save(project)

    # Keeping names in step
    def rename_document(self, old: str, new: str) -> int:
        """A document has a new name. Returns how many projects held it."""
        touched = []
        for project in self._projects.values():
            names = project.members
            if old not in names:
                continue
            position = names.index(old)
            if new in names:
                names.pop(position)
            else:
                names[position] = new
            project.replace_link(old, new)
            touched.append(project)
        if touched:
            self.save(*touched)
        return len(touched)

    def forget_documents(self, names) -> int:
        """Documents deleted in MiAZ leave their projects."""
        names = set(names)
        touched = []
        for project in self._projects.values():
            kept = [name for name in project.members if name not in names]
            if len(kept) != len(project.members):
                for name in names:
                    project.replace_link(name)
                project.members = kept
                touched.append(project)
        if touched:
            self.save(*touched)
        return len(touched)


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

    def named(self, title: str) -> Optional[Project]:
        """The template with this name, however it is written."""
        wanted = ' '.join((title or '').split()).casefold()
        return next((template for template in self.all()
                     if template.title.casefold() == wanted), None)

    def rename(self, key: str, title: str) -> bool:
        """Refused when another template has the name."""
        template, title = self.get(key), ' '.join((title or '').split())
        if template is None or not title or self.named(title) not in (None, template):
            return False
        template.title = title
        return self.save(template)

    def add_template(self, project: Project, title: str) -> bool:
        """Save the shape of a project, in place of the template with that
        name if there is one. The dates are of that project alone."""
        title = ' '.join(title.split())
        known = self.named(title)
        key = known.key if known else make_key(title, self.keys())
        template = new_from(project, key, title)
        template.period_from = template.period_to = template.deadline = ''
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
