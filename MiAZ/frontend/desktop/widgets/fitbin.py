# File: fitbin.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: A bin that says when its bar has no room for text

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import Gtk

# What a phone gives a bar.
MIN_WIDTH = 320


class MiAZFitBin(Adw.BreakpointBin):
    """Holds a bar of buttons that drop their text when it does not fit.

    A bar with labels asks for more than a laptop screen has, once plugins add
    their buttons, and a window cannot be narrower than what it holds. This
    bin asks for MIN_WIDTH only, and calls `restyle` when `compact` changes.

    The limit is measured, not a constant: it depends on the plugins, the
    language and the font. Call queue_fit() after changing what the bar holds.
    """
    __gtype_name__ = 'MiAZFitBin'

    def __init__(self, bar, restyle):
        super().__init__()
        self.compact = False
        self._restyle = restyle
        self._queued = 0
        # A breakpoint bin needs a size of its own; _fit sets the real height.
        self.set_size_request(MIN_WIDTH, 46)
        self.set_child(bar)
        self._breakpoint = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(f'max-width: {MIN_WIDTH}px'))
        self.add_breakpoint(self._breakpoint)
        self.connect('notify::current-breakpoint', self._on_breakpoint_changed)
        self.queue_fit()

    def _on_breakpoint_changed(self, *_args):
        compact = self.get_current_breakpoint() is not None
        if compact != self.compact:
            self.compact = compact
            self._restyle()

    def queue_fit(self):
        """Work out the limit again, once, before the next layout."""
        if not self._queued:
            # Ahead of GTK's layout, or the new labels are laid out once with
            # the old limit and overflow.
            self._queued = GLib.idle_add(self._fit, priority=GLib.PRIORITY_HIGH_IDLE)

    def _fit(self):
        self._queued = 0
        bar = self.get_child()
        compact = self.compact
        if compact:
            # The text has to be there to be measured.
            self.compact = False
            self._restyle()
        needed = bar.measure(Gtk.Orientation.HORIZONTAL, -1).minimum
        height = bar.measure(Gtk.Orientation.VERTICAL, -1).minimum
        if compact:
            self.compact = True
            self._restyle()
        self.set_size_request(MIN_WIDTH, height)
        self._breakpoint.set_condition(
            Adw.BreakpointCondition.parse(f'max-width: {max(needed - 1, 1)}px'))
        return GLib.SOURCE_REMOVE
