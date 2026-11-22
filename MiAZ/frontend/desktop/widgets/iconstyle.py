# File: iconstyle.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: How large list and card icons are, and whether file types are tinted

"""Icon sizes and the file type colours, chosen in Preferences.

Two sizes: list icons (the Type column) and card icons (the file type badge
that stands in for a preview in the Grid, Timeline and Conversations views).
They are kept in the App configuration under `icon-size-list` and
`icon-size-card`, and reach the widgets through one CSS provider: an image
carries `miaz-icon-list` or `miaz-icon-card` and no pixel size of its own, so
changing a size reloads the provider and every visible icon follows, in every
view, without rebinding a row.

File type icons are monochrome unless `filetype-icon-colour` is on. Each file
type image always carries `miaz-filetype-<family>`; the colours in
widgets/palette.py apply only below the class `miaz-filetype-colour`, which
apply() puts on the main window or takes off it.
"""

from gettext import gettext as _

from MiAZ.backend.log import MiAZLog

LIST_SIZES = (16, 24, 32)
CARD_SIZES = (32, 48, 64)

LIST_KEY = 'icon-size-list'
CARD_KEY = 'icon-size-card'
COLOUR_KEY = 'filetype-icon-colour'

DEFAULT_LIST_SIZE = 16
DEFAULT_CARD_SIZE = 48

LIST_CLASS = 'miaz-icon-list'
CARD_CLASS = 'miaz-icon-card'
COLOUR_CLASS = 'miaz-filetype-colour'
FAMILY_CLASS_PREFIX = 'miaz-filetype-'

log = MiAZLog('MiAZ.IconStyle')

# Keys whose stored value was already reported as unusable. One warning per key
# per run: the getters are called on every bind.
_warned = set()

# Display id to the size provider installed on it, as in palette._providers.
_providers = {}


def size_labels(sizes):
    """The dropdown labels, in the order of `sizes`."""
    return [_('{size} px').format(size=size) for size in sizes]


def _appconf(app):
    return app.get_config('App') if app is not None else None


def _get_size(app, key, choices, default):
    appconf = _appconf(app)
    value = appconf.get(key) if appconf is not None else None
    if value is None:
        return default
    if isinstance(value, int) and not isinstance(value, bool) and value in choices:
        return value
    if key not in _warned:
        _warned.add(key)
        log.warning(f"'{key}' holds {value!r}, which is not one of {choices}; "
                    f"using {default}")
    return default


def _set(app, key, value):
    appconf = _appconf(app)
    if appconf is not None:
        appconf.set(key, value)


def get_list_size(app):
    return _get_size(app, LIST_KEY, LIST_SIZES, DEFAULT_LIST_SIZE)


def get_card_size(app):
    return _get_size(app, CARD_KEY, CARD_SIZES, DEFAULT_CARD_SIZE)


def set_list_size(app, size):
    if size not in LIST_SIZES:
        raise ValueError(f'unknown list icon size: {size}')
    _set(app, LIST_KEY, size)


def set_card_size(app, size):
    if size not in CARD_SIZES:
        raise ValueError(f'unknown card icon size: {size}')
    _set(app, CARD_KEY, size)


def get_filetype_colour(app):
    appconf = _appconf(app)
    value = appconf.get(COLOUR_KEY) if appconf is not None else None
    return value is True


def set_filetype_colour(app, on):
    _set(app, COLOUR_KEY, bool(on))


def stylesheet(list_size, card_size):
    return (f".{LIST_CLASS} {{ -gtk-icon-size: {list_size}px; }}\n"
            f".{CARD_CLASS} {{ -gtk-icon-size: {card_size}px; }}\n")


def set_family_class(image, family):
    """Give a file type image the class of its family, dropping the one it had.

    Cells are recycled, so the image may still carry another family's class
    from the row it showed before.
    """
    for css_class in image.get_css_classes():
        if css_class.startswith(FAMILY_CLASS_PREFIX) and css_class != COLOUR_CLASS:
            image.remove_css_class(css_class)
    image.add_css_class(f'{FAMILY_CLASS_PREFIX}{family}')


def _resize_sized_images():
    """Ask every sized image to measure itself again.

    GTK does not always queue a resize when only `-gtk-icon-size` changes, so
    an image could keep its old size until something else relaid it out. Only
    images on screen are walked: list rows are recycled, and a row bound later
    is measured with the new style anyway.
    """
    from gi.repository import Gtk

    def walk(widget):
        if widget.has_css_class(LIST_CLASS) or widget.has_css_class(CARD_CLASS):
            widget.queue_resize()
        child = widget.get_first_child()
        while child is not None:
            walk(child)
            child = child.get_next_sibling()

    toplevels = Gtk.Window.get_toplevels()
    for index in range(toplevels.get_n_items()):
        walk(toplevels.get_item(index))


def apply(app, display=None):
    """Load the sizes into the provider and put the colour class where it belongs."""
    from gi.repository import Gtk
    if display is None:
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
    if display is not None:
        provider = _providers.get(id(display))
        if provider is None:
            provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            _providers[id(display)] = provider
        provider.load_from_string(stylesheet(get_list_size(app), get_card_size(app)))
        _resize_sized_images()
    window = app.get_widget('window') if app is not None else None
    if window is not None:
        if get_filetype_colour(app):
            window.add_css_class(COLOUR_CLASS)
        else:
            window.remove_css_class(COLOUR_CLASS)
