#!/usr/bin/python3

"""
Unit tests for the pure load-failure text formatters in the plugin system.

The module imports gi/Peas, so the test sets the versions first (the app does
the same). The formatters are module-level and side-effect free, so importing
the module needs no running app and no display.
"""

import gi
gi.require_version('Peas', '2')
gi.require_version('Gtk', '4.0')

from MiAZ.frontend.desktop.services import pluginsystem as ps
from MiAZ.backend.log import MiAZLog


def test_toast_singular():
    assert ps.format_load_failure_toast(1) == \
        '1 plugin failed to load. See Settings > Plugins.'


def test_toast_plural():
    assert ps.format_load_failure_toast(3) == \
        '3 plugins failed to load. See Settings > Plugins.'


def test_banner_single_lists_name_and_reason():
    failures = {'notes': {'name': 'MiAZNotes', 'reason': "No module named 'lib'"}}
    assert ps.format_load_failure_banner(failures) == \
        "MiAZNotes failed to load: No module named 'lib'"


def test_banner_joins_multiple():
    failures = {
        'a': {'name': 'PluginA', 'reason': 'r1'},
        'b': {'name': 'PluginB', 'reason': 'r2'},
    }
    out = ps.format_load_failure_banner(failures)
    assert 'PluginA failed to load: r1' in out
    assert 'PluginB failed to load: r2' in out
    assert '; ' in out


def test_banner_empty_is_blank():
    assert ps.format_load_failure_banner({}) == ''


# ---------------------------------------------------------------------------
# Plugin source directory and icon
# ---------------------------------------------------------------------------

import logging  # noqa: E402
import os  # noqa: E402

import pytest  # noqa: E402


class FakeApp:
    """Just enough app for MiAZPlugin: services and the environment."""

    def __init__(self, env, services=None):
        self._env = env
        self._services = services or {}

    def get_env(self):
        return self._env

    def get_service(self, name):
        return self._services.get(name)


def make_env(system_dir, user_dir):
    return {'GPATH': {'PLUGINS': str(system_dir)}, 'LPATH': {'PLUGINS': str(user_dir)}}


def make_plugin(app, name='MiAZProjectMgt', module='projmgt'):
    plugin = ps.MiAZPlugin(app)
    # register() creates repository directories, which a unit test has no use
    # for; these two attributes are all it sets that matters here.
    plugin.info = {'Name': name, 'Module': module}
    plugin.name = name
    return plugin


@pytest.fixture
def dirs(tmp_path):
    system = tmp_path / 'system'
    user = tmp_path / 'user'
    system.mkdir()
    user.mkdir()
    return system, user


def test_source_dir_found_by_plugin_name(dirs):
    # The bundled layout: folder MiAZProjectMgt holding module projmgt.py.
    system, user = dirs
    (system / 'MiAZProjectMgt').mkdir()
    plugin = make_plugin(FakeApp(make_env(system, user)))
    assert plugin.get_source_dir() == str(system / 'MiAZProjectMgt')


def test_source_dir_found_by_module_name(dirs):
    system, user = dirs
    (system / 'projmgt').mkdir()
    plugin = make_plugin(FakeApp(make_env(system, user)))
    assert plugin.get_source_dir() == str(system / 'projmgt')


def test_source_dir_looks_in_the_user_directory_too(dirs):
    system, user = dirs
    (user / 'MiAZProjectMgt').mkdir()
    plugin = make_plugin(FakeApp(make_env(system, user)))
    assert plugin.get_source_dir() == str(user / 'MiAZProjectMgt')


def test_source_dir_is_none_when_nothing_matches(dirs):
    system, user = dirs
    plugin = make_plugin(FakeApp(make_env(system, user)))
    assert plugin.get_source_dir() is None


def test_icon_path_prefers_svg_over_png(dirs):
    system, user = dirs
    source = system / 'MiAZProjectMgt'
    source.mkdir()
    (source / 'icon.png').write_bytes(b'png')
    plugin = make_plugin(FakeApp(make_env(system, user)))
    assert plugin.get_icon_path() == str(source / 'icon.png')
    (source / 'icon.svg').write_text('<svg/>')
    assert plugin.get_icon_path() == str(source / 'icon.svg')


def test_icon_name_falls_back_to_the_default(dirs):
    system, user = dirs
    (system / 'MiAZProjectMgt').mkdir()
    plugin = make_plugin(FakeApp(make_env(system, user)))
    # No icon file shipped: every plugin still has an icon to show.
    assert plugin.get_icon_name() == ps.PLUGIN_DEFAULT_ICON


