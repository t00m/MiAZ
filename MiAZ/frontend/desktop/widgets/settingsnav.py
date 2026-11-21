# File: settingsnav.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: One sidebar for every page of the Repository settings window

from gi.repository import Gtk

from MiAZ.backend.log import MiAZLog
from MiAZ.frontend.desktop.widgets.sidebarstack import SIDEBAR_WIDTH


class MiAZSettingsNavigator(Gtk.Box):
    """One list on the left for every page, in sections; the page on the right.

    The Repository settings window used to have three tabs, and two of them
    had a list of their own inside: two levels to find one setting. The tabs
    are gone. Each former tab is now a "section" here (a widget in the stack),
    and its pages are rows of this one list, in the order the window's layout
    gives, under the headers it gives. The sections own their pages (MiAZMetadataPage,
    MiAZRepoSettingsPage are still the widgets that build them, their own lists
    hidden), so plugin code that adds a vocabulary or a settings group keeps
    working, and this list follows them through connect_pages_changed.

    It keeps the slice of the Gtk.Notebook API callers used on the old tabs
    (get_n_pages, get_nth_page, set_current_page, get_current_page), with one
    "page" per section, so show_repository_settings(page=...) still lands on
    the right part of the window.
    """
    __gtype_name__ = 'MiAZSettingsNavigator'

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self.app = app
        self.log = MiAZLog('MiAZ.SettingsNavigator')
        # [(key, widget, pages)]: pages is the MiAZSidebarStack whose pages the
        # rows open, or None for a widget that is one page.
        self._sections = []
        self._current = 0

        self.listbox = Gtk.ListBox()
        self.listbox.add_css_class('navigation-sidebar')
        self.listbox.set_header_func(self._header_func)
        self.listbox.connect('row-selected', self._on_row_selected)
        sidebar = Gtk.ScrolledWindow()
        sidebar.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sidebar.set_child(self.listbox)
        sidebar.set_size_request(SIDEBAR_WIDTH + 20, -1)

        self.stack = Gtk.Stack()
        self.stack.set_hexpand(True)
        self.stack.set_vexpand(True)

        self.append(sidebar)
        self.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.append(self.stack)

    # Building

    def add_section(self, key, widget, pages=None):
        """Add one part of the window: a widget, and the pages it holds.

        `pages` is the MiAZSidebarStack inside `widget` whose pages the rows
        open; its own list is hidden and this one follows its changes. The
        rows themselves come from set_layout, so their order is the window's
        choice, not the order the widgets were built in.
        """
        self.stack.add_named(widget, key)
        self._sections.append((key, widget, pages))
        if pages is not None:
            pages.set_sidebar_visible(False)
            pages.connect_pages_changed(lambda *_a: self._rebuild())
            # A caller that asks the section for one of its pages directly
            # (MiAZPeriodicity's "Manage periodicity" does) moves this list too.
            pages.connect_page_shown(
                lambda _pages, name, key=key: self._follow(key, name))

    def set_layout(self, layout):
        """`layout()` returns the rows: [(header, section key, page, title, icon)].

        Called again whenever a section's pages change, so a plugin that adds
        a vocabulary or a settings page gets its row.
        """
        self._layout = layout
        self._rebuild()

    def _rebuild(self):
        """Redraw the list from the layout, keeping the selected row."""
        layout = getattr(self, '_layout', None)
        if layout is None:
            return
        selected = self.listbox.get_selected_row()
        keep = (getattr(selected, 'section', None), getattr(selected, 'page', None))
        while True:
            row = self.listbox.get_row_at_index(0)
            if row is None:
                break
            self.listbox.remove(row)
        restore = None
        for header, key, page, title, icon in layout():
            row = self._make_row(title, icon)
            row.section = key
            row.section_title = header
            row.page = page
            self.listbox.append(row)
            if (key, page) == keep:
                restore = row
        if restore is None:
            restore = self.listbox.get_row_at_index(0)
        if restore is not None:
            self.listbox.select_row(restore)

    @staticmethod
    def _make_row(title, icon_name):
        row = Gtk.ListBoxRow()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        box.set_margin_start(6)
        box.set_margin_end(6)
        if icon_name:
            icon = Gtk.Image.new_from_icon_name(icon_name)
            icon.set_pixel_size(16)
            box.append(icon)
        box.append(Gtk.Label(label=title, xalign=0))
        row.set_child(box)
        row.row_title = title
        return row

    @staticmethod
    def _header_func(row, before):
        """A small caption above the first row of each titled section."""
        if before is not None and before.section_title == row.section_title:
            row.set_header(None)
            return
        if not row.section_title:
            row.set_header(None)
            return
        label = Gtk.Label(label=row.section_title, xalign=0)
        label.add_css_class('caption-heading')
        label.add_css_class('dim-label')
        label.set_margin_top(12)
        label.set_margin_start(12)
        label.set_margin_bottom(4)
        row.set_header(label)

    # Choosing

    def _on_row_selected(self, _listbox, row):
        if row is None:
            return
        for index, (key, widget, pages) in enumerate(self._sections):
            if key != row.section:
                continue
            self._current = index
            self.stack.set_visible_child_name(key)
            if pages is not None and row.page is not None:
                pages.show_page(row.page)
            return

    def _follow(self, section, page):
        """Select the row of a page shown from inside its section."""
        selected = self.listbox.get_selected_row()
        if selected is not None and (selected.section, selected.page) == (section, page):
            return
        self.show(section, page)

    def _rows(self):
        """The rows, without the section captions the list also holds."""
        index = 0
        while True:
            row = self.listbox.get_row_at_index(index)
            if row is None:
                return
            yield row
            index += 1

    def show(self, section, page=None):
        """Select the row of `page` in `section`, or the section's first row."""
        for row in self._rows():
            if row.section == section and (page is None or row.page == page):
                self.listbox.select_row(row)
                return True
        return False

    def get_row_titles(self) -> list:
        return [row.row_title for row in self._rows()]

    # The part of the Gtk.Notebook API the old tabs were driven through

    def get_n_pages(self) -> int:
        return len(self._sections)

    def get_nth_page(self, number):
        return self._sections[number][1]

    def get_current_page(self) -> int:
        return self._current

    def set_current_page(self, number):
        self.show(self._sections[number][0])
