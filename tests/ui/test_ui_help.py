#!/usr/bin/python3

"""UI: F1 and the Help menu item open the user help in its own window."""


def activate(driver, name):
    app = driver.app
    assert app.lookup_action(name) is not None, f"no action named '{name}'"
    app.activate_action(name, None)
    driver.pump()


def test_the_help_action_opens_the_help_window_on_the_first_steps(miaz):
    activate(miaz, 'app-help')
    window = miaz.widget('help-window')
    assert window is not None, 'app-help did not create the help window'
    assert window.get_visible()
    # Either the address asked for, or the page go.html already sent it to.
    uri = window.webview.get_uri() or ''
    assert 'id=first-steps' in uri or 'getting-started.html' in uri, uri
    window.close()
    miaz.pump()


def test_a_topic_loads_into_the_same_window(miaz):
    actions = miaz.service('actions')
    uri = actions.open_help('mass-rename')
    miaz.pump()
    first = miaz.widget('help-window')
    assert 'id=mass-rename' in uri
    actions.open_help('review')
    miaz.pump()
    assert miaz.widget('help-window') is first, 'a second topic built a second window'
    first.close()
    miaz.pump()


def test_closing_hides_the_window_and_the_next_topic_brings_it_back(miaz):
    actions = miaz.service('actions')
    actions.open_help('faq')
    miaz.pump()
    window = miaz.widget('help-window')
    window.close()
    miaz.pump()
    assert not window.get_visible()
    actions.open_help('shortcuts')
    miaz.pump()
    assert window.get_visible()
    window.close()
    miaz.pump()


def test_the_shortcuts_window_is_still_reachable(miaz):
    """F1 used to open the shortcuts list. That list keeps Ctrl+?."""
    from MiAZ.frontend.desktop.services import shortcuts as sct
    keys = {row[2]: row[3] for row in sct.CORE}
    assert keys['app-shortcuts'] == '<Control>question'
    assert keys['app-help'] == 'F1'


def browser(driver):
    page = driver.widget('workspace-browser')
    assert page is not None, 'the Browser page is not built'
    return page


def test_the_browser_lists_the_help_last(clean_view):
    from MiAZ.frontend.desktop.widgets.browserpage import HELP_KEY
    page = browser(clean_view)
    page._refresh_pages()
    clean_view.pump()
    keys = [key for key, _desc in page._pages]
    assert keys[-1] == HELP_KEY, keys
    assert keys.count(HELP_KEY) == 1
    assert page.has_pages(), 'with the help listed the Browser tab must show'


def test_choosing_the_help_loads_the_landing_page(clean_view):
    from MiAZ.frontend.desktop.widgets.browserpage import HELP_KEY
    page = browser(clean_view)
    page._refresh_pages()
    index = [key for key, _desc in page._pages].index(HELP_KEY)
    page._dropdown.set_selected(index)
    clean_view.pump(0.5)
    uri = page._webview.get_uri() or ''
    assert page._loaded_key == HELP_KEY
    assert 'index.html?theme=' in uri, uri
    assert 'embed' not in uri


def test_a_plugin_page_asked_for_early_is_shown_when_it_appears(clean_view):
    """MiAZInsights asks for its page before the first build has written it;
    the Browser remembers and selects it as soon as it is there."""
    import os
    import shutil
    from MiAZ.frontend.desktop.widgets.browserpage import HELP_KEY
    page = browser(clean_view)
    root = page._www_root()
    folder = os.path.join(root, 'MiAZUITestPage')
    shutil.rmtree(folder, ignore_errors=True)
    try:
        page.show_page(HELP_KEY)
        clean_view.pump(0.3)
        assert page._current_key() == HELP_KEY

        assert page.show_page('MiAZUITestPage') is False
        os.makedirs(folder)
        with open(os.path.join(folder, 'index.html'), 'w', encoding='utf-8') as handle:
            handle.write('<html><body>test</body></html>')
        page._refresh_pages()
        clean_view.pump(0.3)
        assert page._current_key() == 'MiAZUITestPage'
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        page._refresh_pages()
        clean_view.pump(0.3)


def test_the_help_is_not_blocked_by_a_modal_window(miaz):
    """Opened from Repository settings, which is modal, the help came up but
    took no click and no key. A modal window blocks every window of its
    window group, so the help keeps a group of its own."""
    actions = miaz.service('actions')
    settings = actions.show_repository_settings()
    miaz.pump(0.5)
    try:
        assert settings.get_modal()
        actions.open_help('plugin-export2csv')
        miaz.pump(0.5)
        help_window = miaz.widget('help-window')
        assert help_window.get_visible()
        assert help_window.get_group() is not settings.get_group()
        assert help_window.get_group() is not miaz.widget('window').get_group()
    finally:
        miaz.widget('help-window').close()
        settings.close()
        miaz.pump(0.4)
