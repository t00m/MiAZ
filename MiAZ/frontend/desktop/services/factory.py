# File: factory.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Custom widgets widely used

import os
from gettext import gettext as _

from gi.repository import Gio
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.log import MiAZLog
from MiAZ.frontend.desktop.services.shortcuts import GLOBAL as SHORTCUT_GLOBAL
from MiAZ.frontend.desktop.widgets.button import MiAZPopoverButton


def get_children(obj: Gtk.Widget) -> list[Gtk.Widget]:
    """
    Get list of widget's children
    """

    children: list[Gtk.Widget] = []
    child: Gtk.Widget = obj.get_first_child()
    while child:
        children.append(child)
        child = child.get_next_sibling()
    return children

from typing import Callable

# App config key holding the folder the user last chose in a file chooser.
# App scope, not per repository: it is about where the user keeps files
# outside MiAZ, which does not change with the repository on screen.
LAST_DIRECTORY_KEY = 'last-directory'


def default_directory() -> str:
    """Where a file chooser opens when the user has not chosen a folder yet.

    The Downloads folder, or the home folder when the desktop defines none.
    """
    for path in (GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD),
                 GLib.get_home_dir()):
        if path and os.path.isdir(path):
            return path
    return GLib.get_home_dir()


def chosen_directory(path: str) -> str:
    """The folder to remember for a chosen path: itself, or the folder holding it."""
    if not path:
        return ''
    if os.path.isdir(path):
        return path
    return os.path.dirname(path)


class MiAZBox(Gtk.Box):
    def __init__(self, children: list[Gtk.Widget], **kwargs) -> None:
        super().__init__(**kwargs)
        for child in children:
            self.append(child)

    @property
    def children(self) -> list[Gtk.Widget]:
        return get_children(self)

    def for_each(self, func: Callable) -> None:
        """Call func for each child. Child passed as first argument"""

        for child in self.children:
            func(child)


def calendar_select_date(calendar, year: int, month: int, day: int) -> None:
    """Move a Gtk.Calendar to a date, without the deprecated select_day().

    Gtk.Calendar.select_day() takes a GLib.DateTime and is deprecated since GTK
    4.10, so it warns on every keystroke in the rename date field. The setters
    that replace it count months from 0, while every other date API in this
    project counts from 1, so the conversion lives here and nowhere else.

    The day goes to 1 before anything else, because each setter builds a date
    from the two fields it is not changing and refuses one that does not exist.
    Moving a calendar sitting on August 31 to February asked for February 31:
    GTK logged 'gtk_calendar_set_month: assertion date != NULL failed' and kept
    August, so asking for 2026-02-15 left the calendar on 2026-08-15. Day 1
    exists in every month of every year, so no intermediate can be invalid.
    """
    calendar.set_day(1)
    calendar.set_year(year)
    calendar.set_month(month - 1)
    calendar.set_day(day)


