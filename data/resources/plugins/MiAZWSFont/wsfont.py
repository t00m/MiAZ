# pylint: disable=E1101

"""
# File: wsfont.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Workspace font plugin manager
"""

from gettext import gettext as _

from gi.repository import Adw
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
        'Module':        'wsfont',
        'Name':          'MiAZWSFont',
        'Loader':        'python',
        'Description':   _('Modify Workspace font name and size'),
        'Authors':       'Tomás Vírseda <tomasvirseda@gmail.com>',
        'Copyright':     'Copyright © 2025 Tomás Vírseda',
        'Website':       'http://github.com/t00m/MiAZ',
        'Help':          'https://t00m.github.io/MiAZ/go.html?id=plugin-wsfont',
        'Category':      'Interface',
        'Subcategory':   'Accessibility'
    }

# Used only when the desktop does not say what its font is.
DEFAULT_FONT_FAMILY = 'Sans'
DEFAULT_FONT_SIZE = 14
MIN_FONT_SIZE = 8
MAX_FONT_SIZE = 48


class MiAZWSFontPlugin(MiAZExtension):
    __gtype_name__ = 'MiAZWSFontPlugin'
    plugin = None

    def do_activate(self):
        """Plugin activation"""
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()
        self.factory = self.app.get_service('factory')
        self.workspace = self.app.get_widget('workspace')
        self._css_provider = None
        self._startup_handler = None

        self.plugin.install_settings_group(self.build_settings)

        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect(
                'workspace-loaded', self.startup)

    def do_deactivate(self):
        if self._css_provider is not None and self.workspace is not None:
            display = self.workspace.get_display()
            try:
                Gtk.StyleContext.remove_provider_for_display(
                    display, self._css_provider)
            except Exception:
                pass
            wsview = self.workspace.get_workspace_view()
            if wsview is not None:
                wsview.remove_css_class('custom-font')
            self._css_provider = None
        if self._startup_handler is not None:
            self.workspace.disconnect(self._startup_handler)
            self._startup_handler = None
        self.plugin.set_started(False)

    def startup(self, *args):
        if not self.plugin.started():
            # Nothing changes until the user picks a font: enabling the plugin
            # used to switch the table to Monospace 12px at once.
            if self._has_font_config():
                family, size = self._read_font_config()
                self._apply_font(family, size)
            self.plugin.set_started(True)

    def _has_font_config(self):
        return bool(self.plugin.get_config_key('font-family')
                    or self.plugin.get_config_key('font-size'))

    def _system_font(self):
        """The desktop font as (family, size in px), the starting values."""
        settings = Gtk.Settings.get_default()
        name = settings.get_property('gtk-font-name') if settings is not None else ''
        desc = Pango.FontDescription.from_string(name or '')
        family = desc.get_family() or DEFAULT_FONT_FAMILY
        points = desc.get_size() / Pango.SCALE if desc.get_size() else 0
        size = round(points * 96 / 72) if points else DEFAULT_FONT_SIZE
        return family, max(MIN_FONT_SIZE, min(MAX_FONT_SIZE, size))

    def _read_font_config(self):
        system_family, system_size = self._system_font()
        family = self.plugin.get_config_key('font-family') or system_family
        size = self.plugin.get_config_key('font-size')
        try:
            size = int(size)
        except (TypeError, ValueError):
            size = system_size
        if size < MIN_FONT_SIZE or size > MAX_FONT_SIZE:
            size = system_size
        return family, size

    def _use_system_font(self, *args):
        """Forget the chosen font and follow the desktop again."""
        if self._css_provider is not None:
            try:
                Gtk.StyleContext.remove_provider_for_display(
                    self.workspace.get_display(), self._css_provider)
            except Exception:
                pass
            self._css_provider = None
        wsview = self.workspace.get_workspace_view()
        if wsview is not None:
            wsview.remove_css_class('custom-font')
        self.plugin.set_config_key('font-family', '')
        self.plugin.set_config_key('font-size', '')

    def _apply_font(self, family, size):
        wsview = self.workspace.get_workspace_view()
        if wsview is None:
            return
        safe_family = family.replace("'", "\\'")
        css = (
            ".custom-font {\n"
            "    font-family: '%s';\n"
            "    font-size: %dpx;\n"
            "}\n" % (safe_family, size)
        )
        if self._css_provider is None:
            self._css_provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                self.workspace.get_display(),
                self._css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        self._css_provider.load_from_data(css.encode())
        wsview.add_css_class('custom-font')
        self.plugin.set_config_key('font-family', family)
        self.plugin.set_config_key('font-size', size)

    def build_settings(self):
        family, size = self._read_font_config()
        group = Adw.PreferencesGroup(title=_('Workspace font'))

        row_family = Adw.ActionRow(title=_('Workspace font family'))
        font_dialog = Gtk.FontDialog()
        font_dialog.set_title(_('Choose workspace font family'))
        font_button = Gtk.FontDialogButton(dialog=font_dialog)
        font_button.set_level(Gtk.FontLevel.FAMILY)
        font_button.set_valign(Gtk.Align.CENTER)
        font_button.set_font_desc(Pango.FontDescription.from_string(family))
        font_button.connect('notify::font-desc', self._on_family_changed)
        row_family.add_suffix(font_button)
        row_family.set_activatable_widget(font_button)
        group.add(row_family)

        adj = Gtk.Adjustment(
            value=size,
            lower=MIN_FONT_SIZE,
            upper=MAX_FONT_SIZE,
            step_increment=1,
            page_increment=2,
        )
        row_size = Adw.SpinRow(
            title=_('Workspace font size'),
            adjustment=adj,
            digits=0,
        )
        row_size.connect('notify::value', self._on_size_changed)
        group.add(row_size)

        row_reset = Adw.ActionRow(title=_('Use the system font'))
        reset = Gtk.Button(label=_('Reset'))
        reset.set_valign(Gtk.Align.CENTER)

        def on_reset(_button):
            self._use_system_font()
            system_family, system_size = self._system_font()
            font_button.set_font_desc(Pango.FontDescription.from_string(system_family))
            row_size.set_value(system_size)
            self._use_system_font()

        reset.connect('clicked', on_reset)
        row_reset.add_suffix(reset)
        group.add(row_reset)
        return group

    def _on_family_changed(self, button, gparam):
        desc = button.get_font_desc()
        family = (desc.get_family() if desc is not None else None) or DEFAULT_FONT_FAMILY
        _f, size = self._read_font_config()
        self._apply_font(family, size)

    def _on_size_changed(self, row, gparam):
        size = int(row.get_value())
        family, _s = self._read_font_config()
        self._apply_font(family, size)
