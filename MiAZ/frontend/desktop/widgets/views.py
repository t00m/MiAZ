# File: views.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Different views based on ColumnView widget

import os
from gettext import gettext as _

from gi.repository import Gdk
from gi.repository import GLib
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.icons import filetype_family
from MiAZ.backend.log import MiAZLog
from MiAZ.frontend.desktop.widgets.contextclick import select_under_pointer
from MiAZ.frontend.desktop.widgets.columnview import MiAZColumnView
from MiAZ.frontend.desktop.widgets.columnview import MiAZColumnViewSelector
from MiAZ.frontend.desktop.widgets.columnview import ColIcon, ColLabel, ColCheck
from MiAZ.frontend.desktop.widgets import iconstyle
from MiAZ.backend.models import MiAZItem, Country, Group, Person, Purpose, File, Repository, Plugin, Concept



# What the warning sign on a document to review means, and what to do about it.
REVIEW_TOOLTIP = _('{concept}\nNeeds review: a field holds a value this repository '
                   'does not know. Rename the document to pick another value, or '
                   'add the value in Repository settings.')

class MiAZColumnViewWorkspace(MiAZColumnView):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewWorkspace'

    def __init__(self, app):
        super().__init__(app, item_type=MiAZItem)
        self.log = MiAZLog('MiAZColumnViewWorkspace')
        self.srvicm = self.app.get_service('icons')
        self.factory_subtitle = Gtk.SignalListItemFactory()
        self.factory_subtitle.connect("setup", self._on_factory_setup_subtitle)
        self.factory_subtitle.connect("bind", self._on_factory_bind_subtitle)
        self.factory_active = Gtk.SignalListItemFactory()
        self.factory_active.connect("setup", self._on_factory_setup_active)
        self.factory_active.connect("bind", self._on_factory_bind_active)
        # ~ self.factory_icon = Gtk.SignalListItemFactory()
        # ~ self.factory_icon.connect("setup", self._on_factory_setup_icon)
        # ~ self.factory_icon.connect("bind", self._on_factory_bind_icon)
        self.factory_duplicate = Gtk.SignalListItemFactory()
        self.factory_duplicate.connect("setup", self._on_factory_setup_duplicate)
        self.factory_duplicate.connect("bind", self._on_factory_bind_duplicate)
        self.factory_icon_type = Gtk.SignalListItemFactory()
        self.factory_icon_type.connect("setup", self._on_factory_setup_icon_type)
        self.factory_icon_type.connect("bind", self._on_factory_bind_icon_type)
        self.factory_group = Gtk.SignalListItemFactory()
        self.factory_group.connect("setup", self._on_factory_setup_group)
        self.factory_group.connect("bind", self._on_factory_bind_group)
        self.factory_sentby = Gtk.SignalListItemFactory()
        self.factory_sentby.connect("setup", self._on_factory_setup_sentby)
        self.factory_sentby.connect("bind", self._on_factory_bind_sentby)
        self.factory_purpose = Gtk.SignalListItemFactory()
        self.factory_purpose.connect("setup", self._on_factory_setup_purpose)
        self.factory_purpose.connect("bind", self._on_factory_bind_purpose)
        self.factory_sentto = Gtk.SignalListItemFactory()
        self.factory_sentto.connect("setup", self._on_factory_setup_sentto)
        self.factory_sentto.connect("bind", self._on_factory_bind_sentto)
        self.factory_date = Gtk.SignalListItemFactory()
        self.factory_date.connect("setup", self._on_factory_setup_date)
        self.factory_date.connect("bind", self._on_factory_bind_date)
        self.factory_flag = Gtk.SignalListItemFactory()
        self.factory_flag.connect("setup", self._on_factory_setup_flag)
        self.factory_flag.connect("bind", self._on_factory_bind_flag)
        self.factory_country = Gtk.SignalListItemFactory()
        self.factory_country.connect("setup", self._on_factory_setup_country)
        self.factory_country.connect("bind", self._on_factory_bind_country)
        self.factory_extension = Gtk.SignalListItemFactory()
        self.factory_extension.connect("setup", self._on_factory_setup_extension)
        self.factory_extension.connect("bind", self._on_factory_bind_extension)

        # Setup columnview columns
        self.column_subtitle = Gtk.ColumnViewColumn.new(_('Concept'), self.factory_subtitle)
        self.column_active = Gtk.ColumnViewColumn.new(_('Active'), self.factory_active)
        # ~ self.column_icon = Gtk.ColumnViewColumn.new("Icon", self.factory_icon)
        self.column_icon_type = Gtk.ColumnViewColumn.new(_('Type'), self.factory_icon_type)
        self.column_group = Gtk.ColumnViewColumn.new(_('Group'), self.factory_group)
        self.column_sentby = Gtk.ColumnViewColumn.new(_('Sent by'), self.factory_sentby)
        self.column_sentto = Gtk.ColumnViewColumn.new(_('Sent to'), self.factory_sentto)
        self.column_purpose = Gtk.ColumnViewColumn.new(_('Purpose'), self.factory_purpose)
        self.column_date = Gtk.ColumnViewColumn.new(_('Date'), self.factory_date)
        self.column_flag = Gtk.ColumnViewColumn.new(_('Country'), self.factory_flag)
        self.column_country = Gtk.ColumnViewColumn.new(_('Country'), self.factory_country)
        self.column_extension = Gtk.ColumnViewColumn.new(_('Ext.'), self.factory_extension)
        self.column_duplicate = Gtk.ColumnViewColumn.new(_('Copy'), self.factory_duplicate)
        # Shown only once a scan has found something, so the column does not
        # sit empty for everyone who never opens review mode.
        self.column_duplicate.set_visible(False)

        self.cv.append_column(self.column_date)
        self.cv.append_column(self.column_country)
        self.cv.append_column(self.column_flag)
        self.cv.append_column(self.column_icon_type)
        self.cv.append_column(self.column_group)
        self.cv.append_column(self.column_purpose)
        self.cv.append_column(self.column_title)
        self.cv.append_column(self.column_subtitle)
        self.cv.append_column(self.column_sentby)
        self.cv.append_column(self.column_sentto)
        self.cv.append_column(self.column_extension)
        self.cv.append_column(self.column_duplicate)
        self.column_sentto.set_expand(False)
        self.column_sentby.set_expand(False)
        self.column_title.set_expand(False)
        self.column_extension.set_expand(False)

        # Sorting
        self.prop_group_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='group')
        self.prop_purpose_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='purpose')
        self.prop_sentby_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='sentby_dsc')
        self.prop_concept_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='subtitle')
        self.prop_sentto_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='sentto_dsc')
        # Date is always YYYYMMDD digits, so case-folding it on every
        # comparison is pure overhead: use a dedicated, case-free sort func.
        self.prop_date_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_date_func)
        self.prop_flag_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='country')
        self.prop_country_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='country')
        self.prop_extension_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='extension')
        self.prop_duplicate_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_duplicate_func)
        self.column_group.set_sorter(self.prop_group_sorter)
        self.column_purpose.set_sorter(self.prop_purpose_sorter)
        self.column_sentby.set_sorter(self.prop_sentby_sorter)
        self.column_subtitle.set_sorter(self.prop_concept_sorter)
        self.column_sentto.set_sorter(self.prop_sentto_sorter)
        self.column_date.set_sorter(self.prop_date_sorter)
        self.column_flag.set_sorter(self.prop_flag_sorter)
        self.column_country.set_sorter(self.prop_country_sorter)
        self.column_extension.set_sorter(self.prop_extension_sorter)
        self.column_duplicate.set_sorter(self.prop_duplicate_sorter)

        # Default sorting by date
        self.cv.sort_by_column(self.column_date, Gtk.SortType.DESCENDING)

        # Right-click context menu (reuses the top-bar plugins menu model)
        self._context_popover = Gtk.PopoverMenu()
        self._context_popover.set_parent(self.cv)
        self._context_popover.set_has_arrow(False)
        # Submenus open as popovers of their own, instead of sliding into
        # this one. A Gtk.PopoverMenu is sized when it pops up and does not
        # grow afterwards, so a submenu taller than the menu it came from was
        # squeezed into the height already on screen and scrolled: measured,
        # a 652 pixel submenu got the 220 pixels the parent menu had. Nested,
        # each submenu is its own popup, sized for what it holds.
        self._context_popover.set_flags(Gtk.PopoverMenuFlags.NESTED)
        gesture_click = Gtk.GestureClick.new()
        gesture_click.set_button(3)
        gesture_click.connect('pressed', self._on_right_click)
        self.cv.add_controller(gesture_click)

    def _on_sort_date_func(self, item1, item2, user_data):
        v1, v2 = item1.date, item2.date
        if v1 > v2:
            return Gtk.Ordering.LARGER
        elif v1 < v2:
            return Gtk.Ordering.SMALLER
        return Gtk.Ordering.EQUAL

    def _on_right_click(self, gesture, n_press, x, y):
        menu_model = self.app.get_widget('workspace-menu-selection')
        if menu_model is None:
            return
        select_under_pointer(self.cv, x, y)
        self._context_popover.set_menu_model(menu_model)
        rect = Gdk.Rectangle()
        rect.x = int(x)
        rect.y = int(y)
        rect.width = 0
        rect.height = 0
        self._context_popover.set_pointing_to(rect)
        self._context_popover.popup()

    def _on_factory_setup_subtitle(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_subtitle(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        label.set_tooltip_text(item.subtitle)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
        # The factory builds this label once and hands it to every item that
        # scrolls into the slot, so the class an inactive item adds has to come
        # off again for the next one. Without this, one inactive document makes
        # every later document in that row render destructive.
        #
        # A document to review used to be red text and nothing else (finding
        # F-12): no word for a screen reader or a colour-blind user, and no
        # hint of what to do. It now leads with a warning sign, says why in
        # the tooltip, and takes Adwaita's 'error' colour, which keeps its
        # contrast in the dark style too; the hard-coded red was 3.6:1.
        if item.active:
            label.remove_css_class('error')
            label.set_markup(f"<b>{GLib.markup_escape_text(item.subtitle)}</b>")
        else:
            label.set_markup(
                f"⚠ <b>{GLib.markup_escape_text(item.subtitle)}</b>")
            label.add_css_class('error')
            label.set_tooltip_text(REVIEW_TOOLTIP.format(concept=item.subtitle))

    def _on_factory_setup_active(self, factory, list_item):
        box = ColCheck()
        button = box.get_first_child()
        button._handler_id = button.connect('toggled', self._on_button_toggled)
        list_item.set_child(box)

    def _on_factory_bind_active(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        button = box.get_first_child()
        with button.handler_block(button._handler_id):
            button.set_active(item.active)

    def _on_factory_setup_icon(self, factory, list_item):
        box = ColIcon()
        list_item.set_child(box)

    def _on_factory_bind_icon(self, factory, list_item):
        """To be subclassed"""
        # ~ box = list_item.get_child()
        # ~ item = list_item.get_item()
        # ~ icon = box.get_first_child()
        pass

    def _on_factory_setup_icon_type(self, factory, list_item):
        box = ColIcon()
        # Sized by the List icons setting through CSS, not by a pixel size.
        box.get_first_child().add_css_class(iconstyle.LIST_CLASS)
        list_item.set_child(box)

    def _on_factory_bind_icon_type(self, factory, list_item):
        """To be subclassed"""
        box = list_item.get_child()
        icon = box.get_first_child()
        item = list_item.get_item()
        gicon = self.srvicm.get_mimetype_icon_for_extension(item.extension)
        icon.set_from_gicon(gicon)
        iconstyle.set_family_class(icon, filetype_family(item.extension))

    def _duplicate_sort_key(self, item):
        """(group, name), so a group is contiguous and ordered within itself.

        Every member of a group shares the first name in it, which is what puts
        the copies next to each other: comparing them is the whole point.
        Documents with no twin take a key that sorts after every filename, so
        ascending brings the ones worth acting on to the top.
        """
        index = self.app.get_service('index')
        twins = index.duplicates_of(item.id) if index is not None else []
        if not twins:
            return ('\uffff', item.id)
        return (min([item.id] + twins), item.id)

    def _on_sort_duplicate_func(self, item1, item2, _data):
        key1 = self._duplicate_sort_key(item1)
        key2 = self._duplicate_sort_key(item2)
        if key1 > key2:
            return Gtk.Ordering.LARGER
        if key1 < key2:
            return Gtk.Ordering.SMALLER
        return Gtk.Ordering.EQUAL

    def _on_factory_setup_duplicate(self, factory, list_item):
        box = ColIcon()
        list_item.set_child(box)

    def _on_factory_bind_duplicate(self, factory, list_item):
        """Mark a document whose bytes match another one.

        The tooltip names the twin and says whether it is filed already: which
        copy to discard depends on that, so the icon alone is not actionable.
        """
        box = list_item.get_child()
        icon = box.get_first_child()
        item = list_item.get_item()
        index = self.app.get_service('index')
        twins = index.duplicates_of(item.id) if index is not None else []
        if not twins:
            icon.set_from_icon_name(None)
            icon.set_tooltip_text(None)
            return
        icon.set_from_icon_name('edit-copy-symbolic')
        icon.set_pixel_size(16)
        lines = []
        for twin in twins:
            other = index.document(twin)
            state = _('already filed') if other is not None and other.active \
                else _('also pending')
            lines.append(f'{twin} ({state})')
        icon.set_tooltip_text(
            _('Same content as:') + '\n' + '\n'.join(lines))

    def _on_factory_setup_country(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_country(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        country = item.country_dsc
        label.set_text(country)
        tooltip = (f"{GLib.markup_escape_text(item.country)}\n"
                   f"<b>{GLib.markup_escape_text(item.country_dsc)}</b>")
        label.set_tooltip_markup(tooltip)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)

    def _on_factory_setup_extension(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_extension(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        extension = item.extension
        label.set_text(extension)
        label.set_tooltip_text(extension)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)

    def _on_factory_setup_group(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_group(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        group = item.group_dsc
        label.set_text(group)
        label.set_ellipsize(True)
        tooltip = (f"{GLib.markup_escape_text(item.group)}\n"
                   f"<b>{GLib.markup_escape_text(item.group_dsc)}</b>")
        label.set_tooltip_markup(tooltip)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)

    def _on_factory_setup_date(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_date(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        date = item.date_dsc
        label.set_text(date)
        label.set_tooltip_text(date)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)

    def _on_factory_setup_sentby(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_sentby(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        label.set_text(item.sentby_dsc)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
        tooltip = (f"{GLib.markup_escape_text(item.sentby_id)}\n"
                   f"<b>{GLib.markup_escape_text(item.sentby_dsc)}</b>")
        label.set_tooltip_markup(tooltip)

    def _on_factory_setup_sentto(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_sentto(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        label.set_text(item.sentto_dsc)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)
        tooltip = (f"<big>{GLib.markup_escape_text(item.sentto_id)}</big>\n"
                   f"<b>{GLib.markup_escape_text(item.sentto_dsc)}</b>")
        label.set_tooltip_markup(tooltip)

    def _on_factory_setup_purpose(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_purpose(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        purpose = item.purpose_dsc
        label.set_text(purpose)
        tooltip = (f"{GLib.markup_escape_text(item.purpose)}\n"
                   f"<b>{GLib.markup_escape_text(item.purpose_dsc)}</b>")
        label.set_tooltip_markup(tooltip)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.MIDDLE)

    def _on_factory_setup_flag(self, factory, list_item):
        box = ColIcon()
        list_item.set_child(box)

    def _on_factory_bind_flag(self, factory, list_item):
        box = list_item.get_child()
        box.set_halign(Gtk.Align.CENTER)
        item = list_item.get_item()
        icon = box.get_first_child()
        code = item.country
        icon.set_from_icon_name(code)
        icon.set_pixel_size(24)
        tooltip = (f"<big>{GLib.markup_escape_text(item.country)}</big>\n"
                   f"<b>{GLib.markup_escape_text(item.country_dsc)}</b>")
        icon.set_tooltip_markup(tooltip)


class MiAZColumnViewCountry(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewCountry'

    def __init__(self, app, available=True):
        item_type=Country
        super().__init__(app, item_type=item_type)
        factory_flag = Gtk.SignalListItemFactory()
        factory_flag.connect("setup", self._on_factory_setup_flag)
        factory_flag.connect("bind", self._on_factory_bind_flag)
        self.column_flag = Gtk.ColumnViewColumn.new(_('Flag'), factory_flag)
        self.cv.append_column(self.column_flag)
        self.cv.append_column(self.column_id)
        self.cv.append_column(self.column_title)
        self.column_id.set_visible(True)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.column_title.set_title(title)

    def _on_factory_setup_flag(self, factory, list_item):
        box = ColIcon()
        list_item.set_child(box)

    def _on_factory_bind_flag(self, factory, list_item):
        ENV = self.app.get_env()
        box = list_item.get_child()
        country = list_item.get_item()
        icon = box.get_first_child()
        flag = os.path.join(ENV['GPATH']['FLAGS'], f"{country.id}.svg")
        if not os.path.exists(flag):
            flag = os.path.join(ENV['GPATH']['FLAGS'], "__.svg")
        icon.set_from_file(flag)
        icon.set_pixel_size(36)
        tooltip = (f"<big>{GLib.markup_escape_text(country.id)}</big>\n"
                   f"<b>{GLib.markup_escape_text(country.title)}</b>")
        icon.set_tooltip_markup(tooltip)


class MiAZColumnViewDocuments(MiAZColumnView):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewDocuments'

    def __init__(self, app):
        super().__init__(app, item_type=File)
        self.cv.append_column(self.column_id)
        self.column_id.set_title(_('File'))
        self.column_id.set_expand(False)
        self.column_id.set_visible(False)
        self.cv.append_column(self.column_title)
        self.column_title.set_title(_('Document'))
        self.column_title.set_expand(True)


class MiAZColumnViewRepo(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewRepo'

    def __init__(self, app, available=True):
        item_type=Repository
        super().__init__(app, item_type=item_type)
        self.cv.append_column(self.column_id)
        # Gtk.ColumnViewColumn.set_expand only distributes *extra* space
        # beyond a column's natural width. Repo paths are long and not
        # ellipsized, so the path column eats all the available width and
        # leaves no extra for the id column. Force a comfortable default
        # width on the id column and let the user resize either column.
        self.column_id.set_expand(True)
        self.column_id.set_resizable(True)
        self.column_id.set_fixed_width(280)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.cv.append_column(self.column_title)
        self.column_title.set_title(_('Path'))
        self.column_title.set_expand(True)
        self.column_title.set_resizable(True)
        self.column_title.set_visible(True)
        # Repository paths can be long; let the column show them in full
        # and rely on the surrounding ScrolledWindow for horizontal scroll.
        self.scrwin.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        # Description column
        self.factory_description = Gtk.SignalListItemFactory()
        self.factory_description.connect('setup', self._on_factory_setup_description)
        self.factory_description.connect('bind', self._on_factory_bind_description)
        self.column_description = Gtk.ColumnViewColumn.new(_('Description'), self.factory_description)
        self.column_description.set_expand(True)
        self.column_description.set_resizable(True)
        self.prop_description_sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data='description')
        self.column_description.set_sorter(self.prop_description_sorter)
        self.cv.append_column(self.column_description)

    def _on_factory_bind_title(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        label.set_text(item.title)
        label.set_ellipsize(False)
        label.set_property('ellipsize', Pango.EllipsizeMode.NONE)
        label.set_xalign(0.0)
        tooltip = (f"<big>{GLib.markup_escape_text(item.id)}</big>\n"
                   f"<b>{GLib.markup_escape_text(item.title)}</b>")
        label.set_tooltip_markup(tooltip)

    def _on_factory_setup_description(self, factory, list_item):
        box = ColLabel()
        list_item.set_child(box)

    def _on_factory_bind_description(self, factory, list_item):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        label.set_text(item.description or '')
        label.set_xalign(0.0)


class MiAZColumnViewGroup(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewGroup'

    def __init__(self, app, available=True):
        item_type=Group
        super().__init__(app, item_type)
        self.cv.append_column(self.column_id)
        self.column_title.set_title(_('Group Id'))
        self.column_id.set_visible(True)
        self.cv.append_column(self.column_title)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.column_title.set_title(title)


class MiAZColumnViewPurpose(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewPurpose'

    def __init__(self, app, available=True):
        item_type=Purpose
        super().__init__(app, item_type)
        self.cv.append_column(self.column_id)
        self.column_id.set_visible(True)
        self.column_title.set_title(_('Purpose Id'))
        self.cv.append_column(self.column_title)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.column_title.set_title(title)

class MiAZColumnViewConcept(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewConcept'

    def __init__(self, app, available=True):
        item_type=Concept
        super().__init__(app, item_type)
        self.cv.append_column(self.column_id)
        self.column_id.set_visible(True)
        self.column_title.set_title(_('Concept Id'))
        self.cv.append_column(self.column_title)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.column_title.set_title(title)

class MiAZColumnViewPerson(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewPerson'

    def __init__(self, app, available=True):
        item_type=Person
        super().__init__(app, item_type)
        self.cv.append_column(self.column_id)
        self.column_id.set_title(_('Initials'))
        self.column_id.set_visible(True)
        self.cv.append_column(self.column_title)
        if available:
            title = _(item_type.__title_plural__) + ' ' + _('available')
        else:
            title = _(item_type.__title_plural__) + ' ' + _('enabled')
        self.column_title.set_title(title)


class MiAZColumnViewMassRename(MiAZColumnView):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewMassRename'

    def __init__(self, app):
        super().__init__(app, item_type=File)
        self.cv.append_column(self.column_id)
        self.column_id.set_title(_('Source'))
        self.column_id.set_expand(True)
        self.cv.append_column(self.column_title)
        self.column_title.set_title(_('Target'))
        self.column_title.set_expand(True)


class MiAZColumnViewMassDelete(MiAZColumnView):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewMassDelete'

    def __init__(self, app):
        super().__init__(app, item_type=File)
        self.cv.append_column(self.column_id)
        self.column_id.set_title(_('Filename'))
        self.column_id.set_expand(False)
        self.column_id.set_visible(False)
        self.cv.append_column(self.column_title)
        self.column_title.set_title(_('Document'))
        self.column_title.set_expand(True)

class MiAZColumnViewPlugin(MiAZColumnViewSelector):
    """ Custom ColumnView widget for MiAZ """
    __gtype_name__ = 'MiAZColumnViewPlugin'

    def __init__(self, app):
        super().__init__(app, item_type=Plugin)
        self.cv.append_column(self.column_id)
        self.column_id.set_title(_('Plugin Id'))
        self.column_id.set_visible(True)
        self.cv.append_column(self.column_title)
        self.column_title.set_title(_('Plugin'))
        self.column_title.set_expand(True)


class MiAZColumnViewSuggestion(MiAZColumnViewSelector):
    """ColumnView listing distinct metadata combinations (Country, Group,
    Purpose, Sent By, Sent To) used by documents that share a concept.
    Backed by MiAZItem so it reuses the already-parsed descriptions."""
    __gtype_name__ = 'MiAZColumnViewSuggestion'

    # (column title, value property, tooltip-id property)
    _COLUMNS = [
        (_('Country'), 'country_dsc', 'country'),
        (_('Group'),   'group_dsc',   'group'),
        (_('Purpose'), 'purpose_dsc', 'purpose'),
        (_('Sent By'), 'sentby_dsc',  'sentby_id'),
        (_('Sent To'), 'sentto_dsc',  'sentto_id'),
    ]

    def __init__(self, app):
        super().__init__(app, item_type=MiAZItem)
        # The inherited id/title columns are irrelevant here.
        self.column_id.set_visible(False)
        self.column_title.set_visible(False)
        for title, prop, prop_id in self._COLUMNS:
            factory = Gtk.SignalListItemFactory()
            factory.connect('setup', self._on_factory_setup_value)
            factory.connect('bind', self._on_factory_bind_value, prop, prop_id)
            column = Gtk.ColumnViewColumn.new(title, factory)
            column.set_expand(True)
            sorter = Gtk.CustomSorter.new(sort_func=self._on_sort_string_func, user_data=prop)
            column.set_sorter(sorter)
            self.cv.append_column(column)

    def _on_factory_setup_value(self, factory, list_item):
        list_item.set_child(ColLabel())

    def _on_factory_bind_value(self, factory, list_item, prop, prop_id):
        box = list_item.get_child()
        item = list_item.get_item()
        label = box.get_first_child()
        value = getattr(item, prop, '') or ''
        key = getattr(item, prop_id, '') or ''
        label.set_text(value)
        label.set_xalign(0.0)
        label.set_ellipsize(True)
        label.set_property('ellipsize', Pango.EllipsizeMode.END)
        label.set_tooltip_markup(
            f"<big>{GLib.markup_escape_text(key)}</big>\n"
            f"<b>{GLib.markup_escape_text(value)}</b>")