class MiAZFactory:
    def __init__(self, app):
        self.app = app
        self.log = MiAZLog('MiAZ.Factory')
        self.icons = self.app.get_service('icons')

    def last_directory(self) -> str:
        """The folder a file chooser opens in: the one chosen last, else Downloads."""
        appconf = self.app.get_config('App')
        saved = appconf.get(LAST_DIRECTORY_KEY) if appconf is not None else None
        if isinstance(saved, str) and os.path.isdir(saved):
            return saved
        return default_directory()

    def remember_directory(self, path) -> None:
        """Remember where the user just chose a file or folder.

        `path` is a path or a Gio.File, a file or a folder; for a file its
        folder is remembered. Call it from the chooser's response handler, once
        the choice is known.
        """
        if isinstance(path, Gio.File):
            path = path.get_path()
        folder = chosen_directory(path or '')
        if not folder:
            return
        appconf = self.app.get_config('App')
        if appconf is not None and appconf.get(LAST_DIRECTORY_KEY) != folder:
            appconf.set(LAST_DIRECTORY_KEY, folder)

    def get_children(self, obj: Gtk.Widget) -> list[Gtk.Widget]:
        """
        Get list of widget's children
        """

        children: list[Gtk.Widget] = []
        child: Gtk.Widget = obj.get_first_child()
        while child:
            children.append(child)
            child = child.get_next_sibling()
        return children

    def create_filechooser_for_directories(self, callback, dirpath: str = '', parent: Gtk.Widget = None) -> Gtk.FileDialog:
        """
        Create a new FileDialog for selecting directories
        """
        # FIXME: Integrate this widget in service dialogs
        # Set default values
        if not dirpath or not os.path.isdir(dirpath):
            dirpath = self.last_directory()
        initial_folder = Gio.File.new_for_path(dirpath)
        if parent is None:
            parent = self.app.get_widget('window')

        # Create dialog
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Select folder'))
        dialog.set_initial_folder(initial_folder)

        # If the filter is enabled, only directories are shown.
        # The user might want to see files too, though.
        # ~ dialog_filter = Gtk.FileFilter()
        # ~ dialog_filter.set_name("Folders")
        # ~ dialog_filter.add_mime_type("inode/directory")  # Accept only directories
        # ~ dialog.set_default_filter(dialog_filter)
        dialog.select_folder(parent, None, callback)
        return dialog

    def create_filechooser_for_saving(self, callback, initial_name: str,
                                      dirpath: str = '', parent: Gtk.Widget = None) -> Gtk.FileDialog:
        """Ask where to save a new file. The callback finishes it with save_finish."""
        if not dirpath or not os.path.isdir(dirpath):
            dirpath = self.last_directory()
        if parent is None:
            parent = self.app.get_widget('window')
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Save as'))
        dialog.set_initial_folder(Gio.File.new_for_path(dirpath))
        dialog.set_initial_name(initial_name)
        dialog.set_modal(True)
        dialog.save(parent, None, callback)
        return dialog

    def create_filechooser_for_files(self, callback, dirpath: str = '', parent: Gtk.Widget = None) -> Gtk.FileDialog:
        """
        Create a new FileDialog for selecting multiple files
        """
        # FIXME: Integrate this widget in service dialogs
        # Set default values
        if not dirpath or not os.path.isdir(dirpath):
            dirpath = self.last_directory()
        initial_folder = Gio.File.new_for_path(dirpath)
        if parent is None:
            parent = self.app.get_widget('window')

        # Create dialog
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Select documents'))
        dialog.set_initial_folder(initial_folder)
        dialog_filter = Gtk.FileFilter()
        dialog_filter.set_name("Documents")
        dialog_filter.add_pattern("*.*")
        dialog.set_default_filter(dialog_filter)
        dialog.set_modal(True)
        dialog.open_multiple(parent, None, callback)
        return dialog

    def create_filechooser_for_plugins(self, callback, initial_folder: str = '', parent: Gtk.Widget = None) -> Gtk.FileDialog:
        # FIXME: Integrate this widget in service dialogs
        """
        Create a new FileDialog for selecting multiple files
        """
        # Set default values
        if len(initial_folder) == 0:
            dirpath = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD)
            initial_folder = Gio.File.new_for_path(dirpath)
        # ~ if parent is None:
            # ~ parent = self.app.get_widget('window')

        # Create dialog
        dialog = Gtk.FileDialog.new()
        dialog.set_title(_('Select documents'))
        dialog.set_initial_folder(initial_folder)
        dialog_filter = Gtk.FileFilter()
        dialog_filter.set_name("MiAZ plugins")
        dialog_filter.add_pattern("*.zip")
        dialog.set_default_filter(dialog_filter)
        dialog.set_modal(True)
        dialog.open(None, None, callback)
        return dialog


    def create_actionrow(self, title:str = '', subtitle:str = '', prefix: Gtk.Widget = None, suffix: Gtk.Widget = None):
        box = Gtk.CenterBox(orientation=Gtk.Orientation.HORIZONTAL)
        box.set_hexpand(True)
        box.set_vexpand(True)
        row = Gtk.ListBoxRow.new()
        row.set_child(box)
        hprefix = self.create_box_horizontal(hexpand=False)
        hsuffix = self.create_box_horizontal(hexpand=False)
        box.set_start_widget(hprefix)
        box.set_end_widget(hsuffix)

        hbox = self.create_box_horizontal(hexpand=True)

        vbox = self.create_box_vertical(hexpand=True, vexpand=False)
        if len(title) > 0:
            lblTitle = Gtk.Label()
            lblTitle.set_text(title)
            # Theme-correct emphasis instead of <b> markup.
            lblTitle.add_css_class('heading')
            lblTitle.set_xalign(0.0)
            vbox.append(lblTitle)

        if len(subtitle) > 0:
            lblSubtitle = Gtk.Label()
            lblSubtitle.set_text(subtitle)
            # Theme-correct small dim text instead of <small> markup.
            lblSubtitle.add_css_class('caption')
            lblSubtitle.add_css_class('dim-label')
            lblSubtitle.set_xalign(0.0)
            vbox.append(lblSubtitle)

        hbox.append(vbox)

        if prefix is not None:
            hprefix.append(prefix)
        hprefix.append(hbox)

        if suffix is not None:
            hsuffix.append(suffix)

        return row

    def create_box_filter(self, title, widget: Gtk.Widget, size_group: Gtk.SizeGroup = None) -> Gtk.Box:
        box = Gtk.Box.new(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        lblTitle = self.create_label(title)
        lblTitle.add_css_class('caption')
        lblTitle.set_xalign(0.0)
        lblTitle.set_valign(Gtk.Align.CENTER)
        if size_group is not None:
            size_group.add_widget(lblTitle)
        widget.set_hexpand(True)
        box.append(lblTitle)
        box.append(widget)
        return box

    def create_box_horizontal(self, margin:int = 3, spacing:int = 3, hexpand: bool = False, vexpand: bool = False):
        box = Gtk.Box.new(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)
        box.set_margin_top(margin=margin)
        box.set_margin_end(margin=margin)
        box.set_margin_bottom(margin=margin)
        box.set_margin_start(margin=margin)
        box.set_hexpand(hexpand)
        box.set_vexpand(vexpand)
        return box

    def create_box_vertical(self, margin:int = 3, spacing:int = 3, hexpand: bool = False, vexpand: bool = False):
        box = Gtk.Box.new(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
        box.set_margin_top(margin=margin)
        box.set_margin_end(margin=margin)
        box.set_margin_bottom(margin=margin)
        box.set_margin_start(margin=margin)
        box.set_hexpand(hexpand)
        box.set_vexpand(vexpand)
        return box

    def create_button_content(self, icon_name='', title='', callback=None, size=16, data=None):
        hbox = self.create_box_horizontal(spacing=0, margin=0, hexpand=False, vexpand=False)
        if len(icon_name.strip()) > 0:
            icon = self.icons.get_image_by_name(icon_name, size=size)
            icon.set_pixel_size(size)
            icon.set_valign(Gtk.Align.CENTER)
            hbox.append(icon)

        if len(title) > 0:
            label = Gtk.Label()
            label.set_markup(title)
            label.set_valign(Gtk.Align.CENTER)
            hbox.append(label)

        return hbox

    def create_button(self, icon_name='', title='', tooltip='', callback=None, size=16, css_classes=None, data=None, reverse=False):
        if css_classes is None:
            css_classes = []
        button = Gtk.Button(css_classes=css_classes)
        hbox = self.create_box_horizontal(spacing=6, margin=0)
        if len(icon_name.strip()) > 0:
            icon = self.icons.get_image_by_name(icon_name)
            icon.set_pixel_size(size)
            icon.set_valign(Gtk.Align.CENTER)
            if reverse:
                hbox.prepend(icon)
            else:
                hbox.append(icon)

        if len(title) > 0:
            label = Gtk.Label()
            label.set_markup(title)
            label.set_valign(Gtk.Align.CENTER)
            if reverse:
                hbox.prepend(label)
            else:
                hbox.append(label)

        if len(tooltip) > 0:
            button.set_tooltip_markup(tooltip)

        button.set_child(hbox)

        if callback is not None:
            button.connect('clicked', callback, data)

        return button

    def create_button_toggle(self, icon_name: str = '', title: str = '', tooltip: str = '', callback=None, css_classes=None, data=None) -> Gtk.ToggleButton:
        if css_classes is None:
            css_classes = []
        button = Gtk.ToggleButton(css_classes=css_classes)
        hbox = self.create_box_horizontal(spacing=0, margin=0)
        if len(icon_name.strip()) == 0:
            icon = Gtk.Image()
        else:
            icon = self.icons.get_image_by_name(icon_name)

        label = Gtk.Label()
        if len(title) > 0:
            label.set_markup(title)

        if len(tooltip) > 0:
            button.set_tooltip_markup(tooltip)

        hbox.append(icon)
        hbox.append(label)
        button.set_child(hbox)
        button.set_valign(Gtk.Align.CENTER)
        button.set_has_frame(False)
        if callback is not None:
            button.connect('toggled', callback, data)
        return button

    def create_button_switch(self, title: str = '', active: bool = False, callback=None) -> Gtk.CheckButton:
        button = Gtk.Switch()
        button.set_active(active)
        if callback is not None:
            button.connect('notify::active', callback)
        return button

    def create_button_check(self, title: str = '', active: bool = False, callback=None) -> Gtk.CheckButton:
        button = Gtk.CheckButton()
        button.set_active(active)
        if callback is not None:
            button.connect('toggled', callback)
        return button

    def create_button_menu(self, icon_name: str = '', title:str = '', css_classes: list = None, menu: Gio.Menu = None)-> Gtk.MenuButton:
        if css_classes is None:
            css_classes = []
        child=self.create_button_content(icon_name=icon_name, title=title)
        button = Gtk.MenuButton()
        button.set_child(child)
        popover = Gtk.PopoverMenu.new_from_model(menu)
        button.set_popover(popover=popover)
        button.set_sensitive(True)
        return button

    def create_button_popover(self, icon_name: str = '', title: str = '', css_classes=None, widgets=None) -> Gtk.MenuButton:
        return MiAZPopoverButton(self.app, icon_name=icon_name, title=title, css_classes=css_classes, widgets=widgets)

    def create_dropdown_generic(self, item_type, ellipsize=True, enable_search=True):
        def _get_search_entry_widget(dropdown):
            popover = dropdown.get_last_child()
            box = popover.get_child()
            box2 = box.get_first_child()
            search_entry = box2.get_first_child() # Gtk.SearchEntry
            return search_entry

        def _on_factory_setup(factory, list_item, ellipsize):
            box = Gtk.Box(spacing=2, orientation=Gtk.Orientation.VERTICAL)
            label = Gtk.Label(xalign=0)
            sublabel = Gtk.Label(xalign=0)
            sublabel.add_css_class('dim-label')
            sublabel.add_css_class('caption')
            if ellipsize:
                label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
                sublabel.set_property('ellipsize', Pango.EllipsizeMode.END)
            box.append(label)
            box.append(sublabel)
            list_item.set_child(box)

        def _on_factory_bind(factory, list_item):
            box = list_item.get_child()
            label = box.get_first_child()
            sublabel = box.get_last_child()
            item = list_item.get_item()
            label.set_text(item.title)
            # Optional subtitle: only item types with a description (e.g.
            # Repository) show it; others get an empty, hidden second line.
            desc = getattr(item, 'description', '')
            sublabel.set_text(desc or '')
            sublabel.set_visible(bool(desc))

        def _clear_dropdown(button, dropdown):
            # ~ model = dropdown.get_model()
            dropdown.set_selected(0)

        # Set up the factory
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", _on_factory_setup, ellipsize)
        factory.connect("bind", _on_factory_bind)

        # Create the model
        model = Gio.ListStore(item_type=item_type)
        sort_model  = Gtk.SortListModel(model=model) # FIXME: Gtk.Sorter?
        filter_model = Gtk.FilterListModel(model=sort_model)

        # Create dropdown. The factory is assigned *after* the search
        # expression on purpose (see below), so it is not passed here.
        dropdown = Gtk.DropDown(model=filter_model, hexpand=True)
        dropdown.set_show_arrow(True)

        # Enable search using GTK's built-in DropDown search.
        expression = Gtk.ClosureExpression.new(
            GObject.TYPE_STRING,
            lambda item: f'{item.id} {item.title}',
            None)
        dropdown.set_expression(expression)
        dropdown.set_enable_search(enable_search)
        dropdown.set_search_match_mode(Gtk.StringFilterMatchMode.SUBSTRING)
        dropdown.set_factory(factory)
        search_entry = _get_search_entry_widget(dropdown)

        image = search_entry.get_first_child()
        text_widget = image.get_next_sibling()
        text_widget.set_placeholder_text(_('Type %s') % item_type.__title__)

        return dropdown

    def create_dropdown(self, item_type):
        def _on_factory_setup(factory, list_item):
            box = Gtk.Box(spacing=6, orientation=Gtk.Orientation.HORIZONTAL)
            label = Gtk.Label()
            label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
            box.append(label)
            list_item.set_child(box)

        def _on_factory_bind(factory, list_item):
            box = list_item.get_child()
            label = box.get_last_child()
            item = list_item.get_item()
            label.set_text(item.title)

        # Set up the factory
        factory = Gtk.SignalListItemFactory()
        factory.connect("setup", _on_factory_setup)
        factory.connect("bind", _on_factory_bind)

        # Create the model
        model = Gio.ListStore(item_type=item_type)
        sort_model  = Gtk.SortListModel(model=model) # FIXME: Gtk.Sorter?
        filter_model = Gtk.FilterListModel(model=sort_model)

        # Create dropdown
        dropdown = Gtk.DropDown(model=filter_model, factory=factory, hexpand=True)
        dropdown.set_show_arrow(True)

        return dropdown

    def create_frame(self, title:str = None, margin: int = 3, hexpand: bool = False, vexpand: bool = False) -> Gtk.Frame:
        frame = Gtk.Frame()
        frame.set_margin_top(margin)
        frame.set_margin_end(margin)
        frame.set_margin_bottom(margin)
        frame.set_margin_start(margin)
        frame.set_hexpand(hexpand)
        frame.set_vexpand(vexpand)
        if title is not None:
            label = self.create_label(title)
            frame.set_label_widget(label)
            frame.set_label_align(0.5)
        return frame

    def create_label(self, text: str = None) -> Gtk.Label:
        label = Gtk.Label()
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
        if text is not None:
            label.set_markup(text)
        return label

    def _shortcuts(self):
        """The shortcut registry, or None when nothing installed one.

        The console frontend has no registry, and neither do the tests that
        build a factory against a stub application. Both get the behaviour
        this factory had before the registry existed.
        """
        getter = getattr(self.app, 'get_service', None)
        return None if getter is None else getter('shortcuts')

    def _granted(self, name, shortcuts, owner, label):
        """The accelerators the registry allowed this action to keep.

        Anything it refused is dropped here rather than passed to GTK. The
        menu item is built either way: losing a key must not lose the command.
        """
        registry = self._shortcuts()
        if registry is None:
            return list(shortcuts)
        granted = []
        for accelerator in shortcuts:
            if not registry.register(owner, name, accelerator, label=label):
                continue
            # register() treats a same-owner same-action reclaim as
            # idempotent and returns True regardless of scope. A LIST scoped
            # action must never reach set_accels_for_action: that would put a
            # bare key back on the window, which is exactly what scoping
            # exists to prevent.
            if registry.scope_of(accelerator) != SHORTCUT_GLOBAL:
                continue
            granted.append(accelerator)
        return granted

    def create_menu_action(self, name, callback, shortcuts=None, owner='core'):
        action = Gio.SimpleAction.new(name, None)
        action.connect('activate', callback)
        self.app.add_action(action)
        if shortcuts:
            granted = self._granted(name, shortcuts, owner, name)
            if granted:
                self.app.set_accels_for_action(f'app.{name}', granted)

    def create_menuitem(self, name, label, callback, data=None,
                        shortcuts=None, owner='core'):
        menuitem = Gio.MenuItem.new()
        menuitem.set_label(label=label)
        action = Gio.SimpleAction.new(name, None)
        if callback is not None:
            action.connect('activate', callback, data)
            action.set_enabled(True)
            self.app.add_action(action)
            menuitem.set_detailed_action(detailed_action=f'app.{name}')
            if shortcuts:
                granted = self._granted(name, shortcuts, owner, label)
                if granted:
                    self.app.set_accels_for_action(f'app.{name}', granted)
        return menuitem

    def create_notebook_label(self, icon_name: str, title: str) -> Gtk.Widget:
        hbox = self.create_box_horizontal()
        icon = self.icons.get_image_by_name(icon_name)
        label = Gtk.Label()
        label.set_text(title)
        label.add_css_class('heading')
        hbox.append(icon)
        hbox.append(label)
        return hbox

    def create_scrolledwindow(self):
        scrwin = Gtk.ScrolledWindow()
        scrwin.set_hexpand(True)
        scrwin.set_vexpand(True)
        return scrwin

    def create_view(self, customview: Gtk.Widget, title=''):
        box = self.create_box_vertical(spacing=6, vexpand=True, hexpand=True)
        view = customview(self.app)
        view.add_css_class('monospace')
        view.add_css_class('caption')
        view.set_hexpand(True)
        view.set_vexpand(True)
        box.append(view)
        if len(title) > 0:
            label = self.create_label(title)
            box.append(label)
        return box, view

    def create_switch_button(self, icon_name, title, callback=None, data=None):
        button = Gtk.Switch()
        if callback is not None:
            button.connect('notify::active', callback, data)
        return button

    def noop(self, *args):
        self.log.debug(args)
