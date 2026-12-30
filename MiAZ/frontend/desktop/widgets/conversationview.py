# File: conversationview.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The filtered documents read as exchanges, one per matter

import os
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import GLib
from gi.repository import GObject
from gi.repository import Gtk
from gi.repository import Pango

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.conversation import (
    Message, conversations, exchanges, home_party, is_outgoing, owner_of)
from MiAZ.backend.narrative import SENDER, describe
from MiAZ.backend.util import UNKNOWN_DATE
from MiAZ.frontend.desktop.widgets import palette

log = MiAZLog('MiAZ.Conversation')

# App config key: whether the list leaves out documents that stand alone.
EXCHANGES_CONFIG_KEY = 'conversations-only-exchanges'
# How wide the text of a bubble gets before it wraps.
TEXT_MAX_CHARS = 72


class ConversationRow(GObject.Object):
    """One entry of the conversation list."""
    __gtype_name__ = 'MiAZConversationRow'

    def __init__(self, conversation):
        super().__init__()
        self.conversation = conversation

    @property
    def title(self):
        return self.conversation.title

    @property
    def count(self):
        return len(self.conversation.messages)


class Bubble(Gtk.Box):
    """One document, drawn as a message.

    The sender is the caption, the date sits beside it, and the text tells
    the document in words. Outgoing sits right, incoming left, the way a
    chat reads.
    """

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4,
                         accessible_role=Gtk.AccessibleRole.LIST_ITEM)
        self.item = None
        self.doc_id = None
        self.add_css_class('miaz-bubble')
        self.set_size_request(200, -1)
        self.label_who = Gtk.Label(xalign=0)
        self.label_who.add_css_class('caption-heading')
        self.label_who.set_ellipsize(3)
        self.label_who.set_max_width_chars(40)
        self.label_date = Gtk.Label(xalign=0)
        self.label_date.add_css_class('caption')
        self.label_date.add_css_class('dim-label')
        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        head.append(self.label_who)
        head.append(self.label_date)
        self.label_text = Gtk.Label(xalign=0)
        self.label_text.set_wrap(True)
        self.label_text.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.label_text.set_max_width_chars(TEXT_MAX_CHARS)
        self.append(head)
        self.append(self.label_text)

    def update(self, item, outgoing, app):
        self.label_who.set_text(item.sentby_dsc or item.sentby_id)
        self.label_date.set_text(item.date_dsc or item.date)
        text = describe(item, app.get_service('index').matters(), heading=SENDER)
        self.label_text.set_text(text)
        # What a screen reader says when the bubble gets the focus.
        self.update_property([Gtk.AccessibleProperty.LABEL], [
            f'{self.label_who.get_text()}, {self.label_date.get_text()}. {text}'])
        self.item = item
        self.doc_id = item.id
        self.set_tooltip_text(os.path.basename(item.id))
        self.set_halign(Gtk.Align.END if outgoing else Gtk.Align.START)
        for css in ('miaz-bubble-out', 'miaz-bubble-in'):
            self.remove_css_class(css)
        self.add_css_class('miaz-bubble-out' if outgoing else 'miaz-bubble-in')


