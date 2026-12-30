# File: calendarview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Calendar view: how many documents each day holds, by month or year

from datetime import date
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.daycount import (count_in_month, count_in_year, day_key,
                                   documents_by_day, ids_in_period, is_today,
                                   month_weeks,
                                   newest_month, shift_month, weekday_order)

MODE_MONTH = 'month'
MODE_YEAR = 'year'

# App config key holding the mode last chosen. App scope, like the columns.
MODE_CONFIG_KEY = 'calendar-mode'

# Dates of projects listed above the calendar. The days show the rest.
MAX_DUE = 12

# Concepts written in the cell of a day, and in its tooltip.
MAX_CONCEPTS = 2
MAX_TIP_CONCEPTS = 10

# A Monday, so date(2024, 1, 1 + n) is weekday n (0 is Monday).
_A_MONDAY = date(2024, 1, 1)


def _weekday_name(weekday):
    """The locale's short name of a weekday, 0 being Monday."""
    return _A_MONDAY.replace(day=1 + weekday).strftime('%a')


def _day(key):
    return date(int(key[:4]), int(key[4:6]), int(key[6:]))


def _month_name(month):
    return date(2000, month, 1).strftime('%B').capitalize()


class MiAZCalendarView(Gtk.Box):
    """The filtered documents counted per day, a month or a year at a time.

    The sidebar filters apply, except the date range: the calendar chooses
    its own period, and a range from the sidebar would only blank out the
    months the user moves to. Clicking a day with documents shows those
    documents in Details.
    """
    __gtype_name__ = 'MiAZCalendarView'
    _css_installed = False
    # Days, not documents: the main window hides what acts on a selection
    # nobody can see here.
    shows_documents = False

    def __init__(self, app, model=None, workspace=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app = app
        self.log = MiAZLog('MiAZCalendarView')
        self._install_css()
        self._showing = False
        self._stale = True
        self._render_id = None
        self._days = {}
        self._undated = 0
        # {document id: concept}, for the cells of the month.
        self._concepts = {}
        # No room for concepts in the cells: a narrow window.
        self._compact = False
        # Placed on the newest month with documents the first time there are
        # any; after that the user moves it.
        self._positioned = False
        today = date.today()
        self._year, self._month = today.year, today.month
        self._mode = self._saved_mode()

        self._filter = None
        self._filter_dirty = False
        self._workspace = None
        # The list a day click put on the workspace, and whether the calendar
        # leaves it out: that list is for Details, and kept here it would
        # empty every other day of the calendar.
        self._day_list = None
        self._ignore_list = False
        if model is None:
            # Its own filter over every document, so the date range can be
            # left out; it refilters whenever the workspace does.
            workspace = workspace or self.app.get_widget('workspace')
            self._workspace = workspace
            self._filter = Gtk.CustomFilter.new(
                lambda item: workspace.matches_ignoring_date(
                    item, ignore_list=self._ignore_list))
            model = Gtk.FilterListModel(model=workspace.view.store,
                                        filter=self._filter)
            workspace.connect('workspace-view-filtered', self._on_filters_changed)
        self.model = model
        self.model.connect('items-changed', self._on_items_changed)

        self._due = {}
        self._due_shown = []
        self._projects = self.app.get_service('projects')
        if self._projects is not None:
            self._projects.connect('projects-changed', self._on_items_changed)

        self.append(self._build_header())
        # What is due in the period on screen, each a way to its project.
        self.due_box = Adw.WrapBox(child_spacing=6, line_spacing=6,
                                   margin_start=12, margin_end=12,
                                   margin_bottom=6, visible=False)
        self.append(self.due_box)
        self.body = Gtk.ScrolledWindow()
        self.body.set_hexpand(True)
        self.body.set_vexpand(True)
        self.body.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.append(self.body)
        self.undated_label = Gtk.Label(xalign=0)
        self.undated_label.add_css_class('dim-label')
        self.undated_label.set_margin_start(12)
        self.undated_label.set_margin_bottom(6)
        self.undated_label.set_visible(False)
        self.append(self.undated_label)
        # The date tag stays above the calendar, which does not follow it.
        self.date_label = Gtk.Label(
            xalign=0, wrap=True, margin_start=12, margin_bottom=6, visible=False,
            label=_('The date filter does not apply to the calendar'))
        self.date_label.add_css_class('dim-label')
        self.append(self.date_label)

        self.connect('map', lambda *_a: self.set_active(True))
        self.connect('unmap', lambda *_a: self.set_active(False))

    def _build_header(self):
        # The period on the left and the modes on the right; the second goes
        # under the first when both do not fit.
        header = Adw.WrapBox(child_spacing=6, line_spacing=6,
                             justify=Adw.JustifyMode.SPREAD, justify_last_line=True)
        header.set_margin_start(8)
        header.set_margin_end(8)
        header.set_margin_top(6)
        header.set_margin_bottom(6)

        self.button_prev = Gtk.Button.new_from_icon_name('go-previous-symbolic')
        self.button_prev.add_css_class('flat')
        self.button_prev.connect('clicked', lambda *_a: self.step(-1))
        self.button_next = Gtk.Button.new_from_icon_name('go-next-symbolic')
        self.button_next.add_css_class('flat')
        self.button_next.connect('clicked', lambda *_a: self.step(1))
        self.button_today = Gtk.Button.new_with_label(_('Today'))
        self.button_today.add_css_class('flat')
        self.button_today.connect('clicked', lambda *_a: self.go_today())
        self.title = Gtk.Label(xalign=0)
        self.title.add_css_class('heading')
        self.title.set_ellipsize(Pango.EllipsizeMode.END)
        # The count of the period, as a button: it shows those documents.
        self.button_show = Gtk.Button()
        self._show_content = Adw.ButtonContent(icon_name='view-list-symbolic')
        self.button_show.set_child(self._show_content)
        self.button_show.connect('clicked', lambda *_a: self.show_period())

        self.button_month = Gtk.ToggleButton.new_with_label(_('Month'))
        self.button_year = Gtk.ToggleButton.new_with_label(_('Year'))
        self.button_year.set_group(self.button_month)
        modes = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        modes.add_css_class('linked')
        modes.append(self.button_month)
        modes.append(self.button_year)
        (self.button_month if self._mode == MODE_MONTH else self.button_year).set_active(True)
        self.button_month.connect('toggled', self._on_mode_toggled, MODE_MONTH)
        self.button_year.connect('toggled', self._on_mode_toggled, MODE_YEAR)

        for widgets in ((self.button_prev, self.title, self.button_show, self.button_next),
                        (self.button_today, modes)):
            part = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            for widget in widgets:
                part.append(widget)
            header.append(part)
        self._update_tooltips()
        return header

    # State
    def set_active(self, active):
        """Say whether this is the view on screen; a hidden one builds nothing."""
        if active == self._showing:
            return
        self._showing = active
        if active:
            self._refilter()
            self.render()
        else:
            self._cancel_render()

    def set_compact(self, compact):
        """Leave the concepts out of the cells, when the window is narrow."""
        if compact == self._compact:
            return
        self._compact = compact
        if self._showing:
            self.render()

    def get_mode(self):
        return self._mode

    def set_mode(self, mode):
        if mode not in (MODE_MONTH, MODE_YEAR):
            return
        button = self.button_month if mode == MODE_MONTH else self.button_year
        if not button.get_active():
            button.set_active(True)  # _on_mode_toggled does the rest
            return
        self._mode = mode
        self._update_tooltips()
        self.render()

    def get_period(self):
        """(year, month) on screen; month is still kept in year mode."""
        return self._year, self._month

    def set_period(self, year, month=None):
        self._year = year
        if month is not None:
            self._month = month
        self._positioned = True
        self.render()

    def step(self, delta):
        """Move one month, or one year in year mode, forward or back."""
        if self._mode == MODE_YEAR:
            self._year += delta
        else:
            self._year, self._month = shift_month(self._year, self._month, delta)
        self._positioned = True
        self.render()

    def go_today(self):
        today = date.today()
        self.set_period(today.year, today.month)

    def get_day_documents(self, key):
        """The ids shown for one YYYYMMDD day."""
        self._recount_if_stale()
        return list(self._days.get(key, []))

    def _saved_mode(self):
        try:
            appconf = self.app.get_config('App')
            mode = appconf.get(MODE_CONFIG_KEY) if appconf is not None else None
        except Exception as error:
            self.log.debug(f"Calendar mode not read: {error}")
            mode = None
        return mode if mode in (MODE_MONTH, MODE_YEAR) else MODE_MONTH

    def _on_mode_toggled(self, button, mode):
        if not button.get_active() or mode == self._mode:
            return
        self._mode = mode
        try:
            appconf = self.app.get_config('App')
            if appconf is not None:
                appconf.set(MODE_CONFIG_KEY, mode)
        except Exception as error:
            self.log.debug(f"Calendar mode not saved: {error}")
        self._update_tooltips()
        self.render()

    def _update_tooltips(self):
        if self._mode == MODE_YEAR:
            self.button_prev.set_tooltip_text(_('Previous year'))
            self.button_next.set_tooltip_text(_('Next year'))
        else:
            self.button_prev.set_tooltip_text(_('Previous month'))
            self.button_next.set_tooltip_text(_('Next month'))

    def _on_filters_changed(self, *_args):
        # A hidden calendar refilters when it is shown, not on every change.
        self._filter_dirty = True
        if self._showing:
            self._refilter()
            self._update_date_label()
        self._stale = True

    def _update_date_label(self):
        query = self._workspace.get_query() if self._workspace is not None else None
        self.date_label.set_visible(query is not None and not (
            query.date_since is None and query.date_until is None))

    def _refilter(self):
        if self._filter is not None and self._filter_dirty:
            self._filter_dirty = False
            shown = self._workspace.get_shown_documents()
            self._ignore_list = shown is not None and shown is self._day_list
            self._filter.changed(Gtk.FilterChange.DIFFERENT)
        self._stale = True

    def _on_items_changed(self, *_args):
        self._stale = True
        if self._showing and self._render_id is None:
            # Never rebuild inside the model's own emission; a burst of
            # changes costs one pass.
            self._render_id = GLib.idle_add(self._render_idle)

    def _cancel_render(self):
        if self._render_id is not None:
            GLib.source_remove(self._render_id)
            self._render_id = None

    def _render_idle(self):
        self._render_id = None
        if self._showing:
            self.render()
        return GLib.SOURCE_REMOVE

    def _recount_if_stale(self):
        if not self._stale:
            return

        self._concepts = {}

        def pairs():
            for position in range(self.model.get_n_items()):
                item = self.model.get_item(position)
                self._concepts[item.id] = (item.subtitle or '').replace('_', ' ')
                yield item.id, item.date

        self._days, self._undated = documents_by_day(pairs())
        self._stale = False
        if not self._positioned:
            newest = newest_month(self._days)
            if newest is not None:
                self._year, self._month = newest
                self._positioned = True

    # Drawing
    def render(self):
        """Rebuild what is on screen from the current counts."""
        self._recount_if_stale()
        self._read_due()
        if self._mode == MODE_YEAR:
            total = count_in_year(self._days, self._year)
            heading = str(self._year)
            content = self._build_year()
        else:
            total = count_in_month(self._days, self._year, self._month)
            heading = f'{_month_name(self._month)} {self._year}'
            content = self._build_month()
        documents = ngettext('{n} document', '{n} documents', total).format(n=total)
        self.title.set_text(heading)
        self._show_content.set_label(documents)
        self.button_show.set_sensitive(total > 0)
        if self._mode == MODE_YEAR:
            tip = _('Show the documents of this year in Details')
        else:
            tip = _('Show the documents of this month in Details')
        self.button_show.set_tooltip_text(tip)
        self.body.set_child(content)
        if self._undated:
            self.undated_label.set_text(ngettext(
                '{n} document without a date is not shown',
                '{n} documents without a date are not shown',
                self._undated).format(n=self._undated))
        self.undated_label.set_visible(self._undated > 0)
        self._update_date_label()

    def _read_due(self):
        """The dates of the projects, and a button for each in this period."""
        self._due = {}
        for project in (
                self._projects.with_deadline() if self._projects is not None else ()):
            text = _('Deadline of {project}').format(project=project.title)
            self._due.setdefault(project.due, []).append((project.key, text))
        prefix = f'{self._year:04d}'
        if self._mode == MODE_MONTH:
            prefix += f'{self._month:02d}'
        shown = [(value, key, text) for value, entries in self._due.items()
                 if value.startswith(prefix) for key, text in entries]
        if shown == self._due_shown:
            return
        self._due_shown = shown
        while (child := self.due_box.get_first_child()) is not None:
            self.due_box.remove(child)
        for value, key, text in shown[:MAX_DUE]:
            when = _day(value).strftime('%x')
            label = Gtk.Label(label=f'{when}: {text}',
                              ellipsize=Pango.EllipsizeMode.END)
            button = Gtk.Button(child=label, tooltip_text=_('Show the project'))
            button.connect('clicked', self._on_due_clicked, key)
            self.due_box.append(button)
        more = len(shown) - MAX_DUE
        if more > 0:
            self.due_box.append(Gtk.Label(label=ngettext(
                'and {count} more', 'and {count} more', more).format(count=more)))
        self.due_box.set_visible(bool(shown))

    def _on_due_clicked(self, _button, key):
        self._projects.show_page(key=key)

    def _build_month(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for margin in ('start', 'end', 'top', 'bottom'):
            getattr(box, f'set_margin_{margin}')(8)
        # A grid of its own, since the rows of the days share one height. Both
        # divide the same width by seven, so the columns line up.
        heads = Gtk.Grid(column_homogeneous=True, column_spacing=4)
        for column, weekday in enumerate(weekday_order()):
            head = Gtk.Label(label=_weekday_name(weekday))
            head.add_css_class('dim-label')
            head.add_css_class('miaz-calendar-weekday')
            heads.attach(head, column, 0, 1, 1)
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True,
                        column_spacing=4, row_spacing=4)
        grid.add_css_class('miaz-calendar-month')
        if not self._compact:
            grid.add_css_class('miaz-calendar-roomy')
        box.append(heads)
        box.append(grid)
        for row, week in enumerate(month_weeks(self._year, self._month)):
            for column, day in enumerate(week):
                if day:
                    cell = self._day_cell(self._year, self._month, day, full=True)
                else:
                    cell = Gtk.Box()
                grid.attach(cell, column, row, 1, 1)
        return box

    def _build_year(self):
        flow = Gtk.FlowBox()
        flow.add_css_class('miaz-calendar-year')
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_homogeneous(True)
        flow.set_min_children_per_line(1)
        flow.set_max_children_per_line(4)
        flow.set_column_spacing(16)
        flow.set_row_spacing(16)
        flow.set_valign(Gtk.Align.START)
        for margin in ('start', 'end', 'top', 'bottom'):
            getattr(flow, f'set_margin_{margin}')(8)
        for month in range(1, 13):
            child = Gtk.FlowBoxChild()
            child.set_focusable(False)
            child.set_child(self._build_mini_month(month))
            flow.append(child)
        return flow

    def _build_mini_month(self, month):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        box.add_css_class('miaz-calendar-mini')
        count = count_in_month(self._days, self._year, month)
        title = Gtk.Button()
        title.add_css_class('flat')
        title.add_css_class('miaz-calendar-mini-title')
        label = Gtk.Label(label=_month_name(month), xalign=0)
        label.add_css_class('heading')
        title.set_child(label)
        title.set_tooltip_text(ngettext(
            '{n} document. Show this month', '{n} documents. Show this month',
            count).format(n=count))
        title.connect('clicked', self._on_month_title_clicked, month)
        title.miaz_month = month
        box.append(title)

        grid = Gtk.Grid()
        grid.set_column_homogeneous(True)
        grid.set_column_spacing(2)
        grid.set_row_spacing(2)
        for column, weekday in enumerate(weekday_order()):
            head = Gtk.Label(label=_weekday_name(weekday)[:2])
            head.add_css_class('dim-label')
            head.add_css_class('miaz-calendar-weekday')
            grid.attach(head, column, 0, 1, 1)
        for row, week in enumerate(month_weeks(self._year, month), start=1):
            for column, day in enumerate(week):
                if day:
                    grid.attach(self._day_cell(self._year, month, day, full=False),
                                column, row, 1, 1)
        box.append(grid)
        return box

    def _day_cell(self, year, month, day, full):
        """One day: its number, a count badge, and in month mode the first concepts."""
        key = day_key(year, month, day)
        ids = self._days.get(key, [])
        button = Gtk.Button()
        button.miaz_day = key
        button.add_css_class('flat')
        button.add_css_class('miaz-calendar-day')
        if is_today(year, month, day):
            button.add_css_class('miaz-calendar-today')
        if ids:
            button.add_css_class('miaz-calendar-busy')
        due = self._due.get(key, [])
        if due:
            button.add_css_class('miaz-calendar-due')

        number = Gtk.Label(label=str(day), xalign=0)
        number.add_css_class('miaz-calendar-num')
        badge = Gtk.Label(label=str(len(ids)))
        badge.add_css_class('miaz-calendar-badge')
        badge.set_visible(bool(ids))
        badge.set_valign(Gtk.Align.START)
        button.miaz_badge = badge

        the_day = date(year, month, day)
        concepts = [c for c in (self._concepts.get(i) for i in ids) if c]
        if full:
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            # On a phone the count goes under the number: side by side they
            # made the seven columns wider than the window.
            top = Adw.WrapBox(child_spacing=4, line_spacing=2,
                              justify=Adw.JustifyMode.SPREAD, justify_last_line=True)
            top.append(number)
            if due:
                mark = Gtk.Image.new_from_icon_name('io.github.t00m.MiAZ-project-symbolic')
                mark.add_css_class('warning')
                top.append(mark)
            top.append(badge)
            content.append(top)
            for concept in concepts[:0 if self._compact else MAX_CONCEPTS]:
                # Cut, and asking for next to nothing: a long concept must not
                # widen the seven columns.
                line = Gtk.Label(label=concept, xalign=0, max_width_chars=1,
                                 ellipsize=Pango.EllipsizeMode.END)
                line.add_css_class('miaz-calendar-concept')
                content.append(line)
        else:
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            number.set_xalign(0.5)
            badge.set_halign(Gtk.Align.CENTER)
            content.append(number)
            content.append(badge)
        button.set_child(content)

        when = the_day.strftime('%x')
        if ids:
            when = ngettext('{day}: {n} document', '{day}: {n} documents',
                            len(ids)).format(day=when, n=len(ids))
            button.connect('clicked', self._on_day_clicked, key)
        elif due:
            button.connect('clicked', self._on_due_clicked, due[0][0])
        listed = concepts[:MAX_TIP_CONCEPTS]
        if len(concepts) > len(listed):
            listed.append('…')
        button.set_tooltip_text('\n'.join([when, *listed, *(text for _key, text in due)]))
        return button

    def _on_day_clicked(self, _button, key):
        self.show_day(key)

    def show_day(self, key):
        """Show the documents of one day in Details, as a removable list."""
        ids = self._days.get(key, [])
        workspace = self.app.get_widget('workspace')
        if not ids or workspace is None:
            return
        when = _day(key).strftime('%x')
        self._show_list(workspace, ids, _('Day {day}').format(day=when))

    def show_period(self):
        """Show the documents of the month, or the year, on screen in Details."""
        workspace = self.app.get_widget('workspace')
        if workspace is None:
            return
        self._recount_if_stale()
        if self._mode == MODE_YEAR:
            ids = ids_in_period(self._days, self._year)
            label = str(self._year)
        else:
            ids = ids_in_period(self._days, self._year, self._month)
            label = f'{_month_name(self._month)} {self._year}'
        if ids:
            self._show_list(workspace, ids, label)

    def _show_list(self, workspace, ids, label):
        workspace.show_documents(ids, label=label)
        # The object, not its contents: a list set later from elsewhere is a
        # new object even when it holds the same documents.
        self._day_list = workspace.get_shown_documents()

    def _on_month_title_clicked(self, _button, month):
        self._month = month
        self.set_mode(MODE_MONTH)

    @classmethod
    def _install_css(cls):
        if cls._css_installed:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        css = (
            ".miaz-calendar-month .miaz-calendar-day {"
            " min-height: 56px; min-width: 0; padding: 4px 6px;"
            " border-radius: 6px;"
            " box-shadow: inset 0 0 0 1px alpha(currentColor, 0.12); }"
            # One height for every month, with concepts or without.
            ".miaz-calendar-roomy .miaz-calendar-day { min-height: 72px; }"
            ".miaz-calendar-concept { font-size: 0.8em; font-weight: normal; }"
            ".miaz-calendar-mini .miaz-calendar-day {"
            " min-height: 0; min-width: 0; padding: 1px 2px; border-radius: 4px; }"
            ".miaz-calendar-busy { background-color: alpha(@accent_bg_color, 0.10); }"
            ".miaz-calendar-today .miaz-calendar-num {"
            " color: @accent_color; font-weight: bold; }"
            ".miaz-calendar-month .miaz-calendar-today {"
            " box-shadow: inset 0 0 0 2px @accent_color; }"
            ".miaz-calendar-mini .miaz-calendar-today {"
            " box-shadow: inset 0 0 0 1px @accent_color; }"
            ".miaz-calendar-mini .miaz-calendar-due .miaz-calendar-num {"
            " border-bottom: 2px solid @warning_color; }"
            ".miaz-calendar-month .miaz-calendar-num { font-size: 1.15em; }"
            ".miaz-calendar-weekday { font-size: 0.8em; }"
            ".miaz-calendar-badge {"
            " background-color: @accent_bg_color; color: @accent_fg_color;"
            " border-radius: 999px; padding: 0 6px; min-width: 10px;"
            " font-size: 0.8em; font-weight: bold; }"
            ".miaz-calendar-mini .miaz-calendar-badge {"
            " font-size: 0.65em; padding: 0 4px; }"
            ".miaz-calendar-mini .miaz-calendar-num { font-size: 0.85em; }"
        )
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode('utf-8'))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        cls._css_installed = True
