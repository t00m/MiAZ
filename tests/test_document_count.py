#!/usr/bin/python3

"""The sidebar counter says what its numbers are."""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from MiAZ.frontend.desktop.widgets.mainwindow import document_count_text  # noqa: E402


def n(value):
    """A number as the current locale writes it, which is what the counter uses."""
    return f'{value:n}'


def test_everything_shown_says_only_the_total():
    assert document_count_text(0, 1322, 1322) == f'{n(1322)} documents'


def test_a_filter_says_how_many_of_the_total():
    assert document_count_text(0, 1291, 1322) == f'{n(1291)} of {n(1322)} documents'


def test_a_selection_gets_a_line_of_its_own():
    assert document_count_text(3, 1291, 1322) == f'{n(1291)} of {n(1322)} documents\n3 selected'


def test_one_document_is_singular():
    assert document_count_text(1, 1, 1) == '1 document\n1 selected'
