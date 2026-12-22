# File: palette.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: MiAZ's own colours, for the light and the dark theme, in one place

"""Every colour MiAZ writes itself, and the one stylesheet that applies them.

Where libadwaita has a named colour for the job, the widgets use it. What it
has no name for (one hue per filename field, the timeline tones, the post-it
notes) lives here, as a (light, dark) pair. `tests/test_palette.py` fails when
a widget or service module writes a colour value of its own.

The CSS goes through one provider with the light rules first and a
`@media (prefers-color-scheme: dark)` block after them, so GTK restyles every
widget by itself when the scheme changes. Pango markup cannot read CSS, so
markup that carries a colour asks `field_colour()` when it is drawn and is
drawn again on `Adw.StyleManager` `notify::dark`.
"""

# Gtk and Adw are imported where they are used, so the colours and the
# contrast arithmetic can be read without a display (tests/test_palette.py).

LIGHT, DARK = 0, 1

# Text on any of the coloured surfaces below.
TEXT = ('#2b2b2b', '#f2f2f2')

# One hue per filename field, in filename order. The light ones are pastel;
# the dark ones keep the hue at about 28% lightness, under light text.
FIELD_COLOURS = {
    'Date':    ('#cfe3ff', '#274268'),
    'Country': ('#d6f5d6', '#276827'),
    'Group':   ('#fff2c2', '#685a27'),
    'SentBy':  ('#ffd9e3', '#682738'),
    'Purpose': ('#e7dbff', '#3d2768'),
    'Concept': ('#ececec', '#474747'),
    'SentTo':  ('#ffe2c7', '#684627'),
}

# A sidebar control that narrows the view wears its field colour
# (workspace._highlight_sidebar_filters). A filter that is not one of the
# fields (the searches, a plugin's dropdown) shares one more hue.
FILTER_COLOURS = dict(FIELD_COLOURS, Other=('#cdeff0', '#245a5c'))

# File type icons, only while the user has turned colours on (iconstyle.py).
# An icon is not text, so the bar is 3:1 against the view (WCAG 1.4.11);
# each pair clears 4:1 against #ffffff and #1e1e1e.
FILETYPE_COLOURS = {
    'pdf':          ('#c01c28', '#ff7b63'),
    'image':        ('#9141ac', '#dc8add'),
    'text':         ('#5e5c64', '#c0bfbc'),
    'document':     ('#1c71d8', '#62a0ea'),
    'spreadsheet':  ('#1f8a4c', '#57e389'),
    'presentation': ('#c64600', '#ffa348'),
    'archive':      ('#865e3c', '#cdab8f'),
}

# A pill whose field has no value.
MISSING_COLOURS = ('#f5c2c7', '#68272e')

# The Review toggle: amber, as work waiting, not red as an error. Pairs of
# (text, background): light, light checked, dark, dark checked.
REVIEW_COLOURS = [
    ('#6b4a00', '#f9ebc9'),
    ('#6b4a00', '#f4d998'),
    ('#f8e45c', '#4d3f20'),
    ('#f8e45c', '#74591a'),
]

# Highlights in the rename dialog's filename line, as Pango attributes: a
# changed field and a field that is not usable yet. Pango cannot follow the
# theme, so each is one saturated hue drawn translucent: over white it gives a
# light tint under dark text, over the dark dialog a dark tint under light
# text, and both keep a contrast above 6:1 (see tests/test_palette.py).
SEGMENT_CHANGED = 'background="#3584e4" bgalpha="22%"'
SEGMENT_PROBLEM = 'background="#e5a50a" bgalpha="35%"'

# The page behind a thumbnail is paper, white in both themes.
PAPER = '#ffffff'

# The inline web pages: the Markdown viewer and the Browser's empty page.
MARKDOWN_COLOURS = {
    LIGHT: {'fg': '#2e2e2e', 'code_bg': 'rgba(0,0,0,0.06)', 'border': '#d0d0d0',
            'link': '#1a5fb4', 'quote': '#666666'},
    DARK: {'fg': '#e3e3e3', 'code_bg': 'rgba(255,255,255,0.08)', 'border': '#555555',
           'link': '#78aeed', 'quote': '#aaaaaa'},
}

WELCOME_COLOURS = {
    LIGHT: {'title': '#2e2e2e', 'version': '#5e5e5e', 'hint': '#777777'},
    DARK: {'title': '#e0e0e0', 'version': '#b0b0b0', 'hint': '#909090'},
}


