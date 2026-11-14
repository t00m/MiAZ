#!/usr/bin/python3

"""
MiAZProjectMgt from the workspace menu: adding to a project keeps the other
projects a document is in, removing asks first, and with no project at all
the dialog offers to create one instead of filing documents under 'None'.
"""

import pytest

from tests.ui.conftest import ALPHA_DOCS

DOC = ALPHA_DOCS[0]


@pytest.fixture
def projects(clean_view):
    system = clean_view.service('plugin-system')
    extension = system.get_extension('projmgt')
    if extension is None:
        pytest.skip('MiAZProjectMgt is not loaded')
    added = []

    def create(*keys):
        for key in keys:
            extension.config.add_available(key, key.title())
            extension.config.add_used(key, key.title())
            added.append(key)

    yield extension, create
    extension.srvprj.remove_batch('', [DOC], notify=False)
    extension.srvprj.add_batch('None', [DOC], notify=False)
    for key in added:
        extension.config.remove_used(key)
        extension.config.remove_available(key)
    clean_view.pump(0.3)


def select(view):
    # Creating projects refreshes the workspace, which drops a selection made
    # before the refresh lands.
    view.pump(1.0)
    view.select_documents(DOC)
    selected = [item.id for item in view.workspace.get_selected_items()]
    assert selected == [DOC], selected


def choose(dropdown, key):
    model = dropdown.get_model()
    for position in range(model.get_n_items()):
        if model.get_item(position).id == key:
            dropdown.set_selected(position)
            return
    raise AssertionError(f'{key} is not offered')


def test_adding_to_a_project_keeps_the_others(clean_view, projects):
    extension, create = projects
    create('HOUSE', 'TAXES')
    extension.srvprj.add_batch('HOUSE', [DOC], notify=False)

    select(clean_view)
    extension._set_property()
    clean_view.pump(0.3)
    dialog = clean_view.widget('projects-assign-dialog')
    choose(clean_view.widget('projects-assign-dropdown'), 'TAXES')
    dialog.emit('response', 'apply')
    clean_view.pump(0.3)

    assigned = set(extension.srvprj.assigned_to(DOC))
    assert {'HOUSE', 'TAXES'} <= assigned
    assert 'None' not in assigned


def test_removing_from_all_projects_asks_first(clean_view, projects):
    extension, create = projects
    create('HOUSE')
    extension.srvprj.remove_batch('None', [DOC], notify=False)
    extension.srvprj.add_batch('HOUSE', [DOC], notify=False)

    select(clean_view)
    extension._unset_property()
    clean_view.pump(0.3)
    dialog = clean_view.widget('projects-unassign-dialog')
    assert dialog is not None, 'removal asks first'
    assert 'House' in dialog.get_body()

    dialog.emit('response', 'cancel')
    clean_view.pump(0.2)
    assert 'HOUSE' in extension.srvprj.assigned_to(DOC)

    extension._unset_property()
    clean_view.pump(0.3)
    clean_view.widget('projects-unassign-dialog').emit('response', 'apply')
    clean_view.pump(0.3)
    assert extension.srvprj.assigned_to(DOC) == ['None']


def test_with_no_projects_assign_offers_to_create_one(clean_view, projects):
    extension, _create = projects
    used = dict(extension.config.load_used())
    for key in used:
        extension.config.remove_used(key)
    try:
        select(clean_view)
        extension._set_property()
        clean_view.pump(0.3)
        dialog = clean_view.widget('projects-empty-dialog')
        assert dialog is not None
        assert dialog.has_response('create')
        dialog.force_close()
        assert 'None' in extension.srvprj.assigned_to(DOC) or not extension.srvprj.assigned_to(DOC)
    finally:
        for key, value in used.items():
            extension.config.add_used(key, value)


def test_a_rename_made_while_the_plugin_was_off_keeps_the_project(clean_view, projects):
    import os
    extension, create = projects
    create('HOUSE')
    extension.srvprj.remove_batch('None', [DOC], notify=False)
    extension.srvprj.add_batch('HOUSE', [DOC], notify=False)

    system = clean_view.service('plugin-system')
    info = system.get_plugin_info('projmgt')
    repository = clean_view.service('repo')
    util = clean_view.service('util')
    renamed = DOC.replace('-mortgage-', '-MORTGAGEOFF-')
    source = os.path.join(repository.docs, DOC)
    target = os.path.join(repository.docs, renamed)

    system.unload_plugin(info)
    clean_view.pump(0.5)
    try:
        assert util.filename_rename(source, target, upper=False)
        clean_view.pump(0.5)
        assert system.load_plugin(info)
        clean_view.pump(1.0)
        reloaded = system.get_extension('projmgt')
        assert 'HOUSE' in reloaded.srvprj.assigned_to(renamed)
        assert reloaded.srvprj.assigned_to(DOC) == []
    finally:
        if not system.is_plugin_loaded(info):
            system.load_plugin(info)
            clean_view.pump(0.5)
        if os.path.exists(target):
            util.filename_rename(target, source, upper=False)
            clean_view.pump(0.5)
