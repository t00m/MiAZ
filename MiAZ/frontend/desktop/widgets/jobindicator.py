# File: jobindicator.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: What is running in the background, in the header bar

from gettext import gettext as _

import gi
gi.require_version('Gtk', '4.0')

from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.log import MiAZLog

# How long work has to run before it is worth showing. Most background jobs in
# MiAZ are housekeeping that finishes in well under this: a workspace scan, an
# index reload, a history settle. They are recorded and counted, and a spinner
# that appeared for each of them would flicker through ordinary browsing.
SHOW_AFTER_MS = 500


class MiAZJobIndicator(Gtk.MenuButton):
    """A spinner, a count, and a list of what is running, waiting or failed.

    A failure keeps the indicator on screen until the next job is added. A
    spinner that vanishes with no outcome is how a failure goes unnoticed.
    """
    __gtype_name__ = 'MiAZJobIndicator'

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.log = MiAZLog('MiAZ.JobIndicator')
        self._show_id = 0

        self.spinner = Gtk.Spinner()
        self.spinner.start()
        self.count_label = Gtk.Label()
        self.count_label.add_css_class('caption')
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        box.append(self.spinner)
        box.append(self.count_label)
        self.set_child(box)
        self.set_tooltip_text(_('Work running in the background'))
        self.set_visible(False)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.list_box.set_margin_top(12)
        self.list_box.set_margin_bottom(12)
        self.list_box.set_margin_start(12)
        self.list_box.set_margin_end(12)
        popover = Gtk.Popover()
        popover.set_child(self.list_box)
        self.set_popover(popover)

        queue = self.app.get_service('jobs')
        if queue is not None:
            queue.connect('job-added', self._on_changed)
            queue.connect('job-changed', self._on_changed)
            queue.connect('job-removed', self._on_changed)

        # If the window closes while the 500ms timer is still pending, the
        # source must not fire against a widget that is already gone.
        self.connect('destroy', self._on_destroy)

    def _on_destroy(self, _widget):
        self._cancel_timer()

    def _on_changed(self, _queue, _job):
        self._refresh()

    def _refresh(self):
        queue = self.app.get_service('jobs')
        if queue is None:
            return
        running = queue.running()
        pending = queue.pending()
        failed = self._failed(queue)
        # A failure counts as something to show. Deriving this from running
        # and pending alone hid the indicator the moment a job failed, so the
        # spinner disappeared and the failure was never seen.
        if not (running or pending or failed):
            self._cancel_timer()
            self.set_visible(False)
            # Cleared, not just hidden: the next thing to run would otherwise
            # open a popover still listing the last one.
            self._rebuild([], [], [])
            return

        # The count is work in flight. A failure is listed, not counted: it is
        # not running any more.
        in_flight = len(running) + len(pending)
        self.count_label.set_text(str(in_flight) if in_flight > 1 else '')
        if in_flight:
            self.spinner.start()
        else:
            self.spinner.stop()
        self._rebuild(running, pending, failed)
        if not self.get_visible() and self._show_id == 0:
            self._show_id = GLib.timeout_add(SHOW_AFTER_MS, self._show_if_busy)

    def _show_if_busy(self):
        """Show only if the work is still going. Anything that finished inside
        the window was never worth a spinner."""
        self._show_id = 0
        queue = self.app.get_service('jobs')
        if queue is None:
            return GLib.SOURCE_REMOVE
        if queue.running() or queue.pending() or self._failed(queue):
            self.set_visible(True)
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _failed(queue) -> list:
        """The failures the queue is still holding.

        Asked for by name rather than assumed, so an older queue without the
        accessor simply has no failures to show.
        """
        lister = getattr(queue, 'failed', None)
        return lister() if lister is not None else []

    def _cancel_timer(self):
        if self._show_id != 0:
            GLib.source_remove(self._show_id)
            self._show_id = 0

    def _rebuild(self, running, pending, failed=()):
        child = self.list_box.get_first_child()
        while child is not None:
            self.list_box.remove(child)
            child = self.list_box.get_first_child()

        self._add_heading(_('Background work'))
        for job in running:
            self._add_running(job)
        if pending:
            self._add_heading(_('Pending'))
            for job in pending:
                self._add_line(job.label)
        if failed:
            self._add_heading(_('Failed'))
            for job in failed:
                self._add_failed(job)

    def _add_heading(self, text):
        label = Gtk.Label(xalign=0)
        label.set_markup(f'<b>{GLib.markup_escape_text(text)}</b>')
        self.list_box.append(label)

    def _add_line(self, text):
        label = Gtk.Label(xalign=0, label=text)
        label.set_ellipsize(3)  # Pango.EllipsizeMode.END, without the import
        self.list_box.append(label)

    def _add_running(self, job):
        if getattr(job, 'cancellable', False):
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            label = Gtk.Label(xalign=0, label=job.label, hexpand=True)
            label.set_ellipsize(3)
            row.append(label)
            stop = Gtk.Button(label=_('Stop'))
            stop.add_css_class('destructive-action')
            stop.set_sensitive(not job.cancelled())
            stop.connect('clicked', self._on_stop_clicked, job)
            row.append(stop)
            self.list_box.append(row)
        else:
            self._add_line(job.label)
        if job.message:
            self._add_line(f'   {job.message}')
        if job.fraction is not None:
            bar = Gtk.ProgressBar()
            bar.set_fraction(job.fraction)
            self.list_box.append(bar)

    def _on_stop_clicked(self, button, job):
        button.set_sensitive(False)
        queue = self.app.get_service('jobs')
        if queue is not None:
            queue.cancel(job)

    def _add_failed(self, job):
        """A failure says what failed and, when there is one, why."""
        self._add_line(_('{label}: failed').format(label=job.label))
        if job.error is not None:
            self._add_line(f'   {job.error}')

    def describe(self) -> str:
        """Everything the popover is showing, as one string. For tests."""
        parts = []
        child = self.list_box.get_first_child()
        while child is not None:
            if isinstance(child, Gtk.Label):
                parts.append(child.get_text())
            child = child.get_next_sibling()
        return '\n'.join(parts)
