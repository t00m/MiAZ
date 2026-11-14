#!/usr/bin/python3

"""How MiAZImportFromScan splits a scanner command typed by the user."""

import importlib.util
import os

import pytest

PLUGIN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                      'data', 'resources', 'plugins', 'MiAZImportFromScan', 'scan.py')


@pytest.fixture(scope='module')
def scan():
    spec = importlib.util.spec_from_file_location('miaz_scan_plugin', PLUGIN)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_command_is_split_like_a_shell_would(scan):
    assert scan.command_argv("simple-scan --device 'my scanner'") == [
        'simple-scan', '--device', 'my scanner']


def test_an_unbalanced_quote_is_refused(scan):
    with pytest.raises(ValueError):
        scan.command_argv("simple-scan 'oops")


def test_an_empty_command_is_refused(scan):
    with pytest.raises(ValueError):
        scan.command_argv('   ')
