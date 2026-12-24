# pylint: disable=E1101
# File: watchfolder.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Add the files that arrive in the folders the user chose

import os
import sys
from gettext import gettext as _
from gettext import ngettext

from gi.repository import Adw
from gi.repository import GLib
from gi.repository import Gtk

from MiAZ.backend.duplicates import ContentIndex
from MiAZ.backend.importer import file_stamp, move_into_repository
from MiAZ.backend.tasks import run_in_background
from MiAZ.frontend.desktop.services.pluginsystem import MiAZExtension, MiAZPlugin

plugin_info = {
    'Module':      'watchfolder',
    'Name':        'MiAZWatchFolder',
    'Loader':      'python',
    'Description': _('Add the files that arrive in the folders you choose'),
    'Authors':     'Tomás Vírseda <tomasvirseda@gmail.com>',
    'Copyright':   'Copyright © 2026 Tomás Vírseda',
    'Website':     'http://github.com/t00m/MiAZ',
    'Help':        'https://t00m.github.io/MiAZ/go.html?id=plugin-watchfolder',
    'Category':    'Documents',
    'Subcategory': 'Import',
    'MenuEntries': [
        ('folders', _('Watched folders…')),
    ]
}

# How often the folders are looked at. Listing them rather than monitoring
# them also works on a network folder and on a disk plugged in later.
LOOK_SECONDS = 10


