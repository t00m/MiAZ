"""Icon sizes chosen in Preferences (spec 001, R-14 to R-17).

The values live in the App configuration. A value MiAZ does not offer, or
none at all, gives the default, and a bad one is reported once per key.
"""
import logging

import pytest


class FakeConfig(dict):
    def set(self, key, value):
        self[key] = value


class FakeApp:
    def __init__(self, values=None):
        self.appconf = FakeConfig(values or {})

    def get_config(self, name):
        return self.appconf if name == 'App' else None


class _Recorder(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture
def miaz_log():
    """Records off the 'MiAZ' logger, which does not propagate to caplog."""
    from MiAZ.backend.log import ROOT as LOG_ROOT
    handler = _Recorder()
    logger = logging.getLogger(LOG_ROOT)
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


def _iconstyle():
    """The module under test, imported in the test so a missing module fails it."""
    from MiAZ.frontend.desktop.widgets import iconstyle
    iconstyle._warned.clear()
    return iconstyle


# R-17 with nothing stored.

@pytest.mark.xfail(strict=True, reason='spec 001 T-5')
def test_missing_values_give_the_defaults(miaz_log):
    iconstyle = _iconstyle()
    app = FakeApp()
    assert iconstyle.get_list_size(app) == 16
    assert iconstyle.get_card_size(app) == 48
    assert iconstyle.get_filetype_colour(app) is False
    assert [r for r in miaz_log.records if r.levelno >= logging.WARNING] == []


# AC-17.1

@pytest.mark.xfail(strict=True, reason='spec 001 T-5')
def test_bad_values_fall_back_to_defaults(miaz_log):
    iconstyle = _iconstyle()
    app = FakeApp({'icon-size-list': 'huge', 'icon-size-card': 7})
    for _again in range(2):
        assert iconstyle.get_list_size(app) == 16
        assert iconstyle.get_card_size(app) == 48
    warnings = [r.getMessage() for r in miaz_log.records if r.levelno == logging.WARNING]
    assert len(warnings) == 2
    assert any('icon-size-list' in w for w in warnings)
    assert any('icon-size-card' in w for w in warnings)


@pytest.mark.xfail(strict=True, reason='spec 001 T-5')
def test_offered_values_are_kept():
    iconstyle = _iconstyle()
    app = FakeApp()
    iconstyle.set_list_size(app, 24)
    iconstyle.set_card_size(app, 64)
    iconstyle.set_filetype_colour(app, True)
    assert app.appconf == {'icon-size-list': 24, 'icon-size-card': 64,
                           'filetype-icon-colour': True}
    assert iconstyle.get_list_size(app) == 24
    assert iconstyle.get_card_size(app) == 64
    assert iconstyle.get_filetype_colour(app) is True
    with pytest.raises(ValueError):
        iconstyle.set_list_size(app, 20)
