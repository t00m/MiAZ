# File: timelineview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Chronological reading view of the filtered documents

import os
from datetime import datetime
from gettext import gettext as _

from gi.repository import Gdk
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.narrative import CONCEPT, describe
from MiAZ.backend.util import date_is_valid, UNKNOWN_DATE
from MiAZ.frontend.desktop.widgets import palette
from MiAZ.frontend.desktop.widgets.contextclick import select_under_pointer

log = MiAZLog('MiAZ.Timeline')

# A stretch at least this long collapses into a dashed gap marker.
GAP_MONTHS = 6

# Every card asks for this width and its labels for less, so all rows ask for
# the same and the spine stays in one place. The labels fill what they get.
CARD_WIDTH = 280
TITLE_MAX_CHARS = 16
TEXT_MAX_CHARS = 20


def two_party_split(pairs):
    """(left, right) when the set moves between exactly two parties, else None."""
    parties = set()
    for sentby, sentto in pairs:
        parties.add(sentby)
        parties.add(sentto)
        # A third party settles it: no later pair can take the count back down,
        # so the whole repository need not be walked to answer "not two".
        if len(parties) > 2:
            return None
    if len(parties) != 2:
        return None
    left, right = sorted(parties)
    return left, right


def newest_first(sdate1, sdate2):
    """Compare two dates for the timeline; the unknown date goes to the end."""
    first, second = ('' if d == UNKNOWN_DATE else d for d in (sdate1, sdate2))
    return (first < second) - (first > second)


def months_between(sdate1, sdate2):
    """Whole months between two YYYYMMDD dates, in either order; 0 when either
    is not a date."""
    if not (date_is_valid(sdate1) and date_is_valid(sdate2)):
        return 0
    first = datetime.strptime(sdate1, '%Y%m%d')
    second = datetime.strptime(sdate2, '%Y%m%d')
    return abs((second.year - first.year) * 12 + (second.month - first.month))


def timeline_marks(prev_sdate, sdate):
    """What to draw above a card: (year or None, gap months or None)."""
    year = sdate[:4] if (prev_sdate is None or sdate[:4] != prev_sdate[:4]) else None
    gap = None
    if prev_sdate is not None and UNKNOWN_DATE not in (prev_sdate, sdate):
        months = months_between(prev_sdate, sdate)
        if months >= GAP_MONTHS:
            gap = months
    return year, gap