def test_icon_name_exports_the_plugin_icon(dirs, tmp_path):
    from MiAZ.frontend.desktop.services.icm import MiAZIconManager

    system, user = dirs
    source = system / 'MiAZProjectMgt'
    source.mkdir()
    (source / 'icon.svg').write_text('<svg/>')
    exported = tmp_path / 'icons'

    env = make_env(system, user)
    env['LPATH']['ICONS'] = str(exported)
    app = FakeApp(env)
    app._services['icons'] = MiAZIconManager(app)

    plugin = make_plugin(app)
    assert plugin.get_icon_name() == 'miaz-plugin-projmgt'
    assert os.path.isfile(exported / 'miaz-plugin-projmgt.svg')


# Spec 001: plugin icons as symbolic, the old name kept for out-of-tree plugins.

SINGLE_COLOUR_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
                     '<path fill="#2e3436" d="M1 1h14v14H1z"/></svg>')


class _Recorder(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture
def miaz_debug_log():
    """DEBUG records off the 'MiAZ' logger, which does not propagate to caplog."""
    from MiAZ.backend.log import ROOT as LOG_ROOT
    logger = logging.getLogger(LOG_ROOT)
    handler = _Recorder()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    yield handler
    logger.setLevel(level)
    logger.removeHandler(handler)


def _app_exporting_to(env, exported):
    from MiAZ.frontend.desktop.services.icm import MiAZIconManager
    env['LPATH']['ICONS'] = str(exported)
    app = FakeApp(env)
    app._services['icons'] = MiAZIconManager(app)
    return app


@pytest.mark.xfail(strict=True, reason='spec 001 T-9')
def test_plugin_icon_exported_under_both_names(dirs, tmp_path):
    system, user = dirs
    source = system / 'MiAZProjectMgt'
    source.mkdir()
    (source / 'icon.svg').write_text(SINGLE_COLOUR_SVG)
    exported = tmp_path / 'icons'
    plugin = make_plugin(_app_exporting_to(make_env(system, user), exported))

    assert plugin.get_icon_name() == 'miaz-plugin-projmgt-symbolic'
    assert (exported / 'miaz-plugin-projmgt-symbolic.svg').is_file()
    assert (exported / 'miaz-plugin-projmgt.svg').is_file()


@pytest.mark.xfail(strict=True, reason='spec 001 T-9')
def test_raster_plugin_icon_still_exported(dirs, tmp_path, miaz_debug_log):
    system, user = dirs
    source = system / 'MiAZProjectMgt'
    source.mkdir()
    (source / 'icon.png').write_bytes(b'png')
    exported = tmp_path / 'icons'
    plugin = make_plugin(_app_exporting_to(make_env(system, user), exported))

    assert plugin.get_icon_name() == 'miaz-plugin-projmgt-symbolic'
    assert (exported / 'miaz-plugin-projmgt-symbolic.png').is_file()
    assert (exported / 'miaz-plugin-projmgt.png').is_file()
    notes = [r.getMessage() for r in miaz_debug_log.records
             if r.levelno == logging.DEBUG and 'not symbolic' in r.getMessage()]
    assert len(notes) == 1 and 'MiAZProjectMgt' in notes[0]


# ---------------------------------------------------------------------------
# Workspace pages contributed by plugins
# ---------------------------------------------------------------------------

def test_a_new_registry_knows_about_nothing():
    registry = ps.PluginPageRegistry()
    assert registry.names('MiAZNotes') == []


def test_a_page_is_recorded_against_its_plugin():
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    assert registry.names('MiAZNotes') == ['notes-all']


def test_pages_of_other_plugins_are_not_returned():
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    assert registry.names('MiAZProjectMgt') == []


def test_a_plugin_can_contribute_several_pages():
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    registry.add('MiAZNotes', 'notes-archive')
    assert registry.names('MiAZNotes') == ['notes-all', 'notes-archive']


def test_adding_the_same_page_twice_records_it_once():
    """A plugin re-activated without a clean unload must not queue two removals
    for one page."""
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    registry.add('MiAZNotes', 'notes-all')
    assert registry.names('MiAZNotes') == ['notes-all']


def test_pop_all_returns_the_pages_and_forgets_them():
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    assert registry.pop_all('MiAZNotes') == ['notes-all']
    assert registry.names('MiAZNotes') == []


def test_pop_all_leaves_other_plugins_alone():
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    registry.add('MiAZProjectMgt', 'projects')
    registry.pop_all('MiAZNotes')
    assert registry.names('MiAZProjectMgt') == ['projects']


def test_pop_all_for_an_unknown_plugin_is_empty():
    registry = ps.PluginPageRegistry()
    assert registry.pop_all('NeverSeen') == []


def test_a_plugin_toggled_off_and_on_records_its_page_once():
    """The disable/enable cycle: unload pops the page, activation adds it back."""
    registry = ps.PluginPageRegistry()
    registry.add('MiAZNotes', 'notes-all')
    registry.pop_all('MiAZNotes')
    registry.add('MiAZNotes', 'notes-all')
    assert registry.names('MiAZNotes') == ['notes-all']


# ---------------------------------------------------------------------------
# Widgets contributed to shared containers (sidebar, headerbar)
# ---------------------------------------------------------------------------

def test_a_new_widget_registry_holds_nothing():
    registry = ps.PluginWidgetRegistry()
    assert registry.count('MiAZNotes') == 0


def test_an_undo_step_is_recorded_against_its_plugin():
    registry = ps.PluginWidgetRegistry()
    registry.add('MiAZNotes', lambda: None)
    assert registry.count('MiAZNotes') == 1
    assert registry.count('MiAZFullscreen') == 0


def test_undo_all_runs_the_steps():
    registry = ps.PluginWidgetRegistry()
    ran = []
    registry.add('MiAZNotes', lambda: ran.append('a'))
    registry.undo_all('MiAZNotes')
    assert ran == ['a']


def test_undo_all_runs_the_steps_in_reverse():
    """Teardown mirrors setup: the last thing added comes out first."""
    registry = ps.PluginWidgetRegistry()
    ran = []
    registry.add('MiAZNotes', lambda: ran.append('first'))
    registry.add('MiAZNotes', lambda: ran.append('second'))
    registry.undo_all('MiAZNotes')
    assert ran == ['second', 'first']


def test_undo_all_forgets_what_it_ran():
    registry = ps.PluginWidgetRegistry()
    ran = []
    registry.add('MiAZNotes', lambda: ran.append('a'))
    registry.undo_all('MiAZNotes')
    registry.undo_all('MiAZNotes')
    assert ran == ['a']
    assert registry.count('MiAZNotes') == 0


def test_undo_all_leaves_other_plugins_alone():
    registry = ps.PluginWidgetRegistry()
    ran = []
    registry.add('MiAZNotes', lambda: ran.append('notes'))
    registry.add('MiAZFullscreen', lambda: ran.append('fullscreen'))
    registry.undo_all('MiAZNotes')
    assert ran == ['notes']
    assert registry.count('MiAZFullscreen') == 1


def test_one_failing_step_does_not_strand_the_others():
    """A widget already detached must not leave the rest attached."""
    registry = ps.PluginWidgetRegistry()
    ran = []

    def boom():
        raise RuntimeError('already gone')

    registry.add('MiAZNotes', lambda: ran.append('first'))
    registry.add('MiAZNotes', boom)
    registry.add('MiAZNotes', lambda: ran.append('third'))
    registry.undo_all('MiAZNotes')
    assert ran == ['third', 'first']


def test_undo_all_for_an_unknown_plugin_does_nothing():
    registry = ps.PluginWidgetRegistry()
    registry.undo_all('NeverSeen')
    assert registry.count('NeverSeen') == 0


def test_a_toggled_plugin_does_not_accumulate_undo_steps():
    """Disable and enable repeatedly: one contribution, one undo step."""
    registry = ps.PluginWidgetRegistry()
    for _ in range(3):
        registry.add('MiAZFullscreen', lambda: None)
        registry.undo_all('MiAZFullscreen')
    assert registry.count('MiAZFullscreen') == 0

# ---------------------------------------------------------------------------
# Settings groups contributed by plugins
# ---------------------------------------------------------------------------

def test_a_new_settings_registry_knows_about_nothing():
    registry = ps.PluginSettingsRegistry()
    assert registry.builders() == []


def test_a_builder_is_recorded_with_its_category():
    registry = ps.PluginSettingsRegistry()
    def build():
        pass
    registry.add('MiAZOCR', 'Documents', build)
    assert registry.builders() == [('Documents', 'MiAZOCR', build)]


def test_builders_are_ordered_by_category_then_plugin():
    """The Settings tab reads them in this order, so it is the registry that
    decides where each group lands rather than the order plugins loaded in."""
    registry = ps.PluginSettingsRegistry()
    registry.add('MiAZWSFont', 'Interface', lambda: None)
    registry.add('MiAZOCR', 'Documents', lambda: None)
    registry.add('MiAZAutoScan', 'Documents', lambda: None)
    assert [(category, owner) for category, owner, _b in registry.builders()] == [
        ('Documents', 'MiAZAutoScan'),
        ('Documents', 'MiAZOCR'),
        ('Interface', 'MiAZWSFont'),
    ]


def test_a_plugin_can_contribute_several_groups():
    registry = ps.PluginSettingsRegistry()
    def first():
        pass
    def second():
        pass
    registry.add('MiAZNotes', 'Documents', first)
    registry.add('MiAZNotes', 'Documents', second)
    assert len(registry.builders()) == 2


def test_the_same_builder_twice_is_recorded_once():
    """A plugin re-activated without a clean unload must not show its group
    twice."""
    registry = ps.PluginSettingsRegistry()
    def build():
        pass
    registry.add('MiAZNotes', 'Documents', build)
    registry.add('MiAZNotes', 'Documents', build)
    assert registry.builders() == [('Documents', 'MiAZNotes', build)]


def test_forget_takes_one_plugin_away():
    registry = ps.PluginSettingsRegistry()
    def keep():
        pass
    registry.add('MiAZNotes', 'Documents', lambda: None)
    registry.add('MiAZWSFont', 'Interface', keep)
    registry.forget('MiAZNotes')
    assert registry.builders() == [('Interface', 'MiAZWSFont', keep)]


def test_forget_an_unknown_plugin_is_harmless():
    registry = ps.PluginSettingsRegistry()
    registry.forget('NeverSeen')
    assert registry.builders() == []

# ---------------------------------------------------------------------------
# MiAZPlugin contribution helpers
# ---------------------------------------------------------------------------

class FakeAppWithSettingsRegistry:
    """Enough app for MiAZPlugin's contribution helpers, with no display."""

    def __init__(self, registry):
        self._registry = registry
        self._services = {'plugin-system': type('S', (), {'settings': registry})()}

    def get_service(self, name):
        return self._services.get(name)


def a_plugin(registry, category='Documents', name='MiAZOCR'):
    plugin = ps.MiAZPlugin.__new__(ps.MiAZPlugin)
    plugin.app = FakeAppWithSettingsRegistry(registry)
    plugin.name = name
    plugin.info = {'Name': name, 'Category': category, 'Subcategory': 'Import'}
    plugin.log = MiAZLog('test')
    plugin._active = True
    return plugin


def test_install_settings_group_records_it_under_the_plugin_category():
    registry = ps.PluginSettingsRegistry()
    plugin = a_plugin(registry)
    def build():
        return None
    assert plugin.install_settings_group(build) is True
    assert registry.builders() == [('Documents', 'MiAZOCR', build)]


def test_an_unloaded_plugin_installs_nothing():
    """is_active goes false before do_deactivate runs, so a background job
    finishing late cannot add settings for a plugin that is gone."""
    registry = ps.PluginSettingsRegistry()
    plugin = a_plugin(registry)
    plugin.set_active(False)
    def build():
        return None
    assert plugin.install_settings_group(build) is False
    assert registry.builders() == []

# ---------------------------------------------------------------------------
# Metadata views contributed by plugins
# ---------------------------------------------------------------------------

def test_a_metadata_view_is_recorded_against_its_plugin():
    registry = ps.PluginSettingsRegistry()
    def factory():
        return None
    registry.add_view('MiAZPeriodicity', 'Periodicity', 'Periodicity',
                      'icon-periodicity', factory)
    assert registry.views() == [
        ('MiAZPeriodicity', 'Periodicity', 'Periodicity',
         'icon-periodicity', factory)]


def test_metadata_views_are_ordered_by_title():
    registry = ps.PluginSettingsRegistry()
    def factory():
        return None
    registry.add_view('MiAZProjectMgt', 'Projects', 'Projects', 'i', factory)
    registry.add_view('MiAZPeriodicity', 'Periodicity', 'Periodicity', 'i', factory)
    assert [view[2] for view in registry.views()] == ['Periodicity', 'Projects']


def test_forget_takes_the_metadata_views_too():
    registry = ps.PluginSettingsRegistry()
    def factory():
        return None
    registry.add_view('MiAZPeriodicity', 'Periodicity', 'Periodicity', 'i', factory)
    registry.forget('MiAZPeriodicity')
    assert registry.views() == []


def test_install_metadata_view_records_it():
    registry = ps.PluginSettingsRegistry()
    plugin = a_plugin(registry, name='MiAZPeriodicity')
    def factory():
        return None
    assert plugin.install_metadata_view(
        'Periodicity', 'Periodicity', 'icon', factory) is True
    assert registry.views()[0][0] == 'MiAZPeriodicity'


def test_an_unloaded_plugin_installs_no_metadata_view():
    """Same guard as install_settings_group: is_active goes false before
    do_deactivate runs, so a background job finishing late cannot add a
    vocabulary view for a plugin that is gone."""
    registry = ps.PluginSettingsRegistry()
    plugin = a_plugin(registry, name='MiAZPeriodicity')
    plugin.set_active(False)
    def factory():
        return None
    assert plugin.install_metadata_view(
        'Periodicity', 'Periodicity', 'icon', factory) is False
    assert registry.views() == []


# ---------------------------------------------------------------------------
# plugin_version: a bundled plugin has no version of its own
# ---------------------------------------------------------------------------

class FakeInfo:
    """Stands in for Peas.PluginInfo. get_version() returns None when the
    .plugin file declares no Version, which libpeas is happy to load."""

    def __init__(self, version=None):
        self._version = version

    def get_version(self):
        return self._version


def test_a_plugin_that_declares_no_version_takes_the_application_one():
    """The bundled case. Nothing is written in either half of the plugin, so
    there is nothing to bump at release time and nothing to drift."""
    assert ps.plugin_version(FakeInfo(None), '0.3.0') == '0.3.0'


def test_a_plugin_that_declares_a_version_keeps_it():
    """The out-of-tree case. A plugin released on its own schedule says so,
    and is not relabelled with the version of the MiAZ that loaded it."""
    assert ps.plugin_version(FakeInfo('2.1.0'), '0.3.0') == '2.1.0'


def test_an_empty_version_counts_as_none():
    """Version= with nothing after it is a field somebody left blank, not a
    release called ''."""
    assert ps.plugin_version(FakeInfo(''), '0.3.0') == '0.3.0'


def test_a_dict_is_read_the_same_way():
    """get_plugin_attributes returns a plain dict parsed from the .plugin
    file, so the import toast asks the same question of a different shape."""
    assert ps.plugin_version({'Name': 'X'}, '0.3.0') == '0.3.0'
    assert ps.plugin_version({'Version': '2.1.0'}, '0.3.0') == '2.1.0'


# PluginActionRegistry
#
# factory.create_menuitem registers a Gio.SimpleAction on the application and,
# when the entry declares shortcuts, an accelerator for it. Nothing took either
# back, so <Control>p still fired MiAZProjectMgt's handler after the user
# disabled it.

class FakeActionApp:
    """Enough of Gtk.Application to see what was removed."""

    def __init__(self):
        self.actions = set()
        self.accels = {}

    def add_action_name(self, name, shortcuts=None):
        self.actions.add(name)
        if shortcuts:
            self.accels[f'app.{name}'] = list(shortcuts)

    def remove_action(self, name):
        self.actions.discard(name)

    def set_accels_for_action(self, detailed, shortcuts):
        if shortcuts:
            self.accels[detailed] = list(shortcuts)
        else:
            self.accels.pop(detailed, None)

    def get_service(self, name):
        return None


def test_a_new_action_registry_knows_about_nothing():
    registry = ps.PluginActionRegistry()
    assert registry.names('Nobody') == []


def test_an_action_is_recorded_against_its_plugin():
    registry = ps.PluginActionRegistry()
    registry.add('Alpha', 'plugin-menuitem-Alpha-go')
    assert registry.names('Alpha') == ['plugin-menuitem-Alpha-go']


def test_the_same_action_twice_is_recorded_once():
    registry = ps.PluginActionRegistry()
    registry.add('Alpha', 'plugin-menuitem-Alpha-go')
    registry.add('Alpha', 'plugin-menuitem-Alpha-go')
    assert registry.names('Alpha') == ['plugin-menuitem-Alpha-go']


def test_undo_all_removes_the_action_and_its_accelerator():
    app = FakeActionApp()
    app.add_action_name('plugin-menuitem-Alpha-go', ['<Control>p'])
    registry = ps.PluginActionRegistry()
    registry.add('Alpha', 'plugin-menuitem-Alpha-go')

    registry.undo_all('Alpha', app)

    assert app.actions == set()
    assert app.accels == {}
    assert registry.names('Alpha') == []


def test_undo_all_leaves_other_plugins_actions_alone():
    app = FakeActionApp()
    app.add_action_name('plugin-menuitem-Alpha-go', ['<Control>p'])
    app.add_action_name('plugin-menuitem-Beta-go', ['<Control>b'])
    registry = ps.PluginActionRegistry()
    registry.add('Alpha', 'plugin-menuitem-Alpha-go')
    registry.add('Beta', 'plugin-menuitem-Beta-go')

    registry.undo_all('Alpha', app)

    assert app.actions == {'plugin-menuitem-Beta-go'}
    assert app.accels == {'app.plugin-menuitem-Beta-go': ['<Control>b']}


def test_one_failing_removal_does_not_strand_the_others():
    class Stubborn(FakeActionApp):
        def remove_action(self, name):
            if name == 'plugin-menuitem-Alpha-first':
                raise RuntimeError('no')
            super().remove_action(name)

    app = Stubborn()
    app.add_action_name('plugin-menuitem-Alpha-first')
    app.add_action_name('plugin-menuitem-Alpha-second')
    registry = ps.PluginActionRegistry()
    registry.add('Alpha', 'plugin-menuitem-Alpha-first')
    registry.add('Alpha', 'plugin-menuitem-Alpha-second')

    registry.undo_all('Alpha', app)

    assert app.actions == {'plugin-menuitem-Alpha-first'}


def test_undo_all_for_an_unknown_plugin_removes_no_actions():
    app = FakeActionApp()
    ps.PluginActionRegistry().undo_all('Nobody', app)
    assert app.actions == set()


def test_undo_all_calls_registry_unregister_owner():
    """Verify that undo_all calls registry.unregister_owner, releasing the
    plugin's keys so it can re-enable without conflict."""
    from MiAZ.frontend.desktop.services.shortcuts import MiAZShortcuts

    class FakeActionAppWithRegistry(FakeActionApp):
        def __init__(self, registry):
            super().__init__()
            self.registry = registry

        def get_service(self, name):
            return self.registry if name == 'shortcuts' else None

    registry = MiAZShortcuts()
    registry.register('Plugin', 'plugin-action', '<Control>x')
    app = FakeActionAppWithRegistry(registry)
    app.add_action_name('plugin-action')
    plugin_registry = ps.PluginActionRegistry()
    plugin_registry.add('Plugin', 'plugin-action')

    plugin_registry.undo_all('Plugin', app)

    assert registry.bindings() == []


# format_plugin_info_value
#
# The info dialog shows every key a plugin declares. Two of them are not
# strings, and Gtk.Label.new raises on anything else, so the dialog failed to
# open for the seventeen bundled plugins that declare menu entries.

def test_a_string_value_is_returned_as_it_stands():
    assert ps.format_plugin_info_value('MiAZOCR') == 'MiAZOCR'


def test_menu_entries_read_as_their_labels_and_shortcuts():
    entries = [('set', 'Set periodicity', []),
               ('manage', 'Manage periodicity', ['<Control>p'])]
    assert ps.format_plugin_info_value(entries) == (
        'set, Set periodicity, manage, Manage periodicity, <Control>p')


def test_an_operation_reads_as_its_keys_and_values():
    operations = [{'name': 'ocr', 'run': 'run_ocr'}]
    assert ps.format_plugin_info_value(operations) == 'name=ocr, run=run_ocr'


def test_a_number_is_not_a_crash():
    assert ps.format_plugin_info_value(3) == '3'


def test_nothing_reads_as_nothing():
    assert ps.format_plugin_info_value(None) == ''
    assert ps.format_plugin_info_value([]) == ''


def test_every_bundled_plugin_declaration_formats_to_a_string():
    """The dialog walks the index, so every value it can hold has to work."""
    import ast
    import glob
    import os
    from MiAZ.backend.util import SafeDictExtractor

    checked = 0
    for module in sorted(glob.glob(os.path.join('data', 'resources', 'plugins',
                                                '*', '*.py'))):
        extractor = SafeDictExtractor('plugin_info')
        with open(module, encoding='utf-8') as handler:
            extractor.visit(ast.parse(handler.read(), filename=module))
        if not extractor.result:
            continue
        checked += 1
        for key, value in extractor.result.items():
            assert isinstance(ps.format_plugin_info_value(value), str), \
                f'{module}: {key}'
    assert checked >= 19


# Importing a plugin from a ZIP
#
# The handler used to extract anything it was given and then guess the plugin
# directory from namelist()[0], which is a file whenever the archive lists a
# file before its parent directory.

HELLO_ARCHIVE = ['hello/', 'hello/hello.py', 'hello/hello.plugin']
HELLO_NO_DIR_ENTRY = ['hello/hello.py', 'hello/hello.plugin']
HELLO_FILE_FIRST = ['hello/hello.py', 'hello/', 'hello/hello.plugin']


def test_the_archive_root_is_the_single_top_level_directory():
    assert ps.plugin_archive_root(HELLO_ARCHIVE) == 'hello'


def test_the_root_is_found_without_an_explicit_directory_entry():
    assert ps.plugin_archive_root(HELLO_NO_DIR_ENTRY) == 'hello'


def test_the_root_does_not_depend_on_the_order_of_the_listing():
    assert ps.plugin_archive_root(HELLO_FILE_FIRST) == 'hello'


def test_two_top_level_directories_are_no_root():
    assert ps.plugin_archive_root(['a/x.py', 'b/y.py']) == ''


def test_a_flat_archive_is_no_root():
    assert ps.plugin_archive_root(['hello.py', 'hello.plugin']) == ''


def _build_zip_archive(entries):
    """An open zipfile.ZipFile whose members are `entries` (name -> text).

    validate_plugin_archive reads a .plugin member's bytes to find its
    Module= key, so a plain name list is not enough to exercise it: this
    builds a real in-memory archive, the same object the handler gets from
    zipfile.ZipFile(plugin_file).
    """
    import io
    import zipfile as zipfile_module
    buffer = io.BytesIO()
    with zipfile_module.ZipFile(buffer, 'w') as writer:
        for name, content in entries.items():
            writer.writestr(name, content)
    buffer.seek(0)
    return zipfile_module.ZipFile(buffer)


HELLO_PLUGIN_ENTRIES = {
    'hello/hello.py': '# hello\n',
    'hello/hello.plugin': 'Module=hello\nName=Hello\n',
}

# A plugin directory is named after the plugin, and its module after the
# .plugin file's Module= key, but nothing guarantees a third-party archive
# keeps the two in step. A stem match between the .py and the .plugin file
# is not the rule discovery uses; only the Module= key inside the .plugin
# file is.
CONTACTS_PLUGIN_ENTRIES = {
    'MiAZContacts/contactbook.py': '# contacts\n',
    'MiAZContacts/miazcontacts.plugin': 'Module=contactbook\nName=Contacts\n',
}


def test_a_plugin_archive_passes_validation():
    assert ps.validate_plugin_archive(
        _build_zip_archive(HELLO_PLUGIN_ENTRIES)) is None


def test_a_mismatched_stem_archive_still_passes_validation():
    """The directory, the module and the .plugin stem may all differ."""
    assert ps.validate_plugin_archive(
        _build_zip_archive(CONTACTS_PLUGIN_ENTRIES)) is None


def test_an_archive_with_resources_still_passes():
    entries = dict(HELLO_PLUGIN_ENTRIES)
    entries['hello/resources/css/x.css'] = 'body {}'
    assert ps.validate_plugin_archive(_build_zip_archive(entries)) is None


def test_a_flat_archive_is_refused():
    """Discovery globs <plugins>/*/*.py, so a flat plugin is never found."""
    entries = {'hello.py': '# hello\n', 'hello.plugin': 'Module=hello\n'}
    problem = ps.validate_plugin_archive(_build_zip_archive(entries))
    assert problem is not None
    assert 'directory' in problem


def test_an_archive_without_a_definition_is_refused():
    entries = {'hello/hello.py': '# hello\n'}
    problem = ps.validate_plugin_archive(_build_zip_archive(entries))
    assert problem is not None
    assert 'hello' in problem


def test_a_plugin_file_naming_a_missing_module_is_refused():
    entries = {
        'hello/hello.py': '# hello\n',
        'hello/hello.plugin': 'Module=missing\nName=Hello\n',
    }
    problem = ps.validate_plugin_archive(_build_zip_archive(entries))
    assert problem is not None
    assert 'missing' in problem


def test_an_empty_archive_is_refused():
    assert ps.validate_plugin_archive(_build_zip_archive({})) is not None


def test_the_dead_plugin_install_paths_are_gone():
    """Both assumed a flat LPATH/PLUGINS/<module>.plugin layout.

    Everything else globs <plugins>/*/*.py and <plugins>/*/*.plugin, so a
    plugin installed the way these installed one was never indexed. The live
    path is MiAZPlugins._on_item_available_add_response.
    """
    assert not hasattr(ps.MiAZPluginSystem, 'import_plugin')
    assert not hasattr(ps.MiAZPluginSystem, 'remove_plugin')


def test_the_engine_rescan_is_still_there():
    """Task 5 gave it a caller: the ZIP import has to tell the engine."""
    assert hasattr(ps.MiAZPluginSystem, 'rescan_plugins')


def test_a_plugin_helper_is_a_usable_gobject(dirs):
    """It inherits GObject.GObject, so it has to be initialised as one.

    Without the chained constructor the Python attributes work and every
    GObject API raises, which makes the base class decorative and the first
    signal added to it a puzzle.
    """
    helper = ps.MiAZPlugin(FakeApp(make_env(*dirs)))
    assert helper.connect('notify', lambda *a: None) is not None


# Plugin dependencies
#
# A plugin names the plugins it needs in a Dependencies key, comma separated
# because a .plugin file has no way to write a list and both declarations have
# to say the same thing. Enabling one offers to enable its chain; disabling one
# other enabled plugins need is refused.

INDEX = {
    'Leaf': {'Name': 'Leaf'},
    'Middle': {'Name': 'Middle', 'Dependencies': 'Leaf'},
    'Top': {'Name': 'Top', 'Dependencies': 'Middle'},
    'Wide': {'Name': 'Wide', 'Dependencies': 'Leaf, Middle'},
    'Lonely': {'Name': 'Lonely', 'Dependencies': ''},
    'Broken': {'Name': 'Broken', 'Dependencies': 'Ghost'},
    'LoopA': {'Name': 'LoopA', 'Dependencies': 'LoopB'},
    'LoopB': {'Name': 'LoopB', 'Dependencies': 'LoopA'},
}


def nothing_enabled(_name):
    return False


def test_a_plugin_declaring_nothing_needs_nothing():
    assert ps.parse_dependencies(INDEX['Leaf']) == []
    assert ps.parse_dependencies(INDEX['Lonely']) == []
    assert ps.parse_dependencies(None) == []


def test_dependencies_are_read_off_a_comma_separated_string():
    assert ps.parse_dependencies(INDEX['Wide']) == ['Leaf', 'Middle']


def test_surrounding_space_is_not_part_of_a_name():
    assert ps.parse_dependencies({'Dependencies': ' Leaf ,  Middle '}) \
        == ['Leaf', 'Middle']


def test_a_chain_puts_the_dependency_before_the_plugin_that_needs_it():
    to_enable, missing = ps.resolve_required_chain('Top', INDEX, nothing_enabled)
    assert to_enable == ['Leaf', 'Middle']
    assert missing == []


def test_the_plugin_itself_is_not_in_its_own_chain():
    to_enable, _missing = ps.resolve_required_chain('Top', INDEX, nothing_enabled)
    assert 'Top' not in to_enable


def test_an_already_enabled_dependency_is_left_out():
    to_enable, _missing = ps.resolve_required_chain(
        'Top', INDEX, lambda name: name == 'Leaf')
    assert to_enable == ['Middle']


def test_a_dependency_that_is_not_installed_is_reported_as_missing():
    to_enable, missing = ps.resolve_required_chain('Broken', INDEX, nothing_enabled)
    assert to_enable == []
    assert missing == ['Ghost']


def test_a_cycle_does_not_hang_the_resolver():
    to_enable, missing = ps.resolve_required_chain('LoopA', INDEX, nothing_enabled)
    assert to_enable == ['LoopB']
    assert missing == []


def test_a_dependency_named_twice_is_enabled_once():
    to_enable, _missing = ps.resolve_required_chain('Wide', INDEX, nothing_enabled)
    assert to_enable == ['Leaf', 'Middle']


def test_a_chain_contains_what_it_reaches():
    assert ps.chain_contains('Top', 'Leaf', INDEX) is True
    assert ps.chain_contains('Top', 'Middle', INDEX) is True
    assert ps.chain_contains('Leaf', 'Top', INDEX) is False


def test_the_plugins_that_would_break_are_named():
    assert ps.find_dependents('Leaf', INDEX, ['Top', 'Lonely']) == ['Top']


def test_a_plugin_nothing_needs_has_no_dependents():
    assert ps.find_dependents('Lonely', INDEX, ['Top', 'Wide']) == []


def test_a_plugin_is_not_its_own_dependent():
    assert 'LoopA' not in ps.find_dependents('LoopA', INDEX, ['LoopA', 'LoopB'])
