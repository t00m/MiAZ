#!/usr/bin/python3

"""The filename line at the top of the rename dialog."""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from MiAZ.frontend.desktop.widgets.rename import (  # noqa: E402
    SEGMENT_CHANGED, SEGMENT_PROBLEM, changed_fields, filename_line_markup)

OLD = ['99991231', 'ES', 'HOU', 'BANK', 'INV', 'Q1', 'JOHNDOE']
OK = [False] * 7


def test_an_unchanged_name_has_no_highlight():
    markup = filename_line_markup(OLD, OLD, OK, 'pdf')
    assert SEGMENT_CHANGED not in markup and SEGMENT_PROBLEM not in markup
    assert markup.endswith('.pdf</span>')


def test_a_changed_field_is_tinted():
    new = ['20240315'] + OLD[1:]
    markup = filename_line_markup(new, OLD, OK, 'pdf')
    assert f'<span {SEGMENT_CHANGED}>20240315</span>' in markup
    assert changed_fields(new, OLD) == 1


def test_a_problem_wins_over_a_change():
    new = OLD[:3] + [''] + OLD[4:]
    problems = [False, False, False, True, False, False, False]
    markup = filename_line_markup(new, OLD, problems, 'pdf')
    assert f'<span {SEGMENT_PROBLEM}>?</span>' in markup


def test_values_are_escaped():
    new = OLD[:5] + ['A&B<C'] + OLD[6:]
    markup = filename_line_markup(new, OLD, OK, 'pdf')
    assert 'A&amp;B&lt;C' in markup
