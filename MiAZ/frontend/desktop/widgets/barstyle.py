# File: barstyle.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: How the buttons of the Show and Actions bars are labelled

"""Icons and text, icons only or text only, per bar.

The main window has two bars above the documents: Show (the views and the
Review toggle) and Actions (what acts on the documents). Each bar has its own
style, kept in the App configuration under `toolbar-style-<bar>`. The defaults
are what the bars looked like before the setting existed.
"""

from gettext import gettext as _

from gi.repository import Adw
from gi.repository import Gtk

BOTH = 'both'
ICONS = 'icons'
TEXT = 'text'

# Order of the choices in the settings dropdown.
STYLES = (BOTH, ICONS, TEXT)

SHOW = 'show'
ACTIONS = 'actions'

DEFAULTS = {SHOW: BOTH, ACTIONS: TEXT}


def style_labels():
    """The dropdown labels, in the order of STYLES."""
    return [_('Icons and text'), _('Icons only'), _('Text only')]


def config_key(bar):
    return f'toolbar-style-{bar}'


def get_bar_style(app, bar):
    """The style saved for `bar`, or its default when none or an unknown one is saved."""
    appconf = app.get_config('App')
    value = appconf.get(config_key(bar)) if appconf is not None else None
    return value if value in STYLES else DEFAULTS[bar]


def set_bar_style(app, bar, style):
    if style not in STYLES:
        raise ValueError(f'unknown bar style: {style}')
    appconf = app.get_config('App')
    if appconf is not None:
        appconf.set(config_key(bar), style)


def style_button(button, icon_name, label, style):
    """Give `button` an icon, a label or both, following `style`.

    Works for Gtk.Button, Gtk.ToggleButton and Gtk.MenuButton. With the icon
    alone the label stays as the accessible name, and the tooltip, set by
    whoever built the button, still says what it does.
    """
    if style == TEXT or not icon_name:
        button.set_label(label)
    elif style == ICONS:
        button.set_icon_name(icon_name)
    else:
        button.set_child(Adw.ButtonContent(icon_name=icon_name, label=label))
    button.update_property([Gtk.AccessibleProperty.LABEL], [label])
