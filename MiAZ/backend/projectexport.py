# File: projectexport.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: A project as a package: its documents and an index of them

"""The package somebody else gets: an adviser, a bank, or the user in ten
years. A folder or a ZIP file with the documents, `index.html` to read and
`index.csv` for a spreadsheet. Both list what is still missing too, since that
is the first thing the other person asks.
"""

import csv
import html
import io
import os
import shutil
import zipfile
from gettext import gettext as _
from urllib.parse import quote

from MiAZ.backend.exportnames import readable_name, unique_target
from MiAZ.backend.projects import NOT_NEEDED, RECEIVED

INDEX_HTML, INDEX_CSV = 'index.html', 'index.csv'

_PAGE = """<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
body {{ font-family: sans-serif; max-width: 70em; margin: 2em auto; padding: 0 1em; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ text-align: left; padding: 0.4em; border-bottom: 1px solid #ccc; vertical-align: top; }}
pre {{ font-family: inherit; white-space: pre-wrap; overflow-wrap: anywhere; }}
</style>
</head>
<body>
<h1>{title}</h1>
{body}
</body>
</html>
"""


def _date(value: str) -> str:
    return f'{value[:4]}-{value[4:6]}-{value[6:]}' if len(value) == 8 else value


def package_names(items, readable: bool = True) -> list:
    """[(item, name in the package)], every name different."""
    taken = {INDEX_HTML, INDEX_CSV}
    named = []
    for item in items:
        name = item.id
        if readable and item.valid:
            fields = [item.date, item.country, item.group, item.sentby_id,
                      item.purpose, item.subtitle, item.sentto_id]
            labels = [item.date, item.country_dsc, item.group_dsc,
                      item.sentby_dsc, item.purpose_dsc, item.subtitle,
                      item.sentto_dsc]
            name = readable_name(fields, item.extension, labels)
        name = unique_target(name, taken, exists=lambda _path: False)
        taken.add(name)
        named.append((item, name))
    return named


def _rows(project, named):
    """What both index files hold: the documents, then what is not there."""
    documents = []
    for item, name in named:
        expected = project.filled_by(item.id)
        documents.append([_date(item.date), item.sentby_dsc or item.sentby_id,
                          item.purpose_dsc or item.purpose, item.subtitle,
                          item.sentto_dsc or item.sentto_id,
                          expected.label if expected else '', name])
    missing = [item.label for item in project.expected
               if item.state not in (RECEIVED, NOT_NEEDED)]
    not_needed = [(item.label, item.reason) for item in project.expected
                  if item.state == NOT_NEEDED]
    return documents, missing, not_needed


def index_csv(project, named) -> str:
    documents, missing, not_needed = _rows(project, named)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow([_('Date'), _('Sent by'), _('Purpose'), _('Concept'),
                     _('Sent to'), _('Expected document'), _('File'),
                     _('Status')])
    for row in documents:
        writer.writerow(row + [_('Included')])
    for label in missing:
        writer.writerow([''] * 5 + [label, '', _('Missing')])
    for label, reason in not_needed:
        status = _('Not needed')
        writer.writerow([''] * 5 + [label, '',
                                    f'{status}: {reason}' if reason else status])
    return out.getvalue()


def index_html(project, named, notes=()) -> str:
    documents, missing, not_needed = _rows(project, named)
    escape = html.escape
    parts = []
    if project.period_from or project.period_to:
        parts.append('<p>{}: {} - {}</p>'.format(
            escape(_('Period')), escape(_date(project.period_from)),
            escape(_date(project.period_to))))
    if project.notes:
        parts.append('<p>{}</p>'.format(
            escape(project.notes).replace('\n', '<br>')))
    parts.append('<h2>{}</h2><table><tr>{}</tr>'.format(
        escape(_('Documents')),
        ''.join(f'<th>{escape(title)}</th>' for title in (
            _('Date'), _('Sent by'), _('Purpose'), _('Concept'), _('Sent to'),
            _('Expected document')))))
    for row in documents:
        cells = [escape(value) for value in row[:6]]
        cells[3] = '<a href="{}">{}</a>'.format(
            escape(_url(row[6])), cells[3] or escape(row[6]))
        parts.append('<tr>{}</tr>'.format(
            ''.join(f'<td>{cell}</td>' for cell in cells)))
    parts.append('</table>')
    if missing:
        parts.append('<h2>{}</h2><ul>{}</ul>'.format(
            escape(_('Missing')),
            ''.join(f'<li>{escape(label)}</li>' for label in missing)))
    if not_needed:
        parts.append('<h2>{}</h2><ul>{}</ul>'.format(
            escape(_('Not needed')),
            ''.join('<li>{}</li>'.format(
                escape(f'{label}: {reason}' if reason else label))
                for label, reason in not_needed)))
    if notes:
        parts.append('<h2>{}</h2>'.format(escape(_('Notes'))))
        names = {item.id: name for item, name in named}
        parts.extend(_note_html(note, names) for note in notes)
    return _PAGE.format(title=escape(project.title), body='\n'.join(parts))


def _note_html(note, names) -> str:
    """A note as it was written, under its date and what it is about."""
    heading = html.escape(note.date[:10])
    if note.document_id:
        name = names.get(note.document_id)
        heading += ' · ' + (html.escape(note.document_id) if name is None
                            else '<a href="{}">{}</a>'.format(
                                html.escape(_url(name)), html.escape(name)))
    return '<h3>{}</h3>\n<pre>{}</pre>'.format(heading, html.escape(note.body))


def _url(name: str) -> str:
    return quote(name)


def export_project(project, items, docs_dir: str, target: str,
                   readable: bool = True, report=None, notes=()) -> list:
    """Write the package and return the documents that could not be read.

    A target ending in .zip is a ZIP file, written beside its final place and
    moved there when it is complete. Any other is a folder: a new one, since
    mixing the package with files that are already there would lose which is
    which. Raises OSError when the target itself cannot be written.

    `notes` go at the end of index.html. Whoever calls decides which: they
    may hold what was never meant for the person the package is for.
    """
    named = package_names(items, readable)
    failed, done = [], []

    def step(position, name):
        if report is not None:
            report(name, position / max(len(named), 1))

    if target.lower().endswith('.zip'):
        partial = target + '.part'
        try:
            with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED) as package:
                for position, (item, name) in enumerate(named):
                    step(position, name)
                    try:
                        package.write(os.path.join(docs_dir, item.id), name)
                        done.append((item, name))
                    except FileNotFoundError:
                        failed.append(item.id)
                package.writestr(INDEX_HTML, index_html(project, done, notes))
                package.writestr(INDEX_CSV, index_csv(project, done))
            os.replace(partial, target)
        finally:
            if os.path.exists(partial):
                os.unlink(partial)
        return failed

    os.makedirs(target)
    for position, (item, name) in enumerate(named):
        step(position, name)
        try:
            shutil.copy2(os.path.join(docs_dir, item.id),
                         os.path.join(target, name))
            done.append((item, name))
        except FileNotFoundError:
            failed.append(item.id)
    for name, text in ((INDEX_HTML, index_html(project, done, notes)),
                       (INDEX_CSV, index_csv(project, done))):
        with open(os.path.join(target, name), 'w', encoding='utf-8',
                  newline='') as fout:
            fout.write(text)
    return failed
