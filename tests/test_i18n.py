#!/usr/bin/python3

"""
Tests for the translation catalogue.

po/POTFILES is a hand-written list, and nothing checked it. It kept naming
MiAZ/backend/history.py and the seven files of MiAZAIChat months after both were
deleted, and xgettext stops at the first file it cannot open: `ninja miaz-pot`
printed one error and wrote nothing, so the catalogue silently stopped moving.
Three files that do call gettext had never been listed either.
"""

import ast
import os

POTFILES = os.path.join('po', 'POTFILES')
LINGUAS = os.path.join('po', 'LINGUAS')

# Where translatable Python lives. Everything else (tests, scripts, packaging)
# is not shipped to a user and has no interface to translate.
SOURCE_DIRS = [
    os.path.join('MiAZ'),
    os.path.join('data', 'resources', 'plugins'),
]

# The gettext aliases MiAZ uses. N_ marks a string for extraction without
# translating it there and then.
GETTEXT_NAMES = {'_', 'N_'}


def listed_files():
    with open(POTFILES, encoding='utf-8') as potfiles:
        return [line.strip() for line in potfiles if line.strip()]


def listed_languages():
    with open(LINGUAS, encoding='utf-8') as linguas:
        return [line.strip() for line in linguas
                if line.strip() and not line.startswith('#')]


def catalogue_files():
    return sorted(name[:-3] for name in os.listdir('po') if name.endswith('.po'))


def python_files(root):
    for base, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d != '__pycache__']
        for name in names:
            if name.endswith('.py'):
                yield os.path.join(base, name)


def calls_gettext(path):
    with open(path, encoding='utf-8') as source:
        tree = ast.parse(source.read(), filename=path)
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in GETTEXT_NAMES:
                return True
    return False


def test_every_listed_file_exists():
    """A path that no longer exists breaks extraction for every file after it,
    which is a failure nobody sees unless they read the ninja output.
    """
    missing = [path for path in listed_files() if not os.path.exists(path)]
    assert missing == [], (
        f"po/POTFILES names files that are gone: {missing}. "
        f"Remove them, or extraction writes nothing at all.")


def test_every_file_calling_gettext_is_listed():
    """A file left out is a screen the user reads in English whatever their
    language, and nothing says so.
    """
    listed = set(listed_files())
    unlisted = []
    for root in SOURCE_DIRS:
        for path in python_files(root):
            key = path.replace(os.sep, '/')
            if key not in listed and calls_gettext(path):
                unlisted.append(key)
    assert sorted(unlisted) == [], (
        f"These files call gettext but are not in po/POTFILES: "
        f"{sorted(unlisted)}. Their strings are never extracted.")


def test_no_duplicate_entries():
    """A file listed twice makes xgettext read it twice and doubles its
    references in the pot, which is noise in every po file after the merge.
    """
    listed = listed_files()
    seen = set()
    twice = sorted({path for path in listed if path in seen or seen.add(path)})
    assert twice == [], f"po/POTFILES lists these more than once: {twice}"


def test_linguas_and_catalogues_agree():
    """meson builds one mo per language in LINGUAS. A language listed with no
    po file fails the build; a po file left behind after a language is dropped
    is merged on every update and installed by nobody.
    """
    assert listed_languages() == catalogue_files(), (
        f"po/LINGUAS says {listed_languages()} and po/ holds "
        f"{catalogue_files()}.")


# A placeholder that is a number of things, inside _() rather than ngettext().
COUNT_PLACEHOLDER = r'\{(count|n|num_items|num_docs|total|number)\}'

# Strings already there when this check was added, by file. Some are fine as
# they are ("Group {number} of {total}" is not a plural); the rest are known
# debt. A file may lose entries here, never gain them.
KNOWN_COUNT_STRINGS = {
    'MiAZ/backend/importer.py': 1,
    'MiAZ/frontend/console/cli.py': 2,
    'MiAZ/frontend/desktop/services/massrename.py': 1,
    'MiAZ/frontend/desktop/services/notes.py': 3,
    'MiAZ/frontend/desktop/widgets/assistant.py': 1,
    'MiAZ/frontend/desktop/widgets/configview.py': 1,
    'MiAZ/frontend/desktop/widgets/dr.py': 2,
    'MiAZ/frontend/desktop/widgets/notesallview.py': 3,
    'MiAZ/frontend/desktop/widgets/noteslistview.py': 6,
    'MiAZ/frontend/desktop/widgets/notespostit.py': 1,
    'MiAZ/frontend/desktop/widgets/selector.py': 2,
    'MiAZ/frontend/desktop/widgets/settings.py': 1,
    'MiAZ/frontend/desktop/widgets/workspace.py': 1,
    'data/resources/plugins/MiAZDoctor/doctor.py': 1,
    'data/resources/plugins/MiAZInsights/insights/render.py': 7,
    'data/resources/plugins/MiAZOCR/ocr.py': 2,
    'data/resources/plugins/MiAZProjectMgt/projmgt.py': 1,
}


def test_counts_use_plural_forms():
    """"1 documents" is wrong in English and worse in languages with more
    than two plural forms. A string with a count in it goes through ngettext.
    """
    import re
    pattern = re.compile(COUNT_PLACEHOLDER)
    found = {}
    for root in SOURCE_DIRS:
        for path in python_files(root):
            with open(path, encoding='utf-8') as source:
                tree = ast.parse(source.read(), filename=path)
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                        and node.func.id == '_' and node.args
                        and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)
                        and pattern.search(node.args[0].value)):
                    key = path.replace(os.sep, '/')
                    found[key] = found.get(key, 0) + 1
    grown = {path: count for path, count in found.items()
             if count > KNOWN_COUNT_STRINGS.get(path, 0)}
    assert grown == {}, (
        f"Use ngettext for strings with a count in them: {grown}")


# Spec 001, AC-22.1: the icon settings reach the Spanish catalogue.
ICON_SETTING_STRINGS = ['List icons', 'Card icons', 'Colour file type icons', '{size} px']


def _translations(path):
    """msgid to msgstr, for single-line entries, which these are."""
    entries = {}
    msgid = None
    with open(path, encoding='utf-8') as catalogue:
        for line in catalogue:
            if line.startswith('msgid "'):
                msgid = line[7:].rstrip('\n')[:-1]
            elif line.startswith('msgstr "') and msgid is not None:
                entries[msgid] = line[8:].rstrip('\n')[:-1]
                msgid = None
    return entries


import pytest  # noqa: E402


@pytest.mark.xfail(strict=True, reason='spec 001 T-10')
def test_icon_settings_are_translated():
    spanish = _translations(os.path.join('po', 'es_ES.po'))
    untranslated = [s for s in ICON_SETTING_STRINGS if not spanish.get(s)]
    assert untranslated == []
