# File: pluginlist.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Every plugin as a row: what it does, a switch, help and settings

import os
from gettext import gettext as _
from urllib.parse import parse_qs, urlparse

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.plugins import PLUGIN_DEFAULT_ICON
from MiAZ.frontend.desktop.services.pluginsystem import (export_plugin_icon,
                                                         format_load_failure_banner)
from MiAZ.frontend.desktop.widgets.configview import MiAZPluginToggle

# Categories in the order a user meets them; anything else follows, sorted.
CATEGORY_ORDER = ('Documents', 'Repository', 'Interface', 'Help')


def plugin_rows(index):
    """The plugins of an index, grouped and sorted for the list.

    Returns [(category, [info, ...]), ...]: categories in CATEGORY_ORDER, then
    any other alphabetically; inside one, plugins by subcategory, then by what
    they do. Pure, so the order is testable without a display.
    """
    groups = {}
    for info in index.values():
        groups.setdefault(info.get('Category') or 'Other', []).append(info)
    ordered = [c for c in CATEGORY_ORDER if c in groups]
    ordered += sorted(c for c in groups if c not in CATEGORY_ORDER)
    return [(category,
             sorted(groups[category],
                    key=lambda i: ((i.get('Subcategory') or '').casefold(),
                                   (i.get('Description') or i.get('Name', '')).casefold())))
            for category in ordered]


def help_id_from_url(url):
    """'plugin-export2dir' from '…/go.html?id=plugin-export2dir', else ''."""
    if not url:
        return ''
    values = parse_qs(urlparse(url).query).get('id')
    return values[0] if values else ''


def matches(info, needle):
    """Whether a plugin matches the search text, in any field a user reads."""
    if not needle:
        return True
    haystack = ' '.join(str(info.get(key, '')) for key in
                        ('Name', 'Description', 'Category', 'Subcategory'))
    return needle.casefold() in haystack.casefold()