class TimelineCard(Gtk.Box):
    """One entry: a headline beside the spine, its detail underneath.

    Between exactly two parties the shape is the one a printed timeline uses: a
    rule runs down the middle and every entry sits on the side of its sender,
    with an arrow pointing back at the rule. Otherwise a side would mean
    nothing, so the rule is at the left and the entries take the whole width.
    Either way the headline carries what names the document while the box under it
    tells the document in words.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.marks = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)

        # A centre box, not a homogeneous one: homogeneous shares the width
        # between all three children, which gave the rule a third of the row.
        # This gives the rule its own width and the halves the rest.
        self.row = Gtk.CenterBox()
        self.left = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.left.add_css_class('miaz-timeline-half')
        self.left.set_hexpand(True)
        self.right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.right.add_css_class('miaz-timeline-half')
        self.right.set_hexpand(True)
        # The rule. Every row draws its own segment, so they meet and read as
        # one line without anything having to be drawn over the list.
        self.spine = Gtk.Box()
        self.spine.add_css_class('miaz-timeline-spine')
        self.row.set_start_widget(self.left)
        self.row.set_center_widget(self.spine)
        self.row.set_end_widget(self.right)

        # The other shape: the rule at the left and one column.
        self.single = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self.single.add_css_class('miaz-timeline-half')
        self.single_spine = Gtk.Box()
        self.single_spine.add_css_class('miaz-timeline-spine')
        self.single_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.single_row.set_margin_start(14)
        self.single_row.append(self.single_spine)
        self.single_row.append(self.single)

        # The card: a headline with an arrow, then the detail box.
        self.card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.card.set_size_request(CARD_WIDTH, -1)
        self.head_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.head.add_css_class('miaz-timeline-head')
        self.head.set_hexpand(True)
        self.label_concept = Gtk.Label(xalign=0)
        self.label_concept.set_hexpand(True)
        self.label_concept.add_css_class('miaz-timeline-title')
        # Cut rather than wrapped. A wrapping label asks for the whole concept
        # on one line as its natural width, and for its longest word as its
        # minimum, so a long concept made its card wider than the others and
        # left the spine at a different place on every row.
        self.label_concept.set_ellipsize(Pango.EllipsizeMode.END)
        self.label_concept.set_max_width_chars(TITLE_MAX_CHARS)
        self.label_date = Gtk.Label(xalign=1)
        self.label_date.add_css_class('miaz-timeline-date')
        self.head.append(self.label_concept)
        self.head.append(self.label_date)
        self.arrow = Gtk.Image()
        self.arrow.add_css_class('miaz-timeline-arrow')
        self.arrow.set_pixel_size(24)
        self.arrow.set_valign(Gtk.Align.CENTER)
        self.head_row.append(self.head)
        self.head_row.append(self.arrow)

        # The document told in words, under the headline.
        self.body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.body.add_css_class('miaz-timeline-body')
        self.label_text = Gtk.Label(xalign=0)
        self.label_text.set_wrap(True)
        self.label_text.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.label_text.set_max_width_chars(TEXT_MAX_CHARS)
        self.label_text.set_hexpand(True)
        self.body.append(self.label_text)

        self.card.append(self.head_row)
        self.card.append(self.body)
        self.append(self.marks)
        self.append(self.row)
        self.append(self.single_row)

    def update(self, item, prev, split, app, position=0):
        while (child := self.marks.get_first_child()) is not None:
            self.marks.remove(child)
        year, gap = timeline_marks(prev.date if prev is not None else None, item.date)
        if gap is not None:
            gap_label = Gtk.Label(label=_('No documents for {months} months').format(months=gap))
            gap_label.add_css_class('dim-label')
            gap_label.add_css_class('miaz-timeline-gap')
            self.marks.append(gap_label)
        if year is not None:
            self.marks.append(self._year_separator(year))

        concept = item.subtitle or os.path.basename(item.id)
        self.label_concept.set_text(concept)
        # The headline is cut, so the whole of it is one hover away.
        self.label_concept.set_tooltip_text(concept)
        self.label_date.set_text(item.date_dsc)
        self.label_text.set_text(describe(item, app.get_service('index').matters(),
                                          heading=CONCEPT))
        self.card.set_tooltip_text(os.path.basename(item.id))

        # With exactly two parties the side says who sent it.
        self.row.set_visible(split is not None)
        self.single_row.set_visible(split is None)
        if split is None:
            self._place(self.single)
        else:
            self._place(self.right if item.sentby_id == split[1] else self.left)
        self._paint(position)

    def _place(self, target):
        """Move the card to its column and turn the arrow towards the spine."""
        on_right = target is not self.left
        parent = self.card.get_parent()
        if parent is not target:
            if parent is not None:
                parent.remove(self.card)
            target.append(self.card)
        # The arrow is the first thing on a right-hand card and the last thing
        # on a left-hand one, so it always points back at the rule.
        first = self.head_row.get_first_child()
        if on_right and first is not self.arrow:
            self.head_row.reorder_child_after(self.head, self.arrow)
        elif not on_right and first is self.arrow:
            self.head_row.reorder_child_after(self.arrow, self.head)
        self.arrow.set_from_icon_name(
            'pan-start-symbolic' if on_right else 'pan-end-symbolic')
        for widget, css in ((self.head, 'miaz-timeline-head'),
                            (self.body, 'miaz-timeline-body')):
            widget.remove_css_class(f'{css}-right')
            widget.remove_css_class(f'{css}-left')
            widget.add_css_class(f'{css}-right' if on_right else f'{css}-left')

    def _paint(self, position):
        """Alternate the two tones, the way a printed timeline does."""
        tone = 'a' if position % 2 == 0 else 'b'
        other = 'b' if tone == 'a' else 'a'
        for widget, css in ((self.head, 'miaz-timeline-head'),
                            (self.body, 'miaz-timeline-body'),
                            (self.arrow, 'miaz-timeline-arrow')):
            widget.remove_css_class(f'{css}-{other}')
            widget.add_css_class(f'{css}-{tone}')

    def _year_separator(self, year):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        label = Gtk.Label(label=_('Unknown date') if year == UNKNOWN_DATE[:4] else year)
        label.add_css_class('title-4')
        for widget in (Gtk.Separator(), label, Gtk.Separator()):
            if isinstance(widget, Gtk.Separator):
                widget.set_hexpand(True)
                widget.set_valign(Gtk.Align.CENTER)
            box.append(widget)
        return box


class MiAZTimelineView(Gtk.Box):
    """Pure view over the filtered set; the sidebar does all the filtering."""
    __gtype_name__ = 'MiAZTimelineView'
    _css_installed = False

    def __init__(self, app, model=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app = app
        self.log = MiAZLog('MiAZTimelineView')
        self._install_css()
        self._split = None
        # Pending rebind, so a burst of model changes costs one pass.
        self._rebind_id = None
        # True while this page is the one on screen. The list carries no model
        # otherwise, so a hidden page builds no rows.
        self._showing = False
        # Set when the documents changed while hidden, read when shown again.
        self._stale = True
        # Any Gio.ListModel of MiAZItem works; plugins can hand in their own.
        shared = None
        if model is None:
            view = self.app.get_widget('workspace-view')
            model = view.filter_model
            shared = view.get_selection()
        sorter = Gtk.CustomSorter.new(self._sort_by_date)
        self.sort_model = Gtk.SortListModel(model=model, sorter=sorter)
        # The timeline has its own order, so it cannot hold the selection of
        # the document list, which goes by position. It keeps one of its own
        # and copies each change across, both ways, by document.
        self.marked = Gtk.MultiSelection.new(self.sort_model)
        self._copying = False
        self.selection = None
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self._on_setup)
        factory.connect('bind', self._on_bind)
        self.listview = Gtk.ListView(factory=factory)
        self.listview.add_css_class('miaz-timeline')
        self.listview.connect('activate', self._on_activate)
        if shared is not None:
            self.selection = shared
            self.marked.connect('selection-changed', self._on_marked_changed)
            shared.connect('selection-changed', self._on_shared_changed)
            self._setup_context_menu()
        scrwin = Gtk.ScrolledWindow()
        scrwin.set_hexpand(True)
        scrwin.set_vexpand(True)
        scrwin.set_child(self.listview)
        self.append(scrwin)
        self.sort_model.connect('items-changed', self._on_items_changed)
        # The list gets its model when the page is shown, not before. An
        # Adw.ViewStack measures the pages it is not showing, which was enough
        # to make this one build hundreds of rows while the user was looking at
        # the document list.
        self.connect('map', self._on_map)
        self.connect('unmap', self._on_unmap)

    def _sort_by_date(self, item1, item2, data):
        return newest_first(item1.date, item2.date)

    def set_active(self, active):
        """Say whether this is the page on screen.

        An Adw.ViewStack maps a page the first time it is shown and never
        unmaps it again, so 'unmap' alone cannot tell the view it has been
        switched away from: whoever owns the stack has to say. Inactive means
        no model, which means no rows and no cards.
        """
        if active == self._showing:
            return
        self._showing = active
        if active:
            if self._stale:
                self.refresh_split()
            self._read_shared_selection()
            self.listview.set_model(self.marked)
        else:
            self._cancel_rebind()
            self.listview.set_model(None)

    def _cancel_rebind(self):
        if self._rebind_id is not None:
            GLib.source_remove(self._rebind_id)
            self._rebind_id = None

    def _on_map(self, *args):
        # For an owner that does not drive set_active, such as a plugin
        # embedding this view in a container of its own.
        self.set_active(True)

    def _on_unmap(self, *args):
        self.set_active(False)

    def _on_items_changed(self, *args):
        self._stale = True
        if self._showing:
            self.refresh_split()
            self._schedule_rebind()

    def get_split(self):
        """The two parties the set moves between, or None. Answered lazily.

        A hidden page does not follow the filters, so the answer is worked out
        on the first ask after the documents changed.
        """
        if self._stale:
            self.refresh_split()
        return self._split

    def refresh_split(self):
        def pairs():
            for position in range(self.sort_model.get_n_items()):
                item = self.sort_model.get_item(position)
                yield item.sentby_id, item.sentto_id

        # A generator, so two_party_split can stop at the third party rather
        # than making the whole repository into a list first.
        self._split = two_party_split(pairs())
        self._stale = False
        if self._split is None:
            self.listview.remove_css_class('miaz-timeline-two')
            self.listview.add_css_class('miaz-timeline-one')
        else:
            self.listview.remove_css_class('miaz-timeline-one')
            self.listview.add_css_class('miaz-timeline-two')

    def _schedule_rebind(self):
        """Ask for a rebind on the next idle, coalescing bursts into one.

        The model cannot be swapped from inside its own items-changed
        emission: GTK is halfway through updating the rows it lists and
        crashes. The swap therefore waits for the main loop.
        """
        if self._rebind_id is None:
            self._rebind_id = GLib.idle_add(self._rebind)

    def _rebind(self):
        # Taking the model off and back rebinds every row, so cards change sides
        # and the year and gap marks are recomputed against their neighbour.
        self._rebind_id = None
        if self._showing:
            self.listview.set_model(None)
            self._read_shared_selection()
            self.listview.set_model(self.marked)
        return GLib.SOURCE_REMOVE

    @staticmethod
    def _copy_selection(source, target):
        """Select in one model the documents selected in the other."""
        chosen = source.get_selection()
        ids = {source.get_item(chosen.get_nth(i)).id for i in range(chosen.get_size())}
        count = target.get_n_items()
        wanted = Gtk.Bitset.new_empty()
        if ids:
            for position in range(count):
                if target.get_item(position).id in ids:
                    wanted.add(position)
        target.set_selection(wanted, Gtk.Bitset.new_range(0, count))

    def _read_shared_selection(self):
        if self.selection is None:
            return
        self._copying = True
        try:
            self._copy_selection(self.selection, self.marked)
        finally:
            self._copying = False

    def _on_shared_changed(self, *_args):
        if self._showing and not self._copying:
            self._read_shared_selection()

    def _on_marked_changed(self, *_args):
        if not self._showing or self._copying:
            return
        self._copying = True
        try:
            self._copy_selection(self.marked, self.selection)
        finally:
            self._copying = False

    def _setup_context_menu(self):
        """A right click opens the same menu the document list does."""
        self._context_popover = Gtk.PopoverMenu()
        self._context_popover.set_parent(self.listview)
        self._context_popover.set_has_arrow(False)
        # Nested, so a long submenu is not squeezed into this one's height.
        self._context_popover.set_flags(Gtk.PopoverMenuFlags.NESTED)
        gesture = Gtk.GestureClick.new()
        gesture.set_button(3)
        gesture.connect('pressed', self._on_right_click)
        self.listview.add_controller(gesture)

    def _on_right_click(self, gesture, n_press, x, y):
        menu_model = self.app.get_widget('workspace-menu-selection')
        if menu_model is None:
            return
        select_under_pointer(self.listview, x, y)
        self._context_popover.set_menu_model(menu_model)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 0, 0
        self._context_popover.set_pointing_to(rect)
        self._context_popover.popup()

    def _on_setup(self, factory, list_item):
        list_item.set_child(TimelineCard())

    def _on_bind(self, factory, list_item):
        position = list_item.get_position()
        prev = self.sort_model.get_item(position - 1) if position > 0 else None
        list_item.get_child().update(list_item.get_item(), prev, self._split,
                                     self.app, position)

    def _on_activate(self, listview, position):
        item = listview.get_model().get_item(position)
        self.app.get_service('actions').document_display(item.id)

    @classmethod
    def _install_css(cls):
        if cls._css_installed:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        # Two tones alternating down the page, a rule between the columns and
        # an arrow from each headline back to it. The colours, light and dark,
        # come from the palette; this is the shape.
        palette.install_css(display)
        css = (
            ".miaz-timeline-half { padding: 2px 14px; }"
            ".miaz-timeline-spine { min-width: 4px; }"
            # Longhands only: the palette's provider comes first and a later
            # `border` shorthand would reset its border colours.
            ".miaz-timeline-head {"
            " padding: 4px 12px;"
            " border-width: 1px;"
            " border-style: solid;"
            " border-radius: 4px; }"
            ".miaz-timeline-title { font-weight: bold; }"
            ".miaz-timeline-date { font-size: 0.85em; }"
            ".miaz-timeline-body {"
            " padding: 6px 12px;"
            " margin-bottom: 4px;"
            " border-width: 0 1px 1px 1px;"
            " border-style: solid;"
            " border-radius: 0 0 4px 4px; }"
            # The head is rounded away from the spine, square towards it.
            ".miaz-timeline-head-left { border-radius: 4px 4px 0 0; }"
            ".miaz-timeline-head-right { border-radius: 4px 4px 0 0; }"
            ".miaz-timeline-gap { font-style: italic; }"
        )
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode('utf-8'))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        cls._css_installed = True