def is_dark() -> bool:
    try:
        from gi.repository import Adw
        return bool(Adw.StyleManager.get_default().get_dark())
    except Exception:
        return False


def theme_index(dark=None) -> int:
    if dark is None:
        dark = is_dark()
    return DARK if dark else LIGHT


def field_colour(field, dark=None) -> str:
    """The background of one field, for the theme in use (or the one asked)."""
    return FIELD_COLOURS[field][theme_index(dark)]


def _luminance(hex_colour):
    value = hex_colour.lstrip('#')
    if len(value) == 3:
        value = ''.join(c * 2 for c in value)
    channels = []
    for i in (0, 2, 4):
        c = int(value[i:i + 2], 16) / 255
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    r, g, b = channels
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg_hex, bg_hex) -> float:
    """WCAG 2 contrast ratio of two opaque colours, from 1 to 21."""
    high, low = sorted((_luminance(fg_hex), _luminance(bg_hex)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def _rules(t):
    """The coloured rules for one theme; `t` is LIGHT or DARK."""
    text = TEXT[t]
    rules = [
        # Pills and chips: the field hues.
        f".miaz-pill {{ color: {text}; }}",
        f".miaz-pill-missing {{ background-color: {MISSING_COLOURS[t]}; }}",
        f".miaz-chip {{ color: {text}; }}",
    ]
    for family, pair in FILETYPE_COLOURS.items():
        rules.append(f".miaz-filetype-colour .miaz-filetype-{family} {{ color: {pair[t]}; }}")
    for key, pair in FIELD_COLOURS.items():
        rules.append(f".miaz-pill-{key} {{ background-color: {pair[t]}; }}")
        rules.append(f".miaz-chip-{key} {{ background-color: {pair[t]}; }}")
        rules.append(f".miaz-header-{key} {{ background-color: {pair[t]}; }}")

    # Active filters in the sidebar: the dropdown's button, the entry itself.
    for key, pair in FILTER_COLOURS.items():
        rules.append(f"dropdown.miaz-filter-{key} > button, entry.miaz-filter-{key} {{"
                     f" background-color: {pair[t]}; color: {text}; }}")
        rules.append(f"dropdown.miaz-filter-{key} > button:hover {{"
                     " background-image: image(alpha(currentColor, 0.08)); }")

    # Filenames view.
    rules += [
        f".miaz-filename-row label {{ color: {text}; }}",
        f".miaz-filenames-header button {{ color: {text}; }}",
        ".miaz-header-Extension {"
        f" background-color: {('#ffffff', '#2e2e32')[t]};"
        f" border: 1px solid {('#d8d8d8', '#4a4a50')[t]}; }}",
    ]

    # Timeline: two tones alternating down the page.
    rules += [
        f".miaz-timeline-spine {{ background-color: {('#2b2b2b', '#c0c0c0')[t]}; }}",
        f".miaz-timeline-head {{ color: {text}; }}",
        ".miaz-timeline-body {"
        f" background-color: {('#ffffff', '#2a2a2e')[t]}; color: {text}; }}",
        ".miaz-timeline-head-a {"
        f" background-color: {('#f4f4c3', '#4c4c24')[t]};"
        f" border-color: {('#cfcf7a', '#7a7a3a')[t]}; }}",
        f".miaz-timeline-body-a {{ border-color: {('#cfcf7a', '#7a7a3a')[t]}; }}",
        f".miaz-timeline-arrow-a {{ color: {('#c5d92b', '#b8c934')[t]}; }}",
        ".miaz-timeline-head-b {"
        f" background-color: {('#efefef', '#3a3a3e')[t]};"
        f" border-color: {('#cfcfcf', '#56565c')[t]}; }}",
        f".miaz-timeline-body-b {{ border-color: {('#cfcfcf', '#56565c')[t]}; }}",
        f".miaz-timeline-arrow-b {{ color: {('#b8b8b8', '#6e6e74')[t]}; }}",
    ]

    # Conversation bubbles: incoming grey, outgoing blue.
    rules += [
        f".miaz-bubble {{ color: {text}; }}",
        f".miaz-bubble-in {{ background-color: {('#ededed', '#3a3a3e')[t]}; }}",
        f".miaz-bubble-out {{ background-color: {FIELD_COLOURS['Date'][t]}; }}",
        f".miaz-bubble-page, .miaz-grid-page {{ background-color: {PAPER}; }}",
    ]

    # The Review toggle.
    fg, bg = REVIEW_COLOURS[2 * t]
    _fg, checked = REVIEW_COLOURS[2 * t + 1]
    rules += [
        f"button.miaz-review {{ background-color: {bg}; color: {fg}; }}",
        f"button.miaz-review:checked {{ background-color: {checked}; }}",
    ]

    # Post-it notes on the notes board.
    rules += [
        ".miaz-postit {"
        " background-image: linear-gradient(160deg, "
        f"{('#fff7bd', '#5c5214')[t]} 0%, {('#ffe97a', '#6e6118')[t]} 100%);"
        f" color: {('#3a3208', '#fbf1b0')[t]};"
        f" box-shadow: 0 2px 5px {('rgba(0,0,0,0.28)', 'rgba(0,0,0,0.55)')[t]}; }}",
        ".miaz-postit:hover {"
        " background-image: linear-gradient(160deg, "
        f"{('#ffface', '#665b17')[t]} 0%, {('#fff093', '#7a6b1c')[t]} 100%);"
        f" box-shadow: 0 3px 9px {('rgba(0,0,0,0.34)', 'rgba(0,0,0,0.65)')[t]}; }}",
        f".miaz-postit-pin {{ color: {('#c0392b', '#ff7b6b')[t]}; }}",
        # Colour only: the stripe's width is shape, in services/notes.py.
        f".miaz-postit-prio-high {{ border-top-color: {('#e08600', '#f0a030')[t]}; }}",
        f".miaz-postit-prio-critical {{ border-top-color: {('#c0392b', '#ff7b6b')[t]}; }}",
    ]
    return rules


# Rules with no colour of their own: named libadwaita colours, which follow
# the theme already.
_NAMED = [
    # Column headers: Adwaita dims them to about 2.2:1 against the list, below
    # the 4.5:1 WCAG asks for text.
    "columnview > header > button, columnview > header > button label"
    " { color: alpha(@view_fg_color, 0.85); opacity: 1; }",
    "button.miaz-review:hover { background-image: image(alpha(currentColor, 0.08)); }",
]


def stylesheet() -> str:
    """Light rules, then the same selectors again for the dark scheme."""
    light = '\n'.join(_rules(LIGHT) + _NAMED)
    dark = '\n'.join('  ' + rule for rule in _rules(DARK))
    return f"{light}\n@media (prefers-color-scheme: dark) {{\n{dark}\n}}\n"


# GtkCssProvider:prefers-color-scheme and Gtk.InterfaceColorScheme arrived
# in GTK 4.20; below that the provider gets one theme's rules at a time.
GTK_CSS_COLOR_SCHEME = (4, 20)

# Display id to the provider installed on it. Kept so the provider lives as
# long as the display does, and so a second install is a no-op.
_providers = {}


def _sync_scheme(provider):
    """Tell the provider which scheme is in use.

    A GtkCssProvider answers `@media (prefers-color-scheme: dark)` from its
    own `prefers-color-scheme` property (GTK 4.20), which an application
    provider does not take from the settings by itself. Adw.StyleManager
    decides what dark means for MiAZ (the system preference, or the scheme
    forced in the settings), so it drives the property. A GTK too old to
    have the property gets the rules of the scheme in use, reloaded.
    """
    from gi.repository import Gtk
    dark = is_dark()
    if (Gtk.MAJOR_VERSION, Gtk.MINOR_VERSION) >= GTK_CSS_COLOR_SCHEME:
        wanted = (Gtk.InterfaceColorScheme.DARK if dark
                  else Gtk.InterfaceColorScheme.LIGHT)
        if provider.props.prefers_color_scheme != wanted:
            provider.props.prefers_color_scheme = wanted
    else:
        rules = _rules(DARK if dark else LIGHT) + _NAMED
        provider.load_from_string('\n'.join(rules))


def set_filter_highlight(widget, key=None) -> None:
    """Give a filter control the colour of `key`, or none with None."""
    for name in FILTER_COLOURS:
        css = f'miaz-filter-{name}'
        if name == key:
            widget.add_css_class(css)
        elif widget.has_css_class(css):
            widget.remove_css_class(css)


def install_css(display=None) -> None:
    """Install the palette's stylesheet on a display, once, and keep it on
    the scheme Adw.StyleManager says is in use."""
    from gi.repository import Adw
    from gi.repository import Gtk
    if display is None:
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
    if display is None or id(display) in _providers:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(stylesheet())
    _sync_scheme(provider)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    _providers[id(display)] = provider
    Adw.StyleManager.get_for_display(display).connect(
        'notify::dark', lambda *_a: _sync_scheme(provider))