class MiAZPluginList(Gtk.Box):
    """The plugins of a repository, one row each, grouped by category.

    It replaced two lists of code names (Available, Enabled) with arrows
    between them, where the description was cut in the middle and nothing said
    what a plugin was for. A row says what the plugin does, which kind of
    plugin it is, and has a switch to turn it on or off for this repository,
    a Settings button when it has settings, and a Help button.
    """
    __gtype_name__ = 'MiAZPluginList'

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app = app
        self.log = MiAZLog('MiAZ.PluginList')
        # The refresh waits for the idle loop: it rebuilds the rows, and the
        # switch that asked for it is still inside its own signal.
        self.toggle = MiAZPluginToggle(app, lambda: self.get_root(),
                                       on_changed=self._refresh_later)
        self._switches = {}
        self._rows = []
        self._syncing = False
        self._sid_plugins_updated = None

        self.banner = Adw.Banner.new('')
        self.banner.set_revealed(False)
        self.append(self.banner)

        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_margin_top(12)
        bar.set_margin_start(12)
        bar.set_margin_end(12)
        self.search = Gtk.SearchEntry()
        self.search.set_placeholder_text(_('Search plugins'))
        self.search.set_hexpand(True)
        self.search.connect('search-changed', lambda *_a: self._filter())
        bar.append(self.search)
        install = Gtk.Button(label=_('Install from ZIP…'))
        install.set_tooltip_text(_('Add a plugin from a ZIP file'))
        install.connect('clicked', lambda *_a: self.toggle.install_from_zip(self.get_root()))
        bar.append(install)
        self.append(bar)

        self.page = Adw.PreferencesPage()
        self.page.set_vexpand(True)
        self.append(self.page)
        self._groups = []

        self.connect('map', self._on_mapped)
        self.connect('unmap', self._on_unmapped)
        self.refresh()

    # Lifetime: follow plugin changes only while on screen

    def _on_mapped(self, *args):
        if self._sid_plugins_updated is None:
            system = self.app.get_service('plugin-system')
            self._sid_plugins_updated = system.connect('plugins-updated',
                                                       lambda *_a: self.refresh())
        self.refresh()

    def _on_unmapped(self, *args):
        if self._sid_plugins_updated is not None:
            self.app.get_service('plugin-system').disconnect(self._sid_plugins_updated)
            self._sid_plugins_updated = None

    # Building

    def _refresh_later(self):
        GLib.idle_add(lambda: self.refresh() and False)

    def refresh(self):
        """Rebuild the rows from the plugin index and the enabled list."""
        for group in self._groups:
            self.page.remove(group)
        self._groups = []
        self._switches = {}
        self._rows = []
        index = self.toggle.plugin_index()
        settings = self._plugins_with_settings()
        for category, infos in plugin_rows(index):
            group = Adw.PreferencesGroup(title=_(category))
            for info in infos:
                row = self._build_row(info, settings)
                group.add(row)
                self._rows.append((row, info, group))
            self.page.add(group)
            self._groups.append(group)
        self._refresh_banner()
        self._filter()

    def _build_row(self, info, settings):
        name = info.get('Name', '')
        title = info.get('Description') or name
        subcategory = info.get('Subcategory') or ''
        row = Adw.ActionRow(title=title)
        row.set_title_lines(2)
        row.set_use_markup(False)
        row.set_subtitle(f"{_(subcategory)} · {name}" if subcategory else name)
        icon = Gtk.Image.new_from_icon_name(self._icon_name(info))
        icon.set_pixel_size(32)
        row.add_prefix(icon)

        enabled = self.toggle.is_enabled(name)
        if enabled and name in settings:
            button = Gtk.Button(label=_('Settings'))
            button.add_css_class('flat')
            button.set_valign(Gtk.Align.CENTER)
            button.set_tooltip_text(_('Open the settings of this plugin'))
            button.connect('clicked', lambda *_a, c=settings[name]: self._open_settings(c))
            row.add_suffix(button)

        help_id = help_id_from_url(info.get('Help', ''))
        if help_id:
            button = Gtk.Button(icon_name='help-about-symbolic')
            button.add_css_class('flat')
            button.set_valign(Gtk.Align.CENTER)
            button.set_tooltip_text(_('Help for this plugin'))
            button.connect('clicked', lambda *_a, h=help_id:
                           self.app.get_service('actions').open_help(h))
            row.add_suffix(button)

        switch = Gtk.Switch()
        switch.set_valign(Gtk.Align.CENTER)
        switch.set_active(enabled)
        switch.update_property([Gtk.AccessibleProperty.LABEL], [title])
        switch.connect('notify::active', self._on_switch_toggled, name)
        row.add_suffix(switch)
        row.set_activatable_widget(switch)
        self._switches[name] = switch
        return row

    def _icon_name(self, info):
        """The plugin's own icon, exported to the theme, or the generic one.

        The same name MiAZPlugin.get_icon_name() gives a loaded plugin, but
        found from the index, so a plugin that is off shows its icon too.
        """
        ENV = self.app.get_env()
        icons = self.app.get_service('icons')
        module = info.get('Module') or info.get('Name', '')
        for base in (ENV['GPATH']['PLUGINS'], ENV['LPATH']['PLUGINS']):
            for folder in (info.get('Name'), info.get('Module')):
                if not folder:
                    continue
                for ext in ('svg', 'png'):
                    path = os.path.join(base, folder, f'icon.{ext}')
                    if os.path.exists(path):
                        name = export_plugin_icon(icons, module, path,
                                                  info.get('Name', module))
                        if name:
                            return name
        return PLUGIN_DEFAULT_ICON

    def _plugins_with_settings(self):
        """{plugin Name: settings category} for plugins that offer settings."""
        registry = self.app.get_service('plugin-system').settings
        return {owner: category for category, owner, _b in registry.builders()}

    def _refresh_banner(self):
        failures = self.app.get_service('plugin-system').get_load_failures()
        if failures:
            self.banner.set_title(format_load_failure_banner(failures))
        self.banner.set_revealed(bool(failures))

    # Acting

    def _on_switch_toggled(self, switch, _pspec, name):
        if self._syncing:
            return
        if switch.get_active():
            self.toggle.enable(name)
        else:
            self.toggle.disable(name)

    def _open_settings(self, category):
        nav = self.app.get_widget('repository-settings-nav')
        if nav is not None:
            from MiAZ.frontend.desktop.widgets.reposettingspage import (
                REPOSITORY_CATEGORY, REPOSITORY_PAGE)
            page = REPOSITORY_PAGE if category == REPOSITORY_CATEGORY else category
            nav.show('settings', page)

    def _filter(self):
        needle = self.search.get_text().strip()
        shown = {}
        for row, info, group in self._rows:
            visible = matches(info, needle)
            row.set_visible(visible)
            shown[group] = shown.get(group, False) or visible
        for group in self._groups:
            group.set_visible(shown.get(group, False))

    def get_switch(self, name):
        """The switch of one plugin, by Name (for tests and plugins)."""
        return self._switches.get(name)
