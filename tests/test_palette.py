#!/usr/bin/python3

"""The palette: one place for MiAZ's own colours, readable in both themes."""

import io
import os
import re
import tokenize

import pytest

from MiAZ.frontend.desktop.widgets.palette import (
    FIELD_COLOURS, MISSING_COLOURS, REVIEW_COLOURS, TEXT, contrast_ratio,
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
