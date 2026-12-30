# File: actions.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: App actions

import os
import sys
from gettext import gettext as _
from gettext import ngettext
from urllib.parse import quote

from gi.repository import GObject
from gi.repository import Adw
from gi.repository import Gio
from gi.repository import Gtk
from gi.repository import Gdk
from gi.repository import GLib

from MiAZ.backend.log import MiAZLog
from MiAZ.backend.util import humanize_value
from MiAZ.backend.models import Group, Country, Purpose, SentBy, SentTo, Date, Repository, File
from MiAZ.frontend.desktop.widgets.configview import MiAZCountries, MiAZGroups, MiAZPurposes, MiAZPeopleSentBy, MiAZPeopleSentTo
from MiAZ.frontend.desktop.widgets.configview import MiAZRepositories
from MiAZ.frontend.desktop.services.dialogs import MiAZWindowDialog
from MiAZ.frontend.desktop.widgets.docpreview import MiAZDocPreview
from MiAZ.frontend.desktop.widgets.rename import MiAZRenameDialog
from MiAZ.frontend.desktop.widgets.settings import MiAZAppSettings
from MiAZ.frontend.desktop.widgets.settings import MiAZRepoSettings
from MiAZ.frontend.desktop.widgets.views import MiAZColumnViewMassDelete
from MiAZ.frontend.desktop.services.shortcuts import SECTION_ORDER

# Adw.ShortcutsDialog needs libadwaita 1.8; Debian 13 ships 1.7.6. Drop this
# and _build_shortcuts_fallback once every target distribution has 1.8.
ADW_SHORTCUTS_DIALOG = (1, 8)


def accelerator_label(accelerator: str) -> str:
    """'<Control>s' as the user reads it: 'Ctrl+S'.

    Gtk.accelerator_get_label is what Adw.ShortcutsDialog renders with, and
    unlike the rest of the Gtk.Shortcuts* family it is not deprecated.
    """
    parsed, key, mods = Gtk.accelerator_parse(accelerator)
    if not parsed:
        return accelerator
    return Gtk.accelerator_get_label(key, mods)

# Conversion Item type to Field Number
Field = {}
Field[Date] = 0
Field[Country] = 1
Field[Group] = 2
Field[SentBy] = 3
Field[Purpose] = 4
Field[SentTo] = 6

Configview = {}
Configview['Country'] = MiAZCountries
Configview['Group'] = MiAZGroups
Configview['Purpose'] = MiAZPurposes
Configview['SentBy'] = MiAZPeopleSentBy
Configview['SentTo'] = MiAZPeopleSentTo
Configview['Date'] = Gtk.Calendar

def document_names_text(items) -> str:
    """The clipboard text for a selection: one document name per line."""
    return '\n'.join(item.id for item in items)


