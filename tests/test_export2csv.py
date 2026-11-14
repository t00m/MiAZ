#!/usr/bin/python3

"""MiAZExport2CSV: one row per document, with the fields in their columns."""

import csv
import importlib.util
import os

import pytest

from MiAZ.backend.util import MiAZUtil

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      'data', 'resources', 'plugins', 'MiAZExport2CSV', 'export2csv.py')


@pytest.fixture(scope='module')
def plugin():
    spec = importlib.util.spec_from_file_location('miaz_export2csv_plugin', PLUGIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope='module')
def util():
    return MiAZUtil(object())


def test_an_extra_hyphen_does_not_add_a_column(plugin, util):
    """The fields are read the way MiAZ reads them everywhere else
    (util.get_fields), so the row always has seven fields and the extension."""
    name = '20260101-ES-FIN-BANKX-INV-rent-march-JOHNDOE.pdf'
    row = plugin.document_row(util, name)
    assert row[:7] == list(util.get_fields(name))
    assert row[3] == 'BANKX'
    assert row[-1] == 'pdf'
    assert len(row) == 8


def test_the_file_has_a_header_and_one_row_per_document(plugin, util, tmp_path):
    target = tmp_path / 'out.csv'
    rows = [plugin.document_row(util, '20260101-ES-FIN-BANKX-INV-rent-JOHNDOE.pdf')]
    plugin.write_csv(str(target), ['Date'] * 8, rows)
    with open(target, newline='', encoding='utf-8') as source:
        read = list(csv.reader(source))
    assert read[1] == ['20260101', 'ES', 'FIN', 'BANKX', 'INV', 'rent', 'JOHNDOE', 'pdf']
