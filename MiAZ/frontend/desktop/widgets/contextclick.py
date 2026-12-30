# File: contextclick.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Make a right click act on the document under the pointer

from gi.repository import GLib
from gi.repository import Gtk


def _row_at(view, x, y):
    """The row or cell of a list, grid or column view at a point, or None."""
    widget = view.pick(x, y, Gtk.PickFlags.DEFAULT)
    while widget is not None and widget is not view:
        # What GTK calls the widget it wraps around each item.
        if widget.get_css_name() in ('row', 'child'):
            return widget
        widget = widget.get_parent()
    return None


def select_under_pointer(view, x, y):
    """Select the item at this point, unless it already is.

    GTK selects with the left button only, so the menu of a right click acted
    on whatever was selected before. A click inside a selection of several
    keeps them all, as file managers do. Returns False when nothing is there.
    """
    row = _row_at(view, x, y)
    if row is None:
        return False
    if not row.get_state_flags() & Gtk.StateFlags.SELECTED:
        # (modify, extend): neither, so it replaces the selection.
        row.activate_action('listitem.select', GLib.Variant('(bb)', (False, False)))
    return True