class MiAZActions(GObject.GObject):
    # Declared here rather than registered in __init__ with GObject.signal_new.
    # signal_new registers on the class, so it ran again for every instance and
    # the second one raised 'could not create signal'. Nothing built two, which
    # is the only reason it never showed.
    __gsignals__ = {
        'settings-loaded': (GObject.SignalFlags.RUN_LAST,
                            GObject.TYPE_PYOBJECT, (GObject.TYPE_PYOBJECT,)),
        'rename-dialog-built': (GObject.SignalFlags.RUN_LAST, None,
                                (GObject.TYPE_PYOBJECT, GObject.TYPE_PYOBJECT)),
    }

    def __init__(self, app):
        super().__init__()
        self.log = MiAZLog('MiAZ.Actions')
        self.app = app
        self.factory = self.app.get_service('factory')
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')
        # The Suggest menu: its actions, created once, and its entries, which
        # come and go with the plugins that contribute them.
        self._suggest_actions = {}
        self._suggest_items = []
        # Built here, appended to the workspace selection menu by the main
        # window, which rebuilds that menu whenever the plugins change.
        srvsct = self.app.get_service('shortcuts')
        self.menuitem_copy_names = self.factory.create_menuitem(
            name='copy-document-names', label=_('Copy document names'),
            callback=self.document_copy_names,
            shortcuts=srvsct.accelerators_for('copy-document-names'))
        self.install_shortcut_actions()

    def document_display(self, doc):
        self.log.debug(f"Displaying {doc}")
        repository = self.app.get_service('repo')
        filepath = os.path.join(repository.docs, doc)
        self.util.filename_display(filepath)

    def document_display_selected(self, *args):
        if self.stop_if_no_items():
            return
        workspace = self.app.get_widget('workspace')
        item = workspace.get_selected_items()[0]
        self.document_display(item.id)

    def document_copy_names(self, *args):
        """Put the names of the selected documents on the clipboard.

        One name per line, in the order the workspace shows them, so a pasted
        list matches what is on screen.
        """
        if self.stop_if_no_items():
            self.log.debug("No items selected")
            return
        workspace = self.app.get_widget('workspace')
        items = workspace.get_selected_items()
        text = document_names_text(items)
        workspace.get_display().get_clipboard().set(text)
        self.srvdlg.show_toast(
            ngettext('{num_items} document copied to clipboard',
                     '{num_items} documents copied to clipboard', len(items)).format(
                num_items=len(items)))
        # Returned so a caller (and a test) can see what was copied: reading it
        # back from the clipboard only works while the window has the focus.
        return text

    def copy_text(self, text):
        """Put a text on the clipboard and say so."""
        self.app.get_widget('window').get_clipboard().set(text)
        lines = text.splitlines()
        self.srvdlg.show_toast(_('Copied {text}').format(
            text=lines[0] + '…' if len(lines) > 1 else text))

    def write_email(self, address):
        """A new message in the mail program of the desktop, nothing attached."""
        # Quoted, so that nothing in an address adds a subject or a body.
        self.open_uri(f"mailto:{quote(address, safe='@')}",
                      failed=_('The mail client did not start'))

    def open_uri(self, uri, failed=''):
        """Open an address with the program the desktop has for it."""
        def opened(launcher, result):
            try:
                launcher.launch_finish(result)
            except GLib.Error as error:
                if error.matches(Gtk.dialog_error_quark(), Gtk.DialogError.DISMISSED):
                    return
                self.srvdlg.show_error(
                    title=failed or _('The page could not be opened'),
                    body=GLib.markup_escape_text(error.message))
        Gtk.UriLauncher.new(uri).launch(self.app.get_widget('window'), None, opened)

    def document_delete(self, *args):
        if self.stop_if_no_items():
            return
        workspace = self.app.get_widget('workspace')
        repository = self.app.get_service('repo')
        items = workspace.get_selected_items()
        box, view = self.factory.create_view(MiAZColumnViewMassDelete)
        citems = [File(id=item.id, title=os.path.basename(item.id)) for item in items]
        view.update(citems)
        window = self.app.get_dialog_parent()
        title = ngettext('Delete {count} document?', 'Delete {count} documents?',
                         len(items)).format(count=len(items))
        body = ngettext('This document will be moved to the Trash:',
                        'These documents will be moved to the Trash:',
                        len(items))
        dialog = self.srvdlg.show_confirmation(
            title=title, body=body, widget=box, confirm_label=_('Delete'),
            width=600, height=480)
        # Notes are kept unless the user says otherwise: a document that comes
        # back from the Trash finds them again.
        delete_notes = None
        notes = self.app.get_service('notes')
        count = notes.count_notes([item.id for item in items]) if notes else 0
        if count:
            delete_notes = Gtk.CheckButton(label=ngettext(
                'Also delete their {count} note', 'Also delete their {count} notes',
                count).format(count=count))
            box.append(delete_notes)
            self.app.add_widget('document-delete-notes', delete_notes)
        dialog.connect('response', self._on_document_delete_response, items,
                       delete_notes)
        dialog.present(window)

    def _on_document_delete_response(self, dialog, response, items, delete_notes=None):
        if response == 'apply':
            repository = self.app.get_service('repo')
            filepaths = {os.path.join(repository.docs, item.id) for item in items}
            on_done = None
            if delete_notes is not None and delete_notes.get_active():
                def on_done(removed):
                    self.app.get_service('notes').delete_notes(
                        [os.path.basename(path) for path in removed])
            self.delete_documents(filepaths, on_done)

    def delete_documents(self, filepaths, on_done=None):
        """Move documents to the Trash and say what really happened.

        Files on a file system with no Trash are not touched until the user
        agrees to delete them for good. Failures are shown by name. on_done,
        when given, is called with the set of paths removed in the end.
        """
        outcome = self.util.filename_delete(set(filepaths))
        removed = set(outcome.removed)

        def finish(extra=None):
            erased = set()
            if extra is not None:
                erased = set(extra.removed)
                removed.update(erased)
                outcome.failed.update(extra.failed)
            self._report_delete(outcome.removed, erased, outcome.failed)
            if on_done is not None:
                on_done(removed)

        if not outcome.no_trash:
            finish()
            return outcome

        names = sorted(os.path.basename(path) for path in outcome.no_trash)
        listing = '\n'.join(GLib.markup_escape_text(name) for name in names)
        count = len(names)
        dialog = self.srvdlg.show_confirmation(
            title=ngettext('Delete {count} document for good?',
                           'Delete {count} documents for good?',
                           count).format(count=count),
            body=ngettext(
                'This document is on a drive without a Trash. Deleting it '
                'cannot be undone:\n\n{names}',
                'These documents are on a drive without a Trash. Deleting '
                'them cannot be undone:\n\n{names}',
                count).format(names=listing),
            confirm_label=_('Delete for Good'))
        self.app.add_widget('dialog-delete-permanent', dialog)

        def on_response(_dialog, response):
            if response == 'apply':
                finish(self.util.filename_delete(set(outcome.no_trash), permanent=True))
            else:
                finish()

        dialog.connect('response', on_response)
        dialog.present(self.app.get_dialog_parent())
        return outcome

    def _report_delete(self, trashed, erased, failed):
        if trashed:
            self.srvdlg.show_toast(ngettext(
                '{count} document moved to the Trash',
                '{count} documents moved to the Trash',
                len(trashed)).format(count=len(trashed)))
        if erased:
            self.srvdlg.show_toast(ngettext(
                '{count} document deleted for good',
                '{count} documents deleted for good',
                len(erased)).format(count=len(erased)))
        if failed:
            lines = '\n'.join(
                GLib.markup_escape_text(f'{os.path.basename(path)}: {reason}')
                for path, reason in sorted(failed.items()))
            dialog = self.srvdlg.show_error(
                title=ngettext('{count} document could not be deleted',
                               '{count} documents could not be deleted',
                               len(failed)).format(count=len(failed)),
                body=lines)
            self.app.add_widget('dialog-delete-failed', dialog)

    def document_rename(self, *args):
        if self.stop_if_no_items():
            return
        workspace = self.app.get_widget('workspace')
        item = workspace.get_selected_items()[0]
        self._document_rename_single(item.id)

    def document_rename_name(self, doc_id):
        """Open the rename window on one document, named rather than selected.

        Used by the toast that follows adding a single document. The document
        may have been renamed or removed in the seconds since, so it is looked
        up first.
        """
        repository = self.app.get_service('repo')
        if not os.path.exists(os.path.join(repository.docs, doc_id)):
            self.log.debug(f"Not renaming {doc_id}: it is no longer there")
            return False
        self._document_rename_single(doc_id)
        return True

    # The handlers behind the keyboard shortcuts.
    #
    # Every one of them looks its widget up at call time and returns quietly
    # when it is not there. These actions are created while the services are
    # still being built, long before the main window exists, and a key pressed
    # in that window must not raise.

    def shortcut_show_view(self, name):
        """Switch the workspace to one view. Unknown names are refused by
        show_view itself, which is what makes Ctrl+2 harmless on a repository
        marked remote, where there is no grid."""
        workspace = self.app.get_widget('workspace')
        if workspace is not None:
            workspace.choose_view(name)

    def toggle_fullscreen(self, *args):
        """Enter or leave fullscreen. Core since 0.6: it was MiAZFullscreen."""
        window = self.app.get_widget('window')
        if window is None:
            return
        if window.is_fullscreen():
            window.unfullscreen()
        else:
            window.fullscreen()

    def shortcut_toggle_sidebar(self):
        split_view = self.app.get_widget('main-split-view')
        if split_view is not None:
            split_view.set_show_sidebar(not split_view.get_show_sidebar())

    def shortcut_toggle_preview(self):
        """Driven through the header bar toggle rather than the sheet, so the
        button and the sheet cannot disagree: the button's own handler is what
        opens and closes the sheet."""
        button = self.app.get_widget('headerbar-button-preview')
        if button is not None:
            button.set_active(not button.get_active())

    def shortcut_focus_search(self, widget_name):
        """Reveal the sidebar before focusing, since grab_focus needs a
        mapped widget and the sidebar starts hidden whenever 'sidebar-visible'
        is unset, which is every fresh install. Without this, Ctrl+F is listed
        in the shortcuts window and silently does nothing."""
        split_view = self.app.get_widget('main-split-view')
        if split_view is not None and not split_view.get_show_sidebar():
            split_view.set_show_sidebar(True)
        entry = self.app.get_widget(widget_name)
        if entry is not None:
            entry.grab_focus()

    def shortcut_clear_filters(self):
        sidebar = self.app.get_widget('sidebar')
        if sidebar is not None:
            sidebar.clear_filters()

    def shortcut_select_all(self):
        view = self.app.get_widget('workspace-view')
        if view is None:
            return
        model = view.cv.get_model()
        if model is not None:
            model.select_all()

    def shortcut_popup(self, widget_name):
        """Open a menu button's popover from the keyboard."""
        button = self.app.get_widget(widget_name)
        if button is not None:
            button.popup()

    def install_shortcut_actions(self):
        """Create the application actions the core key table names.

        Only the ones nothing else creates. app-settings, app-quit, app-help,
        app-shortcuts, import-doc, import-dir, copy-document-names, notes-doc
        and notes-all are created by the main window, the importer and the
        notes service, and creating them again here would replace the real
        handler with one of these.

        The accelerators come from the registry, looked up here by name: for
        the actions this method creates, nothing else would ever set them.
        document-open, document-rename, document-delete and
        document-select-all are the exception: accelerators_for only returns
        GLOBAL scope bindings, and those four are scoped to the document list,
        so they get an empty list here and keep their keys on the document
        list controller that installs them instead.
        """
        srvsct = self.app.get_service('shortcuts')

        def create(name, callback):
            self.factory.create_menu_action(name, callback,
                                            srvsct.accelerators_for(name))

        create('repo-management', lambda *a: self.show_repository_manager())
        create('repo-settings', lambda *a: self.show_repository_settings())
        create('app-menu',
               lambda *a: self.shortcut_popup('headerbar-button-menu-system'))
        create('document-open', lambda *a: self.document_display_selected())
        create('document-rename', lambda *a: self.document_rename())
        create('document-delete', lambda *a: self.document_delete())
        create('document-select-all', lambda *a: self.shortcut_select_all())
        create('massrename-open',
               lambda *a: self.shortcut_popup('headerbar-button-massrename'))
        for action, view in (('view-details', 'details'),
                             ('view-grid', 'grid'),
                             ('view-timeline', 'timeline'),
                             ('view-conversation', 'conversation'),
                             ('view-filenames', 'filenames'),
                             ('view-calendar', 'calendar')):
            create(action,
                   lambda *a, name=view: self.shortcut_show_view(name))
        create('search-focus',
               lambda *a: self.shortcut_focus_search('searchentry'))
        create('search-focus-concept',
               lambda *a: self.shortcut_focus_search('searchentry-concept'))
        create('filters-clear', lambda *a: self.shortcut_clear_filters())
        create('sidebar-toggle', lambda *a: self.shortcut_toggle_sidebar())
        create('preview-toggle', lambda *a: self.shortcut_toggle_preview())
        create('columns-choose',
               lambda *a: self.shortcut_popup('workspace-button-columns'))

    def build_suggest_menu(self):
        """Build (once) the Gio.Menu behind the rename dialog's Suggest button.

        Everything that proposes values for the filename fields is here, in
        sections, so it is plain which ones read the document on this machine
        and which ones send it to a model: reading the document, matching
        against documents already filed, and whatever a plugin adds.

        "Build once, resolve the current rename widget dynamically": the menu
        is shared by every rename dialog opened, and each callback reads
        whichever rename widget is current rather than closing over one.
        """
        menu = self.app.get_widget('rename-suggest-menu')
        if menu is not None:
            return menu
        menu = Gio.Menu.new()
        self.app.add_widget('rename-suggest-menu', menu)

        from_document = _('From this document')
        for name, label, callback in (
            ('rename-detect-date', _('Date'), self._on_rename_detect_date),
            ('rename-detect-country', _('Country'), self._on_rename_detect_country),
            ('rename-detect-sentby', _('Sent by'), self._on_rename_detect_sentby),
            ('rename-detect-sentto', _('Sent to'), self._on_rename_detect_sentto),
            ('rename-detect-all', _('Every field'), self._on_rename_detect_all),
        ):
            self.register_suggest_item(owner=None, name=name, label=label,
                                       callback=callback, section=from_document)

        self.register_suggest_item(
            owner=None,
            name='rename-suggest-local',
            label=_('Sharing this concept'),
            callback=self._on_rename_suggest_local,
            section=_('From documents already filed'))
        return menu

    def register_suggest_item(self, owner, name, label, callback, section=None):
        """Add an entry to the Suggest menu.

        `owner` is the plugin name, or None for a core entry, so a plugin's
        entries can be taken away again when it unloads. `section` is the
        heading it appears under, which is what tells the user whether an
        entry reads the document here or sends it somewhere. The action is
        created once and kept: the menu is rebuilt by replacing its items, not
        by re-registering actions the whole application already knows.
        """
        if name not in self._suggest_actions:
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', callback, None)
            self.app.add_action(action)
            self._suggest_actions[name] = action
        self._suggest_items = [entry for entry in self._suggest_items
                               if entry[1] != name]
        self._suggest_items.append((owner, name, label, section))
        self._rebuild_suggest_menu()

    def unregister_suggest_items(self, owner):
        """Drop every entry a plugin contributed, on unload."""
        before = len(self._suggest_items)
        self._suggest_items = [entry for entry in self._suggest_items
                               if entry[0] != owner]
        if len(self._suggest_items) != before:
            self._rebuild_suggest_menu()

    def _rebuild_suggest_menu(self):
        """Replace the menu contents in place, so every button using it
        updates without being rebuilt itself.

        Entries keep the order they were registered in, grouped under their
        section heading, which puts the core's own groups first and a plugin's
        after them.
        """
        menu = self.app.get_widget('rename-suggest-menu')
        if menu is None:
            return
        menu.remove_all()
        headings = []
        for _owner, _name, _label, heading in self._suggest_items:
            if heading not in headings:
                headings.append(heading)
        for heading in headings:
            section = Gio.Menu.new()
            for _owner, name, label, item_heading in self._suggest_items:
                if item_heading == heading:
                    section.append(label, f'app.{name}')
            if section.get_n_items() > 0:
                menu.append_section(heading, section)

    def set_suggest_item_enabled(self, name: str, enabled: bool):
        """Enable or disable one entry of the Suggest menu.

        A plugin uses this to grey its own entry out while its suggestion is
        running: contributing an entry rather than a button of its own means
        there is no button left to make insensitive.
        """
        action = self._suggest_actions.get(name)
        if action is not None:
            action.set_enabled(enabled)

    def set_suggest_local_enabled(self, enabled: bool):
        """The concept is the key the local suggestion matches on, so its entry
        is dead until there is enough of one to match. A plugin entry is not
        affected: an AI reads the document, not the concept."""
        self.set_suggest_item_enabled('rename-suggest-local', enabled)

    def _on_rename_suggest_local(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.on_suggest_metadata()

    def _current_rename_widget(self):
        return self.app.get_widget('rename-widget')

    def _on_rename_detect_date(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.detect_date()

    def _on_rename_detect_country(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.detect_country()

    def _on_rename_detect_sentby(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.detect_sentby()

    def _on_rename_detect_sentto(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.detect_sentto()

    def _on_rename_detect_all(self, action, param, data):
        widget = self._current_rename_widget()
        if widget is not None:
            widget.detect_all()

    def _document_rename_single(self, doc):
        old = self.app.get_widget('rename-widget')
        if old is not None and hasattr(old, 'dispose'):
            old.dispose()
        rename_widget = self.app.add_widget('rename-widget', MiAZRenameDialog(self.app))
        rename_widget.set_data(doc)
        # The preview comes up from the bottom when it is asked for, rather
        # than sitting beside the fields taking width from them. It reads
        # nothing until it is opened: most renames never need the page.
        preview = MiAZDocPreview(self.app)
        self.app.add_widget('rename-preview', preview)
        content = Adw.BottomSheet()
        content.set_hexpand(True)
        content.set_vexpand(True)
        content.set_modal(False)
        content.set_can_close(True)
        content.set_show_drag_handle(True)
        content.set_open(False)
        rename_widget.set_hexpand(True)
        content.set_content(rename_widget)
        content.set_sheet(preview)
        self.app.add_widget('rename-preview-sheet', content)
        preview.connect('close-requested', lambda *_a: content.set_open(False))
        window = self.app.get_widget('window')
        # A real top-level window (not Adw.AlertDialog, which is an in-window
        # overlay) so the rename dialog moves freely, even to another monitor.
        # It is transient for the main window so it stays above it, but it is
        # deliberately NOT set_modal(True): GNOME's "attach-modal-dialogs"
        # glues a modal+transient window to the parent titlebar so it moves
        # with the parent, which is exactly what we want to avoid. Instead we
        # disable the main window while the dialog is open, so the user cannot
        # work in it, and re-enable it when the dialog closes.
        dialog = MiAZWindowDialog(self.app, title=_('Rename document'),
                                  widget=content, width=1024, height=700)
        # Height from the content: the fields decide it, not a fixed 700px
        # that left empty space under the list.
        dialog.set_default_size(1024, -1)
        # "Rename" is the primary action and must be the first button on the
        btn_rename = dialog.add_response('apply', _('Rename'))
        dialog.set_response_appearance('apply', Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response('apply')
        dialog.set_close_response('cancel')
        dialog.set_show_close_button(False)
        # With plugin tabs registered, the header bar carries the view switcher
        # instead of the window title.
        switcher = rename_widget.get_switcher()
        if switcher is not None:
            dialog.set_title_widget(switcher)
        dialog.set_transient_for(window)
        window.set_sensitive(False)
        dialog.connect('closed', lambda *_a: window.set_sensitive(True))
        self.app.add_widget('dialog-rename', dialog)

        # "Cancel" on the left of the header bar, Rename on the right. Neutral:
        # cancelling loses nothing that was saved, and red is kept for what does.
        btn_cancel = self.factory.create_button(
            title=_('Cancel'),
            tooltip=_('Cancel renaming'),
        )
        btn_cancel.connect('clicked', lambda *_a: dialog.emit('response', 'cancel'))
        dialog.pack_header_start(btn_cancel)

        # One button for everything that proposes field values, in sections so
        # a local guess reads differently from one sent to a model.
        btn_suggest = Gtk.MenuButton()
        btn_suggest.set_child(Adw.ButtonContent(
            icon_name='io.github.t00m.MiAZ-edit-paste-symbolic',
            label=_('Suggest')))
        btn_suggest.set_always_show_arrow(True)
        btn_suggest.set_tooltip_text(_('Suggest values for the filename fields'))
        btn_suggest.set_menu_model(self.build_suggest_menu())

        # "Preview" raises the page from the bottom. Nothing is read until it
        # is clicked, so a rename that does not need the page does not pay for
        # one, and the fields keep the full width of the dialog until then.
        btn_preview = self.factory.create_button_toggle(
            icon_name='io.github.t00m.MiAZ-preview-symbolic',
            title=_('Preview'),
            tooltip=_('Show the document page'),
        )
        self.app.add_widget('rename-button-preview', btn_preview)

        def _on_preview_toggled(button, *_a):
            showing = button.get_active()
            content.set_open(showing)
            if showing and preview.get_document() is None:
                repository = self.app.get_service('repo')
                preview.set_document(os.path.join(
                    repository.docs, os.path.basename(rename_widget.doc)))

        btn_preview.connect('toggled', _on_preview_toggled)
        # The sheet can be dragged shut, so the button follows the sheet.
        content.connect('notify::open',
                        lambda sheet, _p: btn_preview.set_active(sheet.get_open()))

        # Right of the header, where the plugin's own AI button used to be.
        dialog.pack_header_end(btn_suggest)

        # The most useful suggestion, reading every field it can from the
        # document, was two levels down in that menu (finding F-15). It gets
        # a button of its own beside the menu.
        btn_fill = self.factory.create_button(
            title=_('Fill from document'),
            tooltip=_('Read the date, country, sender and recipient from the document'),
            callback=lambda *_a: self._on_rename_detect_all(None, None, None))
        self.app.add_widget('rename-button-fill', btn_fill)
        dialog.pack_header_end(btn_fill)

        # Fields page only: it cannot propose a project or a periodicity, so
        # elsewhere it would offer to fill in fields that are not shown.
        def _suggest_visible(*_a):
            on_fields = rename_widget.stack.get_visible_child_name() == 'fields'
            btn_suggest.set_visible(on_fields)
            btn_fill.set_visible(on_fields)
        rename_widget.stack.connect('notify::visible-child', _suggest_visible)
        _suggest_visible()
        dialog.pack_header_end(btn_preview)

        def _update_suggest_sensitive(*_a):
            # The menu button stays usable: a plugin entry may not need a
            # concept. Only the local entry, which matches on it, goes dead.
            self.set_suggest_local_enabled(
                len(rename_widget.entry_concept.get_text().strip()) >= 2)
        rename_widget.entry_concept.connect('changed', _update_suggest_sensitive)
        _update_suggest_sensitive()

        # "Rename" stays insensitive while the fields cannot make a valid
        # filename. Clicking it used to do nothing visible: the handler refused
        # the rename and focused the offending field, which reads as a dead
        # button. Group and Purpose are advisory and do not block, so they are
        # not part of the condition (see MiAZRenameDialog.is_valid).
        def _update_rename_sensitive(*_a):
            valid = rename_widget.is_valid()
            dialog.set_response_enabled('apply', valid)
            btn_rename.set_tooltip_text(
                _('Rename this document') if valid
                else _('Fill in date, country, sent by, concept and sent to first'))
        rename_widget.connect('fields-changed', _update_rename_sensitive)
        _update_rename_sensitive()

        # Focus the first field that needs attention when the dialog is shown.
        rename_widget.connect('map', rename_widget.focus_first_field)

        # Ctrl+Enter always applies, from any field. Capture phase so it fires
        # before an entry or dropdown can consume the key.
        accel = Gtk.EventControllerKey()
        accel.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)

        def _on_apply_accel(_c, keyval, _kc, state):
            if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (
                    Gdk.KEY_Return, Gdk.KEY_KP_Enter):
                dialog.emit('response', 'apply')
                return True
            return False

        accel.connect('key-pressed', _on_apply_accel)
        dialog.add_controller(accel)

        self.emit('rename-dialog-built', dialog, rename_widget)
        dialog.connect('response', self._on_rename_response, rename_widget)
        dialog.present()

    def _on_rename_response(self, dialog, response, rename_widget):
        if response == 'cancel':
            # Plugin tabs hold their edits until the rename goes through, so
            # cancelling drops them the same way it drops the field changes.
            rename_widget.discard_tabs()
            dialog.close()
        elif response == 'apply':
            if not rename_widget.is_valid():
                # Refuse to build an invalid filename. Keep the dialog open and
                # point the user at the first field that needs fixing.
                rename_widget.focus_first_field()
                return
            valid, tab_name = rename_widget.tabs_valid()
            if not valid:
                # A plugin tab refuses the rename: show it so the user can see why.
                rename_widget.focus_tab(tab_name)
                return
            if not rename_widget.name_changes():
                # Every filename field was left alone: the document was opened
                # to edit what a plugin tab holds (a project, a periodicity).
                # There is nothing to rename, and nothing destructive to
                # confirm, so the tab edits are written and the dialog closes.
                doc = os.path.basename(rename_widget.get_filepath_source())
                if rename_widget.commit_tabs(doc, doc):
                    self.srvdlg.show_toast(_('Document properties saved'))
                dialog.close()
                return
            # No "Are you sure?": the user has just pressed Rename, with the
            # new name in front of them, and a confirmation for every rename
            # trains people to click through it. The toast offers Undo
            # instead, which protects the one case that matters.
            self._apply_rename(rename_widget, dialog)

    def _apply_rename(self, rename_widget, parent_dialog):
        """Rename the document the rename window holds; offer Undo."""
        self._on_answer_question_rename(None, 'apply', (rename_widget, parent_dialog))

    def undo_rename(self, source, target):
        """Put a renamed document back under its old name.

        Refused when the old name has been taken since, or the document has
        been renamed or removed again: Undo must not overwrite anything.
        Returns True when the document was put back.
        """
        repository = self.app.get_service('repo')
        old = os.path.join(repository.docs, source)
        new = os.path.join(repository.docs, target)
        if os.path.exists(old) or not os.path.exists(new):
            self.srvdlg.show_toast(_('The rename could not be undone'))
            return False
        return bool(self.util.filename_rename(new, old))

    def _on_answer_question_rename(self, dialog, response, data):
        rename_widget, parent_dialog = data
        if response == 'apply':
            repository = self.app.get_service('repo')
            bsource = rename_widget.get_filepath_source()
            source = os.path.join(repository.docs, bsource)
            btarget = rename_widget.get_filepath_target()
            target = os.path.join(repository.docs, btarget)
            renamed = self.util.filename_rename(source, target)
            if not renamed:
                # Present the error on the rename window (which is on top), not
                # the disabled main window, otherwise it would be hidden behind.
                self.srvdlg.show_error(
                    title=_('Rename document'),
                    body=_('Another document with the same name already exists in this repository'),
                    parent=parent_dialog)
            else:
                # The rename emitted 'filename-renamed', so plugins have already
                # moved their per-document data to the new name. Only now do the
                # tabs write what the user changed, against that new name.
                rename_widget.commit_tabs(os.path.basename(bsource),
                                          os.path.basename(btarget))
                parent_dialog.close()
                old_name = os.path.basename(bsource)
                new_name = os.path.basename(btarget)
                self.srvdlg.show_toast(
                    _('Document renamed'), timeout=8, button_label=_('Undo'),
                    on_button=lambda: self.undo_rename(old_name, new_name))
        # On 'no' the rename window stays open so the user can amend the fields.

    def dropdown_repopulate(self, config, changed, dropdown, item_type,
                            any_value=True, none_value=False):
        """Signal adapter for 'used-updated' and 'available-updated'.

        Both signals pass the set of keys that changed. Rebuilding a dropdown
        reads the whole file anyway, so the payload is dropped here rather than
        threaded through dropdown_populate, which is also called directly.
        """
        self.dropdown_populate(config, dropdown, item_type, any_value, none_value)

    def dropdown_populate(self, config, dropdown, item_type, any_value=True, none_value=False, only_include=None, only_exclude=None):
        # Called directly, or through dropdown_repopulate from a config signal.
        # From the signal, config is the emitting object; item_type overrides it.
        if only_include is None:
            only_include = []
        if only_exclude is None:
            only_exclude = []
        i_type = item_type.__gtype_name__
        config_standard = self.app.get_config(i_type)
        if config_standard is not None:
            config = config_standard
        items = config.load(config.used)
        i_title = _(item_type.__title__)

        # Special entries ('Any'/'None') stay pinned on top; real values are
        # sorted alphabetically below, ignoring case.
        special_items = []
        if any_value:
            special_items.append(item_type(id='Any', title=_('Any') + ' ' + i_title.lower()))
        if none_value:
            special_items.append(item_type(id='None', title=_('None') + ' ' + i_title.lower()))

        value_items = []
        for key in items:
            accepted = True
            if len(only_include) > 0 and key not in only_include:
                accepted = False
            if len(only_exclude) > 0 and key in only_exclude:
                accepted = False

            if accepted:
                value = items[key]
                if item_type == Repository:
                    # Repository values are dicts ({'path':..., 'description':...});
                    if isinstance(value, dict):
                        desc = value.get('description', '')
                    else:
                        desc = ''
                    title = key.replace('_', ' ')
                    value_items.append(Repository(id=key, title=title, description=desc))
                else:
                    title = humanize_value(i_type, value)
                    if len(title) == 0:
                        title = key
                    value_items.append(item_type(id=key, title=title))

        value_items.sort(key=lambda item: item.title.casefold())
        new_items = special_items + value_items

        if len(new_items) == 0:
            if item_type != Repository:
                new_items.append(item_type(id='None', title=_('No data')))
            else:
                new_items.append(item_type(id='None', title=_('No repositories found')))

        model_filter = dropdown.get_model()
        model_sort = model_filter.get_model()
        model = model_sort.get_model()
        model.splice(0, model.get_n_items(), new_items)

    def manage_resource(self, widget: Gtk.Widget, view):
        """Open a management view for one vocabulary.

        `view` is normally the class. It used to be an instance, built once
        when the button was connected and packed into a new dialog on every
        click: the first dialog took ownership of it, so the second one showed
        an empty box until the whole rename dialog was closed and rebuilt.
        Building it here means every click gets a live view. An instance is
        still accepted, and taken back from its previous dialog first, so a
        plugin passing one keeps working.
        """
        factory = self.app.get_service('factory')
        parent = widget.get_root() # wonderful

        selector = view(self.app) if isinstance(view, type) else view
        if selector.get_parent() is not None:
            selector.unparent()

        box = factory.create_box_vertical(spacing=0, vexpand=True, hexpand=True)
        box.append(selector)
        config_for = selector.get_config_for()
        selector.set_vexpand(True)
        selector.update_views()
        title = _('Manage {item}').format(item=config_for)
        # This is an immediate-apply management view: the selector persists every
        # enable/disable change live, so there is nothing to Cancel or Apply. A
        # window with the standard headerbar close button (and Escape) is the
        # right close affordance; no bottom Cancel/Apply buttons.
        dialog = MiAZWindowDialog(self.app, title=title, widget=box,
                                  width=800, height=600)
        dialog.set_show_close_button(True)
        self.app.add_widget('dialog-manage-resource', dialog)
        dialog.present(parent)
        return dialog

    def show_app_settings(self, *args):
        window = self.app.get_dialog_parent()
        dialog_app_settings = MiAZAppSettings(self.app)
        dialog_app_settings.present(window)
        self.app.add_widget('window-settings', dialog_app_settings)
        self.emit('settings-loaded', dialog_app_settings)

    # Tabs of the Repository settings window, in the order they are built.
    REPOSITORY_SETTINGS_TABS = ('metadata', 'plugins', 'settings')

    def show_repository_settings(self, *args, page=None):
        """Open the Repository settings window, on one tab when `page` names it."""
        try:
            # Continue if a default repository exists
            repo_id = self.app.get_service('repo').get_active_id().replace('_', ' ')
            window_main = self.app.get_widget('window')
            window_repoconfig = MiAZRepoSettings(self.app)
            window_repoconfig.set_transient_for(window_main)
            window_repoconfig.set_modal(True)
            if page in self.REPOSITORY_SETTINGS_TABS:
                nav = self.app.get_widget('repository-settings-nav')
                if nav is not None:
                    nav.show(page)
            window_repoconfig.present()
            return window_repoconfig
        except AttributeError:
            srvdlg = self.app.get_service('dialogs')
            parent = self.app.get_dialog_parent()
            title = _("Repository management")
            body = _("There aren't repositories configured.\nPlease, create one.")
            srvdlg.show_error(title=title, body=body, parent=parent)

    def show_repository_assistant(self, *args):
        """Open the guided first-run assistant to create and configure a repo."""
        from MiAZ.frontend.desktop.widgets.assistant import MiAZRepoAssistant
        existing = self.app.get_widget('window-repo-assistant')
        if existing is not None:
            existing.present()
            return existing
        window = self.app.get_widget('window')
        assistant = MiAZRepoAssistant(self.app)
        assistant.set_transient_for(window)
        assistant.present()
        return assistant

    def show_repository_manager(self, *args):
        window = self.app.get_dialog_parent()
        if window is None:
            return
        widget = self.factory.create_box_vertical(hexpand=True, vexpand=True)
        configview = MiAZRepositories(self.app)
        configview.set_hexpand(True)
        configview.set_vexpand(True)
        configview.update_views()
        widget.append(configview)
        title = _('Repository management')
        body = ""
        srvdlg = self.app.get_service('dialogs')
        dialog = srvdlg.show_noop(title=title, body=body, widget=widget, width=800, height=600)
        dialog.present(window)

    def show_app_about(self, *args):
        window = self.app.get_dialog_parent()
        ENV = self.app.get_env()
        about = Adw.AboutDialog()
        about.set_application_icon('io.github.t00m.MiAZ')
        about.set_application_name(ENV['APP']['name'])
        about.set_version(ENV['APP']['VERSION'])
        author = f"{ENV['APP']['author']}"
        about.set_developer_name(author)
        artists = [_('Flags borrowed from FlagKit project https://github.com/madebybowtie/FlagKit')]
        artists.append(_('Some icons borrowed from GNOME contributors https://www.gnome.org'))
        artists.append(_("MiAZ app icon based on Collection Business Duotone Icons with license 'CC Attribution License' by 'cataicon' https://www.svgrepo.com/svg/391994/binder-business-finance-management-marketing-office"))
        about.set_artists(artists)
        about.set_license_type(Gtk.License.GPL_3_0_ONLY)
        about.set_copyright(f"© 2019-2025 {ENV['APP']['author']}")
        about.set_website('https://github.com/t00m/MiAZ')
        about.set_comments(ENV['APP']['description'])
        about.present(window)

    def show_app_help(self, *args):
        self.open_help()

    def open_help(self, help_id=None):
        """Show one help topic, by help id, in the help window.

        help_id is a HelpId from help/source; leaving it out opens the first
        steps. One window serves every topic, so a second call loads the new
        topic into the window already open. Ids the application relies on are
        listed in help/config/contract.txt, which makes the help build fail
        if one of them disappears.
        """
        # Imported here: it loads WebKit, which nothing else needs at startup.
        from MiAZ.frontend.desktop.widgets.helpwindow import MiAZHelpWindow
        window = self.app.get_widget('help-window')
        if window is None:
            window = self.app.add_widget('help-window', MiAZHelpWindow(self.app))
        return window.show_topic(help_id)

    def shortcut_sections(self):
        """The sections the Keyboard Shortcuts window is built from.

        Read from the registry, not written out here. The two used to be
        separate lists and they drifted: this window never mentioned Ctrl+N,
        Escape, or any of the three keys of projects.

        Labels are translated here rather than in the table, because the table
        is built at import time, before a locale has been chosen. Translating
        at call time is what lets the window follow the language in use rather
        than the one loaded first.

        The shape, a tuple of (title, ((label, accelerator), ...)), is what
        both dialog builders below consume.
        """
        registry = self.app.get_service('shortcuts')
        if registry is None:
            return ()
        grouped = {}
        for binding in registry.bindings():
            if binding.label:
                # A core label is a msgid, deferred so the window follows a
                # language change. A plugin's label arrived already
                # translated from the plugin's own _() call, so translating
                # it again here could substitute an unrelated msgid.
                label = _(binding.label) if binding.owner == 'core' else binding.label
            else:
                # Synthesised from the action name, so there is no msgid to
                # look up.
                label = binding.action.replace('-', ' ').capitalize()
            grouped.setdefault(binding.section, []).append(
                (label, binding.accelerator))
        sections = []
        for name in SECTION_ORDER:
            rows = grouped.pop(name, [])
            if rows:
                sections.append((_(name), tuple(rows)))
        # A section a plugin invented, in case one ever does.
        for name, rows in grouped.items():
            sections.append((_(name), tuple(rows)))
        return tuple(sections)

    def show_app_shortcuts(self, *args):
        window = self.app.get_dialog_parent()
        sections = self.shortcut_sections()
        if (Adw.MAJOR_VERSION, Adw.MINOR_VERSION) >= ADW_SHORTCUTS_DIALOG:
            dialog = self._build_shortcuts_dialog(sections)
        else:
            dialog = self._build_shortcuts_fallback(sections)
        dialog.present(window)

    def _build_shortcuts_dialog(self, sections):
        """The native dialog: adaptive, and styled like the rest of the app."""
        dialog = Adw.ShortcutsDialog()
        for title, shortcuts in sections:
            section = Adw.ShortcutsSection(title=title)
            for label, accelerator in shortcuts:
                section.add(Adw.ShortcutsItem(title=label, accelerator=accelerator))
            dialog.add(section)
        return dialog

    def _build_shortcuts_fallback(self, sections):
        """The same list on libadwaita older than 1.8.

        Built from Adw.PreferencesPage rather than Gtk.ShortcutsWindow: that
        whole family is deprecated as of GTK 4.18 and is what MiAZ moved away
        from in the first place. Everything here exists in 1.4 and earlier.
        """
        dialog = Adw.Dialog()
        dialog.set_title(_('Keyboard shortcuts'))
        dialog.set_content_width(460)
        dialog.set_content_height(520)
        page = Adw.PreferencesPage()
        for title, shortcuts in sections:
            group = Adw.PreferencesGroup(title=title)
            for label, accelerator in shortcuts:
                row = Adw.ActionRow(title=label)
                keys = Gtk.Label(label=accelerator_label(accelerator))
                keys.add_css_class('dim-label')
                row.add_suffix(keys)
                group.add(row)
            page.add(group)
        toolbar = Adw.ToolbarView()
        toolbar.add_top_bar(Adw.HeaderBar())
        toolbar.set_content(page)
        dialog.set_child(toolbar)
        return dialog

    def get_stack_page_by_name(self, name: str) -> Gtk.Stack:
        stack = self.app.get_widget('stack')
        widget = stack.get_child_by_name(name)
        return stack.get_page(widget)

    def get_stack_page_widget_by_name(self, name:str) -> Gtk.Widget:
        stack = self.app.get_widget('stack')
        return stack.get_child_by_name(name)

    def show_stack_page_by_name(self, name: str = 'workspace'):
        stack = self.app.get_widget('stack')
        stack.set_visible_child_name(name)

    def noop(self, *args):
        pass

    def exit_app(self, *args):
        self.log.debug('Closing MiAZ')
        self._close_all_webviews()
        self.app.emit("application-finished")
        self.app.quit()

    def _close_webviews(self, widget):
        """Stop every WebKit web process under this widget before quitting.

        WebKit runs each view in its own subprocess holding a D-Bus name. Quit
        without stopping them and the bus connection goes first, so the child
        complains on the way out:

            Error releasing name ...WebProcess-<uuid>: The connection is closed

        try_close() alone does not prevent it: it asks the page to close, runs
        beforeunload and returns immediately, so the process is still up when
        the main loop stops. terminate_web_process() is the one that ends the
        subprocess there and then. The warning comes from the child, so the
        parent can never catch it, only avoid causing it.
        """
        if widget.__gtype__.name == 'WebKitWebView':
            for method in ('try_close', 'terminate_web_process'):
                action = getattr(widget, method, None)
                if action is None:
                    continue
                try:
                    action()
                except Exception as error:
                    self.log.debug(f"WebView {method} failed: {error}")
        if hasattr(widget, 'get_first_child'):
            child = widget.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self._close_webviews(child)
                child = nxt

    def _close_all_webviews(self):
        for window in Gtk.Window.get_toplevels():
            self._close_webviews(window)

    def stop_if_no_items(self, widget: Gtk.Widget = None):
        workspace = self.app.get_widget('workspace')
        if workspace is None:
            # No workspace means no selection. There is also no toast overlay
            # to show one in yet: this is reached from actions created while
            # the services are still being built, before the main window
            # exists. Every caller already treats True as "do not proceed".
            return True
        stop = False
        items = workspace.get_selected_items()
        if len(items) == 0:
            srvdlg = self.app.get_service('dialogs')
            title = _('Action ignored. You must select at least one document')
            srvdlg.show_toast(message=title)
            stop = True
        return stop

    def application_restart(self, *args):
        ENV = self.app.get_env()
        python = sys.executable
        script = ENV['APP']['RUNTIME']['EXEC']
        self._close_all_webviews()
        self.app.emit('application-finished')
        self.log.info(f"Application restart: {python} {script} {sys.argv[1:]}")
        os.execv(python, [python, script] + sys.argv[1:])
