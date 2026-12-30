#!/usr/bin/python3

"""A name with an ampersand must not reach a row as Pango markup."""

import ast
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sources():
    for top in ('MiAZ', os.path.join('data', 'resources', 'plugins')):
        for folder, _dirs, files in os.walk(os.path.join(ROOT, top)):
            for name in files:
                if name.endswith('.py'):
                    yield os.path.join(folder, name)


def _late_opt_outs(source):
    """Lines of rows given use_markup and a title in the same call."""
    return [node.lineno for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute) and node.func.attr.endswith('Row')
            and {'use_markup'} < {word.arg for word in node.keywords}
            and {'title', 'subtitle'} & {word.arg for word in node.keywords}]


def test_the_check_sees_the_mistake():
    assert _late_opt_outs("Adw.ActionRow(title=name, use_markup=False)") == [1]
    assert _late_opt_outs("Adw.ActionRow(use_markup=False)") == []


@pytest.mark.parametrize('path', sorted(_sources()), ids=lambda p: os.path.relpath(p, ROOT))
def test_markup_is_turned_off_before_the_title_is_set(path):
    """In one call GTK parses the title first, and warns on an ampersand."""
    with open(path, encoding='utf-8') as source:
        assert _late_opt_outs(source.read()) == []