class MiAZWatchFolderPlugin(MiAZExtension):
    """Files in the watched folders become documents, and leave the folder."""
    __gtype_name__ = 'MiAZWatchFolderPlugin'
    plugin = None

    def do_activate(self):
        self.app = self.object.app
        self.plugin = MiAZPlugin(self.app)
        self.plugin.register(self, plugin_info)
        self.log = self.plugin.get_logger()
        self.repository = self.app.get_service('repo')
        self.util = self.app.get_service('util')
        self.srvdlg = self.app.get_service('dialogs')

        # The folderwatch package sits under the plugin directory, which is
        # not on the default path.
        source_dir = self.plugin.get_source_dir()
        if source_dir not in sys.path:
            sys.path.insert(0, source_dir)

        self.folders = list(self.plugin.get_config_key('folders') or [])
        # Files added whose original could not go to the Trash. They stay in
        # the folder and must not be added at every look: {path: stamp}.
        self._kept = dict(self.plugin.get_config_key('kept') or {})
        # Files that failed. Tried again when they change or MiAZ is reopened.
        self._failed = {}
        self._seen = {}
        self._busy = False
        self._timer_id = 0
        self._group = None
        self._rows = []

        self.plugin.install_settings_group(self.build_settings)
        self.workspace = self.app.get_widget('workspace')
        if self.workspace.is_loaded():
            self.startup()
        else:
            self._startup_handler = self.workspace.connect('workspace-loaded', self.startup)

    def do_deactivate(self):
        if hasattr(self, '_startup_handler'):
            self.workspace.disconnect(self._startup_handler)
        if self._timer_id:
            GLib.source_remove(self._timer_id)
            self._timer_id = 0
        self._group = None
        self.plugin.set_started(False)

    def startup(self, *args):
        if self.plugin.started():
            return
        self.plugin.install_menu_entries({'folders': self.show_folders})
        self.plugin.set_started(True)
        self._timer_id = GLib.timeout_add_seconds(LOOK_SECONDS, self._on_timer)
        self.look()

    # Looking and adding
    def _on_timer(self):
        self.look()
        return GLib.SOURCE_CONTINUE

    def look(self):
        """See what is in the folders, and add what has stopped changing."""
        from folderwatch import inbox
        if self._busy or not self.folders:
            return
        self._busy = True
        folders, before = list(self.folders), self._seen
        leave = {**self._kept, **self._failed}
        run_in_background(
            lambda: inbox.look(folders, before, leave),
            on_done=self._on_looked, on_error=self._on_look_failed,
            name='watchfolder-look', label=_('Looking in the watched folders'))

    def _on_look_failed(self, error):
        self._busy = False
        self.log.error(f"Could not look in the watched folders: {error}")

    def _on_looked(self, result):
        self._busy = False
        self._seen, ready = result
        ready = [path for path in ready if self._is_wanted(path)]
        if ready:
            self._add(ready)

    def _is_wanted(self, path) -> bool:
        """Whether this file is still to be added. Asked before each one, so
        taking a folder off the list or turning the plugin off stops a long
        run after the file in hand."""
        return self.plugin.is_active() and os.path.dirname(path) in self.folders

    def _add(self, paths):
        self._busy = True
        docs = self.repository.docs
        # Taken here, on the main loop, and kept local to this run.
        suspend = self.workspace.suspend_updates()
        watcher = self.app.get_service('watcher')
        if watcher is not None:
            watcher.set_active(False)
        run_in_background(
            lambda report: self._move_all(docs, paths, report),
            on_done=lambda results: self._on_added(results, docs, suspend, watcher),
            on_error=lambda error: self._on_add_failed(error, docs, suspend, watcher),
            name='watchfolder-add', label=_('Adding from the watched folders'),
            queued=True)

    def _move_all(self, docs, paths, report):
        """[(path, Moved, stamp)] of the files handled. Runs in a worker."""
        results = []
        content = ContentIndex(docs)
        for position, path in enumerate(paths, start=1):
            if not self._is_wanted(path):
                break
            stamp = file_stamp(path)
            if stamp is None:
                # Taken away since the look, by the user or another program.
                continue
            moved = move_into_repository(self.util, docs, path, content)
            if moved.error and file_stamp(path) != stamp:
                # Something is still writing it. The next looks will tell.
                continue
            results.append((path, moved, stamp))
            report(os.path.basename(path), position / len(paths))
        return results

    def _on_add_failed(self, error, docs, suspend, watcher):
        self.log.error(f"Adding from the watched folders failed: {error}")
        self._on_added([], docs, suspend, watcher)

    def _on_added(self, results, docs, suspend, watcher):
        self._busy = False
        # With another repository open by now, the documents are in the one
        # they were meant for, which reads them when it is opened again.
        same = self.repository.docs == docs
        names = [os.path.basename(moved.target) for _path, moved, _stamp in results
                 if moved.target]
        if same:
            for name in names:
                self.util.emit('filename-added', os.path.join(docs, name))
            self.workspace.update()
        if watcher is not None:
            watcher.set_active(True)
        suspend.release()
        if same and self.plugin.is_active():
            self._remember(results)
            self._report(results, names)

    def _remember(self, results):
        kept = {path: stamp for path, stamp in self._kept.items()
                if os.path.exists(path) or not os.path.isdir(os.path.dirname(path))}
        for path, moved, stamp in results:
            if moved.error:
                self._failed[path] = stamp
            elif not moved.trashed:
                kept[path] = list(stamp)
        if kept != self._kept:
            self._kept = kept
            self.plugin.set_config_key('kept', kept)

    def _report(self, results, names):
        """Say what arrived without taking the user away from what they do."""
        there = sum(1 for _path, moved, _stamp in results
                    if not moved.target and not moved.error)
        if names or there:
            text = ngettext('{count} document added from the watched folders',
                            '{count} documents added from the watched folders',
                            len(names)).format(count=len(names))
            if there:
                text += ', ' + ngettext('{count} already there', '{count} already there',
                                        there).format(count=there)
            self.srvdlg.show_toast(
                text, timeout=8, button_label=_('Show') if names else '',
                on_button=lambda: self._show(names))
        problems = [f'{os.path.basename(path)}: {moved.error}'
                    for path, moved, _stamp in results if moved.error]
        staying = [os.path.basename(path) for path, moved, _stamp in results
                   if not moved.error and not moved.trashed]
        parts = []
        if problems:
            parts.append(_('These files were not added:\n{items}').format(
                items='\n'.join(problems)))
        if staying:
            parts.append(_('These files are in the repository, but could not go to '
                           'the Trash. They stay in their folder and are not added '
                           'again:\n{items}').format(items='\n'.join(staying)))
        if parts:
            self.srvdlg.show_error(title=_('Watched folders'),
                                   body=GLib.markup_escape_text('\n\n'.join(parts)))

    def _show(self, names):
        self.workspace.show_stack_page('workspace-default')
        self.workspace.show_documents(names, label=_('Just added'), select=True)

    # Settings
    def show_folders(self, *args):
        actions = self.app.get_service('actions')
        actions.show_repository_settings()
        nav = self.app.get_widget('repository-settings-nav')
        if nav is not None:
            nav.show('settings', plugin_info['Category'])

    def build_settings(self):
        self._group = Adw.PreferencesGroup(
            title=_('Watched folders'),
            description=_('Every file in these folders is added to this repository '
                          'and the original goes to the Trash. Subfolders are left '
                          'alone.'))
        button = Gtk.Button(label=_('Add folder…'), valign=Gtk.Align.CENTER)
        button.add_css_class('flat')
        button.connect('clicked', self._on_choose_folder)
        self._group.set_header_suffix(button)
        self._rows = []
        self._fill_rows()
        return self._group

    def _fill_rows(self):
        if self._group is None:
            return
        for row in self._rows:
            self._group.remove(row)
        self._rows = []
        for folder in self.folders:
            row = Adw.ActionRow(title=folder, use_markup=False, title_lines=2)
            if not os.path.isdir(folder):
                row.set_subtitle(_('Not there now. MiAZ keeps looking for it.'))
            button = Gtk.Button(icon_name='io.github.t00m.MiAZ-list-remove-symbolic',
                                valign=Gtk.Align.CENTER,
                                tooltip_text=_('Stop watching this folder'))
            button.add_css_class('flat')
            button.connect('clicked', self._on_remove_folder, folder)
            row.add_suffix(button)
            self._rows.append(row)
        if not self.folders:
            self._rows.append(Adw.ActionRow(title=_('No folder is watched')))
        for row in self._rows:
            self._group.add(row)

    def _save_folders(self):
        self.plugin.set_config_key('folders', self.folders)
        self._fill_rows()

    def _on_remove_folder(self, _button, folder):
        if folder in self.folders:
            self.folders.remove(folder)
            self._save_folders()

    def _on_choose_folder(self, button):
        self.app.get_service('factory').create_filechooser_for_directories(
            self._on_folder_chosen, parent=self.app.get_dialog_parent(button))

    def _on_folder_chosen(self, dialog, result):
        try:
            folder = dialog.select_folder_finish(result).get_path()
        except GLib.Error as error:
            self.log.debug(f"No folder chosen: {error.message}")
            return
        if folder and self.plugin.is_active():
            self.ask_folder(folder)

    def ask_folder(self, folder):
        """Say what watching a folder does to what is in it, and ask."""
        from folderwatch import inbox
        repositories = [entry.get('path', '') for entry in
                        self.app.get_config('Repository').load_used().values()
                        if entry.get('path')]
        reason = inbox.refusal(folder, self.folders,
                               [self.repository.docs, *repositories])
        if reason:
            self.srvdlg.show_error(
                title=_('This folder cannot be watched'),
                body=(_('It is watched already.') if reason == inbox.IS_WATCHED else
                      _('It belongs to a MiAZ repository, and its documents would '
                        'go to the Trash.')))
            return
        count = len(inbox.waiting(folder))
        body = ngettext('It holds {count} file now.', 'It holds {count} files now.',
                        count).format(count=count)
        body += ' ' + _('Everything in it, now and later, is added to this repository '
                        'and the original goes to the Trash.')
        dialog = self.srvdlg.show_confirmation(
            title=_('Watch “{name}”?').format(name=GLib.markup_escape_text(
                os.path.basename(folder.rstrip(os.sep)) or folder)),
            body=body, confirm_label=_('Watch'), callback=self._on_folder_answer, data=folder)
        self.plugin.register_widget('watchfolder-confirm', dialog)
        dialog.present(self.app.get_dialog_parent())

    def _on_folder_answer(self, _dialog, response, folder):
        if response != 'apply' or not self.plugin.is_active():
            return
        self.folders.append(folder)
        self._save_folders()
        self.look()