class MiAZConversationView(Gtk.Box):
    """The filtered documents as conversations: a list of them, one open.

    A conversation is every document on a matter, newest first, each on
    the side of whoever sent it. The list on the left is ordered by latest
    activity, the way a messaging app orders its threads. Only the open
    conversation builds bubbles, so the cost is the size of
    one exchange, not of the repository.
    """
    __gtype_name__ = 'MiAZConversationView'
    _css_installed = False

    def __init__(self, app, model=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.app = app
        self.log = MiAZLog('MiAZConversationView')
        self._install_css()
        self._showing = False
        self._stale = True
        self._rebuild_id = None
        self._filling = False
        self._owner = None
        self._open = None
        self._bubbles = []
        self.view = self.app.get_widget('workspace-view')
        self.selection = None if model is not None else self.view.get_selection()
        if model is None:
            model = self.view.filter_model
        self.model = model

        # The list of conversations.
        self.store = Gio.ListStore(item_type=ConversationRow)
        self.list_selection = Gtk.SingleSelection(model=self.store)
        self.list_selection.set_autoselect(True)
        factory = Gtk.SignalListItemFactory()
        factory.connect('setup', self._on_row_setup)
        factory.connect('bind', self._on_row_bind)
        self.listview = Gtk.ListView(model=self.list_selection, factory=factory)
        self.listview.add_css_class('navigation-sidebar')
        self.list_selection.connect('notify::selected', self._on_conversation_selected)
        # Enter on a conversation goes into it.
        self.listview.connect('activate', lambda *_a: self._go_to(0))
        list_scroll = Gtk.ScrolledWindow()
        list_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        list_scroll.set_child(self.listview)
        list_scroll.set_vexpand(True)
        self.label_summary = Gtk.Label(xalign=0)
        self.label_summary.add_css_class('dim-label')
        self.label_summary.add_css_class('caption')
        self.label_summary.set_hexpand(True)
        # Many matters are held by one document. This drops them, so the
        # list is the exchanges, which is what this view is for.
        self.check_exchanges = Gtk.CheckButton(label=_('Only exchanges'))
        self.check_exchanges.add_css_class('caption')
        appconf = self.app.get_config('App')
        only = appconf.get(EXCHANGES_CONFIG_KEY) if appconf is not None else None
        self.check_exchanges.set_active(only is not False)
        self.check_exchanges.connect('toggled', self._on_exchanges_toggled)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.set_margin_start(12)
        top.set_margin_end(6)
        top.set_margin_top(6)
        top.set_margin_bottom(6)
        top.append(self.label_summary)
        top.append(self.check_exchanges)
        sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        sidebar.append(top)
        sidebar.append(list_scroll)

        # The open conversation.
        self.label_title = Gtk.Label(xalign=0)
        self.label_title.add_css_class('title-3')
        self.label_title.set_ellipsize(3)
        self.label_parties = Gtk.Label(xalign=0)
        self.label_parties.add_css_class('dim-label')
        self.label_parties.set_ellipsize(3)
        self.button_list = Gtk.Button.new_from_icon_name('sidebar-show-symbolic')
        self.button_list.add_css_class('flat')
        self.button_list.set_tooltip_text(_('Conversations'))
        self.button_list.set_valign(Gtk.Align.CENTER)
        self.button_list.set_visible(False)
        self.button_list.connect('clicked', lambda *_a: self.split.set_show_sidebar(True))
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        titles.append(self.label_title)
        titles.append(self.label_parties)
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        header.add_css_class('miaz-conversation-header')
        header.append(self.button_list)
        header.append(titles)
        # Said when some of the documents are not among those the filters show.
        self.outside_label = Gtk.Label(xalign=0, wrap=True, hexpand=True)
        self.outside_label.add_css_class('caption')
        self.outside_label.add_css_class('dim-label')
        button_all = Gtk.Button(label=_('Show all in Details'), valign=Gtk.Align.CENTER)
        button_all.connect('clicked', self._on_show_all)
        self.outside_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.outside_box.add_css_class('miaz-conversation-header')
        self.outside_box.append(self.outside_label)
        self.outside_box.append(button_all)
        self.outside_box.set_visible(False)
        self.thread = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                              accessible_role=Gtk.AccessibleRole.LIST)
        # Before the keys the workspace adds here (F2, Delete), which act on
        # the selection: the bubble with the focus has to be the selected one.
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect('key-pressed', self._on_thread_key)
        self.thread.add_controller(keys)
        self.thread.add_css_class('miaz-conversation-thread')
        self.thread.set_vexpand(True)
        self.thread.set_valign(Gtk.Align.START)
        thread_scroll = Gtk.ScrolledWindow()
        thread_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        thread_scroll.set_child(self.thread)
        thread_scroll.set_vexpand(True)
        self._thread_scroll = thread_scroll
        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        content.append(header)
        content.append(self.outside_box)
        content.append(Gtk.Separator())
        content.append(thread_scroll)

        self.split = Adw.OverlaySplitView()
        self.split.set_sidebar(sidebar)
        self.split.set_content(content)
        self.split.set_min_sidebar_width(200)
        self.split.set_max_sidebar_width(300)
        self.split.set_sidebar_width_fraction(0.3)
        self.split.connect('notify::collapsed', self._on_collapsed)
        self.append(self.split)

        # A narrow window shows one pane at a time.
        mainwindow = self.app.get_widget('mainwindow')
        if mainwindow is not None:
            mainwindow.bind_property('narrow', self.split, 'collapsed',
                                     GObject.BindingFlags.SYNC_CREATE)

        # Right click on a bubble opens the same menu the document list does.
        self._context_popover = Gtk.PopoverMenu()
        self._context_popover.set_parent(self)
        self._context_popover.set_has_arrow(False)
        # Submenus open as popovers of their own, instead of sliding into
        # this one. A Gtk.PopoverMenu is sized when it pops up and does not
        # grow afterwards, so a submenu taller than the menu it came from was
        # squeezed into the height already on screen and scrolled: measured,
        # a 652 pixel submenu got the 220 pixels the parent menu had. Nested,
        # each submenu is its own popup, sized for what it holds.
        self._context_popover.set_flags(Gtk.PopoverMenuFlags.NESTED)

        self.model.connect('items-changed', self._on_items_changed)
        self._shown = {}
        if self.selection is not None:
            # A conversation also holds documents the filters leave out.
            self.view.store.connect('items-changed', self._on_items_changed)
            self.selection.connect('selection-changed', lambda *_a: self._mark_selected())
        self.connect('map', lambda *_a: self.set_active(True))
        self.connect('unmap', lambda *_a: self.set_active(False))

    def set_active(self, active):
        """Say whether this is the page on screen; inactive builds nothing."""
        if active == self._showing:
            return
        self._showing = active
        if active:
            if self._stale:
                self._rebuild()
        else:
            self._cancel_rebuild()

    def _cancel_rebuild(self):
        if self._rebuild_id is not None:
            GLib.source_remove(self._rebuild_id)
            self._rebuild_id = None

    def _on_items_changed(self, *args):
        self._stale = True
        if self._showing and self._rebuild_id is None:
            # Not from inside the model's own emission: wait for the loop.
            self._rebuild_id = GLib.idle_add(self._rebuild)

    def _on_exchanges_toggled(self, check):
        appconf = self.app.get_config('App')
        if appconf is not None:
            appconf.set(EXCHANGES_CONFIG_KEY, check.get_active())
        self._rebuild()

    def _on_collapsed(self, split, _pspec):
        self.button_list.set_visible(split.get_collapsed())

    def get_owner(self):
        return self._owner

    def get_conversations(self):
        return [self.store.get_item(i).conversation for i in range(self.store.get_n_items())]

    def get_open(self):
        """The conversation whose bubbles are on screen, or None."""
        return self._open

    def _messages(self):
        """The documents of every matter with at least one document shown.

        The filters choose the conversations and each one is told whole: cut
        by a date, an exchange loses the letters its answers belong to.
        """
        self._shown = {}
        for position in range(self.model.get_n_items()):
            item = self.model.get_item(position)
            self._shown[item.id] = item
        items = dict(self._shown)
        if self.selection is not None:
            matters = self.app.get_service('index').matters()
            for item in self._shown.values():
                for other in matters.of(item)[0]:
                    items.setdefault(other.id, other)
        for item in items.values():
            yield Message(date=item.date, sentby=item.sentby_id, sentto=item.sentto_id,
                          concept=item.subtitle or '', payload=item)

    def _rebuild(self):
        """Group the displayed documents again and keep the open one open."""
        self._rebuild_id = None
        self._stale = False
        messages = list(self._messages())
        self._owner = owner_of(messages)
        groups = conversations(messages)
        if self.check_exchanges.get_active():
            groups = exchanges(groups)
        was_open = self._open.key if self._open is not None else None
        # Emptying and filling the list moves its selection, which would open
        # nothing and then the first one, losing the place and the focus.
        self._filling = True
        self.store.remove_all()
        reopen = 0
        for index, conversation in enumerate(groups):
            self.store.append(ConversationRow(conversation))
            if conversation.key == was_open:
                reopen = index
        self.label_summary.set_text(ngettext(
            '{count} conversation', '{count} conversations', len(groups)).format(count=len(groups)))
        if groups:
            self.list_selection.set_selected(reopen)
        self._filling = False
        if groups:
            self._open_conversation(groups[reopen])
        else:
            self._open_conversation(None)
        return GLib.SOURCE_REMOVE

    def _on_row_setup(self, factory, list_item):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.set_margin_top(6)
        box.set_margin_bottom(6)
        title = Gtk.Label(xalign=0)
        title.set_ellipsize(3)
        title.add_css_class('heading')
        subtitle = Gtk.Label(xalign=0)
        subtitle.set_ellipsize(3)
        subtitle.add_css_class('caption')
        subtitle.add_css_class('dim-label')
        box.append(title)
        box.append(subtitle)
        box.title = title
        box.subtitle = subtitle
        list_item.set_child(box)

    def _on_row_bind(self, factory, list_item):
        row = list_item.get_item()
        box = list_item.get_child()
        box.title.set_text(row.title or _('No concept'))
        conversation = row.conversation
        first, last = conversation.first_date[:4], conversation.last_date[:4]
        span = first if first == last else f'{first}-{last}'
        if first == UNKNOWN_DATE[:4]:
            span = _('Unknown date')
        count = ngettext('{count} document', '{count} documents', row.count).format(count=row.count)
        box.subtitle.set_text(f'{count} · {span}')
        box.set_tooltip_text(', '.join(conversation.parties))

    def _on_conversation_selected(self, selection, _pspec):
        if self._filling:
            return
        row = selection.get_selected_item()
        self._open_conversation(row.conversation if row is not None else None)
        if self.split.get_collapsed():
            self.split.set_show_sidebar(False)

    def _open_conversation(self, conversation):
        if (conversation and conversation.key) != (self._open and self._open.key):
            # Another conversation starts at its newest document, not where
            # the one before was left.
            self._thread_scroll.get_vadjustment().set_value(0)
        # The bubbles are built again, so the focus has to be put back.
        focused = self._focused()
        self._open = conversation
        while (child := self.thread.get_first_child()) is not None:
            self.thread.remove(child)
        self._bubbles = []
        if conversation is None:
            self.label_title.set_text('')
            self.label_parties.set_text('')
            self.outside_box.set_visible(False)
            return
        outside = sum(m.payload.id not in self._shown for m in conversation.messages)
        self.outside_label.set_text(ngettext(
            '{count} document is outside the current filters. You can open it, but not select it.',
            '{count} documents are outside the current filters. You can open them, but not select them.',
            outside).format(count=outside))
        self.outside_box.set_visible(self.selection is not None and outside > 0)
        self.label_title.set_text(conversation.title or _('No concept'))
        names = []
        for party in conversation.parties:
            names.append(self._party_name(conversation, party))
        self.label_parties.set_text(_('Between {parties}').format(parties=', '.join(names)))
        home = home_party(conversation, self._owner)
        for message in conversation.newest_first():
            bubble = Bubble()
            self.thread.append(bubble)
            self._bubbles.append(bubble)
            self._attach_gestures(bubble, message.payload)
            bubble.update(message.payload, is_outgoing(message, home), self.app)
            if self.selection is not None and message.payload.id not in self._shown:
                bubble.add_css_class('miaz-bubble-outside')
        self._mark_selected()
        ids = [bubble.doc_id for bubble in self._bubbles]
        if focused is None:
            self._set_tab_stop(0)
        else:
            place, doc_id = focused
            self._focus(ids.index(doc_id) if doc_id in ids else min(place, len(ids) - 1))

    # The keyboard
    def _focused(self):
        """(position, document) of the bubble with the focus, or None."""
        for position, bubble in enumerate(self._bubbles):
            # Of this window, active or not: the rename window may be in front.
            if bubble.is_focus():
                return position, bubble.doc_id
        return None

    def _set_tab_stop(self, position):
        """Make one bubble the way in, so Tab does not visit every one."""
        for index, bubble in enumerate(self._bubbles):
            bubble.set_focusable(index == position)

    def _focus(self, position):
        self._set_tab_stop(position)
        bubble = self._bubbles[position]
        bubble.grab_focus()
        # GTK does not bring it into view here. Just built, it has no place
        # yet and the scroll stays where it is.
        ok, bounds = bubble.compute_bounds(self.thread)
        if ok and bounds.get_height() > 0:
            top = bounds.get_y()
            self._thread_scroll.get_vadjustment().clamp_page(
                top - 12, top + bounds.get_height() + 12)

    def _go_to(self, position):
        """Focus one bubble and select its document, as a list row does."""
        if not self._bubbles:
            return
        position = max(0, min(position, len(self._bubbles) - 1))
        self._pick(self._bubbles[position].item)
        self._focus(position)

    def _pick(self, item):
        """Select a document; one the filters leave out selects nothing.

        Keeping the previous selection would let Delete, pressed on this
        bubble, act on another document.
        """
        if self._select(item):
            return True
        if self.selection is not None:
            self.selection.unselect_all()
        return False

    def _select_conversation(self):
        """Select the documents of the open conversation, those it can."""
        ids = {bubble.doc_id for bubble in self._bubbles}
        wanted = Gtk.Bitset.new_empty()
        count = self.selection.get_n_items()
        for position in range(count):
            if self.selection.get_item(position).id in ids:
                wanted.add(position)
        self.selection.set_selection(wanted, Gtk.Bitset.new_range(0, count))

    def _on_thread_key(self, _controller, keyval, _keycode, state):
        focused = self._focused()
        if focused is None or self.selection is None:
            return False
        position = focused[0]
        bubble = self._bubbles[position]
        mods = state & Gtk.accelerator_get_default_mod_mask()
        if keyval == Gdk.KEY_Menu or (
                keyval == Gdk.KEY_F10 and mods == Gdk.ModifierType.SHIFT_MASK):
            self._open_menu(bubble, 24, 24)
            return True
        if mods == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_a, Gdk.KEY_A):
            # Of this conversation: the others are not on screen.
            self._select_conversation()
            return True
        if mods:
            return False
        moves = {Gdk.KEY_Up: position - 1, Gdk.KEY_Down: position + 1,
                 Gdk.KEY_Home: 0, Gdk.KEY_End: len(self._bubbles) - 1}
        if keyval in moves:
            self._go_to(moves[keyval])
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self._pick(bubble.item)
            self.app.get_service('actions').document_display(bubble.doc_id)
            return True
        if keyval == Gdk.KEY_space:
            self._pick(bubble.item)
            return True
        if (keyval in (Gdk.KEY_F2, Gdk.KEY_Delete)
                and not bubble.has_css_class('miaz-bubble-selected')):
            # Reached with Tab, so not selected yet. When it cannot be, the
            # key does nothing.
            return not self._pick(bubble.item)
        return False

    def _mark_selected(self):
        """Outline the bubbles of the selected documents."""
        if self.selection is None or not self._showing:
            return
        chosen = self.selection.get_selection()
        ids = {self.selection.get_item(chosen.get_nth(i)).id
               for i in range(chosen.get_size())}
        for bubble in self._bubbles:
            if bubble.doc_id in ids:
                bubble.add_css_class('miaz-bubble-selected')
            else:
                bubble.remove_css_class('miaz-bubble-selected')

    def _on_show_all(self, _button):
        if self._open is not None:
            self.app.get_widget('workspace').show_documents(
                [m.payload.id for m in self._open.messages], label=self._open.title)

    def _party_name(self, conversation, party):
        for message in conversation.messages:
            item = message.payload
            if item.sentby_id == party:
                return item.sentby_dsc or party
            if item.sentto_id == party:
                return item.sentto_dsc or party
        return party

    def _attach_gestures(self, bubble, item):
        click = Gtk.GestureClick.new()
        click.set_button(1)
        click.connect('released', self._on_bubble_click, bubble, item)
        bubble.add_controller(click)
        right = Gtk.GestureClick.new()
        right.set_button(3)
        right.connect('pressed', self._on_bubble_right_click, bubble, item)
        bubble.add_controller(right)

    def _select(self, item):
        """Select the document in the workspace, so preview and actions follow.

        False when the filters leave it out, since it cannot be selected.
        """
        if self.selection is None:
            return False
        for position in range(self.model.get_n_items()):
            if self.model.get_item(position) is item:
                self.selection.select_item(position, True)
                return True
        return False

    def _on_bubble_click(self, gesture, n_press, x, y, bubble, item):
        self._pick(item)
        self._focus(self._bubbles.index(bubble))
        if n_press == 2:
            self.app.get_service('actions').document_display(item.id)

    def _on_bubble_right_click(self, gesture, n_press, x, y, bubble, item):
        self._open_menu(bubble, x, y)

    def _open_menu(self, bubble, x, y):
        if (not bubble.has_css_class('miaz-bubble-selected')
                and not self._select(bubble.item)):
            # The menu would act on whatever else is selected.
            return
        menu_model = self.app.get_widget('workspace-menu-selection')
        if menu_model is None:
            return
        ok, bx, by = bubble.translate_coordinates(self, x, y)
        self._context_popover.set_menu_model(menu_model)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(bx), int(by), 0, 0
        self._context_popover.set_pointing_to(rect)
        self._context_popover.popup()

    @classmethod
    def _install_css(cls):
        if cls._css_installed:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        # The colours, light and dark, come from the palette.
        palette.install_css(display)
        css = (
            ".miaz-conversation-header { padding: 8px 12px; }"
            ".miaz-conversation-thread { padding: 12px; }"
            ".miaz-bubble {"
            " padding: 8px 12px;"
            " border-radius: 12px; }"
            ".miaz-bubble-outside { opacity: 0.6; }"
            ".miaz-bubble:focus-visible {"
            " outline: 2px dashed @accent_color;"
            " outline-offset: 1px; }"
            ".miaz-bubble.miaz-bubble-selected {"
            " outline: 2px solid @accent_bg_color;"
            " outline-offset: 1px; }"
            ".miaz-bubble-in { border-bottom-left-radius: 2px; }"
            ".miaz-bubble-out { border-bottom-right-radius: 2px; }"
        )
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode('utf-8'))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        cls._css_installed = True
