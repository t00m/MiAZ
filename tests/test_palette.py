#!/usr/bin/python3

"""The palette: one place for MiAZ's own colours, readable in both themes."""

import io
import os
import re
import tokenize

import pytest

from MiAZ.frontend.desktop.widgets.palette import (
    FIELD_COLOURS, FILTER_COLOURS, MISSING_COLOURS, REVIEW_COLOURS, TEXT, contrast_ratio,
    stylesheet)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESKTOP = os.path.join(ROOT, 'MiAZ', 'frontend', 'desktop')

# A colour written as a value: #rgb, #rrggbb (with or without alpha), rgb() or
# rgba(). Only string literals are read, so a comment is never an offender.
COLOUR = re.compile(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{3}\b|\brgba?\(')


def test_contrast_ratio_matches_the_wcag_formula():
    assert contrast_ratio('#000000', '#ffffff') == pytest.approx(21.0)
    assert contrast_ratio('#ffffff', '#ffffff') == pytest.approx(1.0)
    # The order of the two colours does not matter.
    assert contrast_ratio('#777777', '#ffffff') == pytest.approx(
        contrast_ratio('#ffffff', '#777777'))
    assert contrast_ratio('#777777', '#ffffff') == pytest.approx(4.48, abs=0.01)


def test_every_field_has_a_light_and_a_dark_colour():
    assert set(FIELD_COLOURS) == {
        'Date', 'Country', 'Group', 'SentBy', 'Purpose', 'Concept', 'SentTo'}
    for field, pair in FIELD_COLOURS.items():
        assert len(pair) == 2 and pair[0] != pair[1], field


@pytest.mark.parametrize('theme', [0, 1])
def test_field_text_meets_aa_on_its_pill(theme):
    for field, pair in FIELD_COLOURS.items():
        assert contrast_ratio(TEXT[theme], pair[theme]) >= 4.5, field
    assert contrast_ratio(TEXT[theme], MISSING_COLOURS[theme]) >= 4.5


def test_review_button_meets_aa_in_both_themes():
    assert len(REVIEW_COLOURS) == 4, 'light, light checked, dark, dark checked'
    for fg, bg in REVIEW_COLOURS:
        assert contrast_ratio(fg, bg) >= 4.5, (fg, bg)


def test_the_stylesheet_has_a_dark_block_for_every_coloured_class():
    css = stylesheet()
    light, _sep, dark = css.partition('@media (prefers-color-scheme: dark)')
    assert dark, 'no dark block'
    for selector in ('.miaz-pill', '.miaz-pill-Date', '.miaz-chip',
                     '.miaz-chip-SentTo', '.miaz-timeline-head',
                     '.miaz-timeline-body', '.miaz-bubble-in', '.miaz-bubble-out',
                     '.miaz-filename-row label', '.miaz-header-Extension',
                     'button.miaz-review', '.miaz-postit'):
        assert selector in light, selector
        assert selector in dark, selector


def _string_literals(path):
    with open(path, 'rb') as handle:
        source = handle.read()
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type == tokenize.STRING:
            yield token.start[0], token.string


def test_no_widget_module_defines_colours_outside_the_palette():
    offenders = []
    folders = [os.path.join(DESKTOP, 'widgets'), os.path.join(DESKTOP, 'services')]
    for folder in folders:
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.py') or name == 'palette.py':
                continue
            path = os.path.join(folder, name)
            for line, text in _string_literals(path):
                if COLOUR.search(text):
                    offenders.append(f'{os.path.relpath(path, ROOT)}:{line}')
    assert offenders == []


# ── The cascade between the palette and the shape stylesheets ───────────────
#
# GTK picks between providers before it compares specificity: at equal
# priority the provider added later wins. Each widget installs the palette and
# then its own shape provider, so the shape rules always win. A shape rule
# that sets, even through a shorthand, a property the palette colours on the
# same element throws the palette's value away (`border: 1px solid` resets the
# border colour to currentColor). Shape rules must stay off those properties.

RULE = re.compile(r'([^{}]+)\{([^{}]*)\}')
CLASS = re.compile(r'\.([A-Za-z_][A-Za-z0-9_-]*)')
SIDES = ('top', 'right', 'bottom', 'left')


def _longhands(prop):
    """The longhand properties a CSS property sets."""
    prop = prop.strip().lower()
    if prop == 'border':
        return {f'border-{s}-{p}' for s in SIDES for p in ('width', 'style', 'color')}
    if prop in {f'border-{s}' for s in SIDES}:
        return {f'{prop}-{p}' for p in ('width', 'style', 'color')}
    if prop in ('border-width', 'border-style', 'border-color'):
        part = prop.split('-')[1]
        return {f'border-{s}-{part}' for s in SIDES}
    if prop == 'background':
        return {'background-color', 'background-image', 'background-position',
                'background-size', 'background-repeat', 'background-clip',
                'background-origin', 'background-blend-mode'}
    if prop == 'outline':
        return {'outline-width', 'outline-style', 'outline-color'}
    return {prop}


def _rules(css):
    """(classes, longhands) for each rule of a stylesheet."""
    for selector, body in RULE.findall(css):
        classes = set(CLASS.findall(selector))
        if not classes:
            continue
        props = set()
        for declaration in body.split(';'):
            if ':' in declaration:
                props |= _longhands(declaration.split(':', 1)[0])
        yield classes, props


def _related(a, b):
    """Two classes that land on one element: the same, or one a variant of
    the other (.miaz-timeline-head and .miaz-timeline-head-a)."""
    return a == b or a.startswith(b + '-') or b.startswith(a + '-')


def _shape_stylesheets():
    import ast
    folders = [os.path.join(DESKTOP, 'widgets'), os.path.join(DESKTOP, 'services')]
    for folder in folders:
        for name in sorted(os.listdir(folder)):
            if not name.endswith('.py') or name == 'palette.py':
                continue
            path = os.path.join(folder, name)
            with open(path, encoding='utf-8') as handle:
                tree = ast.parse(handle.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
                    value = node.value
                    if isinstance(value, bytes):
                        value = value.decode('utf-8', 'replace')
                    if '{' in value and '.miaz' in value:
                        yield f'{os.path.relpath(path, ROOT)}:{node.lineno}', value


def test_the_rule_reader_sees_a_shorthand_reset():
    palette_rules = list(_rules('.miaz-x-a { border-color: #cfcf7a; }'))
    shape_rules = list(_rules('.miaz-x { border: 1px solid; }'))
    (pclasses, pprops), = palette_rules
    (sclasses, sprops), = shape_rules
    assert any(_related(a, b) for a in pclasses for b in sclasses)
    assert pprops & sprops


def test_no_shape_rule_overrides_a_palette_colour():
    coloured = list(_rules(stylesheet()))
    offenders = []
    for where, css in _shape_stylesheets():
        for sclasses, sprops in _rules(css):
            for pclasses, pprops in coloured:
                if not any(_related(a, b) for a in sclasses for b in pclasses):
                    continue
                clash = sprops & pprops
                if clash:
                    offenders.append(
                        f'{where}: .{"/.".join(sorted(sclasses))} sets '
                        f'{", ".join(sorted(clash))} which the palette colours on '
                        f'.{"/.".join(sorted(pclasses))}')
    assert sorted(set(offenders)) == []


# Spec 001, AC-20.2: file type colours, used only when the user turns them on.
# An icon is not text, so the bar is 3:1 (WCAG 1.4.11), against the view.
VIEW_BACKGROUND = ('#ffffff', '#1e1e1e')


def test_filetype_colours_meet_3_to_1():
    from MiAZ.frontend.desktop.widgets.palette import FILETYPE_COLOURS
    families = {'pdf', 'image', 'text', 'document', 'spreadsheet', 'presentation',
                'archive'}
    assert set(FILETYPE_COLOURS) == families
    weak = []
    for family, pair in FILETYPE_COLOURS.items():
        for theme, colour in enumerate(pair):
            ratio = contrast_ratio(colour, VIEW_BACKGROUND[theme])
            if ratio < 3:
                weak.append(f'{family} {("light", "dark")[theme]} {colour}: {ratio:.2f}')
    assert weak == []
    css = stylesheet()
    for family in families:
        assert f'.miaz-filetype-colour .miaz-filetype-{family}' in css


@pytest.mark.parametrize('theme', [0, 1])
def test_a_highlighted_filter_keeps_its_text_readable(theme):
    assert set(FIELD_COLOURS) < set(FILTER_COLOURS)
    for key, pair in FILTER_COLOURS.items():
        assert contrast_ratio(TEXT[theme], pair[theme]) >= 4.5, key


def test_every_filter_colour_has_a_rule_in_both_themes():
    from MiAZ.frontend.desktop.widgets.palette import _rules
    for theme in (0, 1):
        css = '\n'.join(_rules(theme))
        for key, pair in FILTER_COLOURS.items():
            assert f'dropdown.miaz-filter-{key} > button' in css, key
            assert pair[theme] in css, key
