#!/usr/bin/python3

"""The order and the search of the plugin list, without a display."""

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from MiAZ.frontend.desktop.widgets.pluginlist import (  # noqa: E402
    help_id_from_url, matches, plugin_rows)

INDEX = {
    'B': {'Name': 'B', 'Category': 'Interface', 'Subcategory': 'Display', 'Description': 'Bigger font'},
    'C': {'Name': 'C', 'Category': 'Documents', 'Subcategory': 'Export', 'Description': 'Export to CSV'},
    'A': {'Name': 'A', 'Category': 'Documents', 'Subcategory': 'Annotation', 'Description': 'Notes'},
    'Z': {'Name': 'Z', 'Category': 'Zebra', 'Subcategory': 'X', 'Description': 'Odd one'},
}


def test_categories_come_in_reading_order_then_the_rest():
    assert [c for c, _i in plugin_rows(INDEX)] == ['Documents', 'Interface', 'Zebra']


def test_plugins_are_sorted_by_subcategory_then_description():
    documents = dict(plugin_rows(INDEX))['Documents']
    assert [i['Name'] for i in documents] == ['A', 'C']


def test_the_help_id_is_read_from_the_help_link():
    assert help_id_from_url('https://t00m.github.io/MiAZ/go.html?id=plugin-export2dir') == 'plugin-export2dir'
    assert help_id_from_url('') == ''
    assert help_id_from_url('https://example.org/') == ''


def test_search_looks_at_what_a_user_reads():
    assert matches(INDEX['C'], 'csv')
    assert matches(INDEX['C'], 'export')
    assert matches(INDEX['C'], 'documents')
    assert not matches(INDEX['C'], 'font')
    assert matches(INDEX['C'], '')
