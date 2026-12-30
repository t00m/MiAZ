# File: workspace.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: The central place to manage the AZ

import dataclasses
import os
from collections import namedtuple
from datetime import datetime, timedelta
from gettext import gettext as _
from gettext import ngettext

# Minimal object for removing a store item by id (MiAZColumnView matches on .id).
_ItemRef = namedtuple('_ItemRef', ['id'])

from gi.repository import Adw
from gi.repository import Gdk
from gi.repository import Gio
from gi.repository import Gtk
from gi.repository import GLib
from gi.repository import GObject

from MiAZ.env import ENV
from MiAZ.backend.log import MiAZLog
from MiAZ.backend.models import Group, Country, Purpose, SentBy, SentTo, Date
from MiAZ.backend.gate import UpdateGate
from MiAZ.backend.importer import free_target
from MiAZ.backend.query import (
    ANY, DATE_ALL, DATE_NONE, DATE_RANGE, DocumentQuery,
    DATE_PRESETS, DATE_PRESET_ALL, preset_titles, resolve_preset, year_preset,
    preset_year, years_present)
from MiAZ.backend.tasks import run_in_background
from MiAZ.frontend.desktop.widgets.browserpage import MiAZBrowserPage
from MiAZ.frontend.desktop.widgets.calendarview import MiAZCalendarView
from MiAZ.frontend.desktop.widgets.chip import MiAZChip
from MiAZ.frontend.desktop.widgets.fitbin import MiAZFitBin
from MiAZ.frontend.desktop.widgets.docpreview import MiAZDocPreview
from MiAZ.frontend.desktop.widgets.conversationview import MiAZConversationView
from MiAZ.frontend.desktop.widgets.filenamesview import MiAZFilenamesView
from MiAZ.frontend.desktop.widgets.gridview import MiAZGridView
from MiAZ.frontend.desktop.widgets.pages import MiAZPageNotFound
from MiAZ.frontend.desktop.widgets import palette
from MiAZ.frontend.desktop.widgets import barstyle
from MiAZ.frontend.desktop.widgets.timelineview import MiAZTimelineView
from MiAZ.frontend.desktop.services.shortcuts import LIST as SHORTCUT_LIST
from MiAZ.frontend.desktop.widgets.dragout import (install_for_workspace_selection,
                                                   started_here)
from MiAZ.frontend.desktop.widgets.views import MiAZColumnViewWorkspace
from MiAZ.frontend.desktop.widgets.configview import MiAZCountries, MiAZGroups, MiAZPurposes, MiAZPeopleSentBy, MiAZPeopleSentTo
from MiAZ.backend.status import MiAZStatus

Configview = {}
Configview['Country'] = MiAZCountries
Configview['Group'] = MiAZGroups
Configview['Purpose'] = MiAZPurposes
Configview['SentBy'] = MiAZPeopleSentBy
Configview['SentTo'] = MiAZPeopleSentTo
Configview['Date'] = Gtk.Calendar

# The Review toggle's icon, the same one the main window builds it with.
REVIEW_ICON = 'io.github.t00m.MiAZ-rename-symbolic'


def pick_date_preset(current_index, item_dates, presets):
    """Choose the date preset to select so the workspace is not shown empty.

    `presets` is the dropdown list, in order, of `(kind, start, end)` where kind
    is 'bounded', 'future', 'all' or 'year' (a calendar year, never picked
    automatically); `start`/`end` are inclusive `datetime.date`
    bounds for 'bounded' and `None` otherwise. `item_dates` is a list of
    `datetime.date`, one per document. `current_index` is the selected preset.

    If the current preset already contains a document it is kept. Otherwise the
    presets are walked from `current_index` towards wider windows (the bounded
    chain is nested, so the nearest non-empty preset is always wider), skipping
    any 'future' preset, and the first 'bounded' preset that contains a document
    is returned. If none does, the 'all' preset is returned when it has
    documents. When nothing matches (empty repository) `current_index` is
    returned unchanged.
    """
    def contains(preset):
        kind, start, end = preset
        if kind == 'year':
            return False
        if kind == 'all':
            return bool(item_dates)
        if kind == 'future':
            return start is not None and any(d >= start for d in item_dates)
        return any(start <= d <= end for d in item_dates)

    if not presets or not (0 <= current_index < len(presets)):
        return current_index
    if contains(presets[current_index]):
        return current_index
    all_index = None
    for i in range(current_index, len(presets)):
        kind = presets[i][0]
        if kind in ('future', 'year'):
            continue
        if kind == 'all':
            all_index = i
            continue
        if contains(presets[i]):
            return i
    if all_index is not None and contains(presets[all_index]):
        return all_index
    return current_index




# The columns that give way when the Details table gets narrow, in the order
# they go: below each width (sp) its columns are hidden, together with those of
# every wider step. The widths are what the remaining columns need with
# ordinary values in them, measured rather than computed. Keys are column
# chooser keys: a view attribute, or 'extra-<name>' for a column added with
# add_column. Concept is never listed, so it always stays.
COLUMN_FIT_STEPS = (
    (1000, ('extra-oikos-amount', 'extra-notes', 'extra-projects')),
    (830, ('column_sentby',)),
    (700, ('column_sentto',)),
    (570, ('column_icon_type',)),
    (520, ('column_flag', 'column_country')),
    (440, ('column_group',)),
    (350, ('column_purpose',)),
    (260, ('column_date',)),
)


def columns_fitted_out(level):
    """The column keys hidden at a fit level (0 hides none)."""
    hidden = set()
    for _width, keys in COLUMN_FIT_STEPS[:max(0, level)]:
        hidden.update(keys)
    return hidden


class MiAZWorkspace(Gtk.Box):
    """Workspace"""
    __gtype_name__ = 'MiAZWorkspace'
    __gsignals__ = {
        "workspace-loaded":  (GObject.SignalFlags.RUN_LAST, None, ()),
        "workspace-view-updated": (GObject.SignalFlags.RUN_LAST, None, ()),
        "workspace-view-selection-changed": (GObject.SignalFlags.RUN_LAST, None, ()),
        "workspace-view-filtered": (GObject.SignalFlags.RUN_LAST, None, ()),
    }
    _workspace_filters = {}
    _num_selected_items = 0
    _num_displayed_items = 0
    _num_total_items = 0
    workspace_loaded = False
    _drop_target_css_installed = False
    selected_items = []
    dates = {}
    cache = {}
    uncategorized = False
    pending = False

    def __init__(self, app):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.log = MiAZLog('MiAZ.Workspace')
        self.log.debug("Initializing widget Workspace!!")
        self.app = app
        self.config = self.app.get_config_dict()
        self._repo_switch_signals = {}
        # Views a plugin registered, as name -> (icon_name, label). Needed
        # before the toolbar is built: rebuilding it walks this.
        self._extra_views = {}
        # Armed by _update_preview so a burst of selection changes renders once.
        self._preview_debounce_id = 0
        self._finish_config_done = False
        self._clearing_filters = False
        self._updating_dropdowns = False
        self._filter_in_progress = False
        self._dropdown_update_pending = False
        # Same idea for the filter tag banner: one user action reaches
        # _update_filter_tags up to six times, and each pass throws the chips
        # away and builds them again.
        self._filter_tags_pending = False
        # Must exist before _setup_logic(), which builds the date presets and
        # reads these. The presets encode absolute days derived from "now";
        # _date_presets_day tracks the day they were built for (so update() can
        # rebuild them on rollover) and _sid_date_selected lets the rebuild block
        # re-entry via the selection signal.
        self._date_presets_day = None
        # The calendar years listed before "All documents", newest first.
        self._date_years = []
        self._sid_date_selected = None
        # Armed at load / repo switch / rollover so _apply_parse_results picks the
        # nearest non-empty date preset once (never overriding a manual choice).
        self._auto_date_pending = False
        # What the view is filtered by. Rebuilt from the filter widgets once per
        # pass by _read_query, then read per item by _do_filter_view_main. Set
        # before the setup calls below, which install the filter and can run it.
        self._review = False
        self._query = DocumentQuery()
        self._query_hooks = {}
        # An explicit list of documents to show, put there by something that
        # already worked out which ones matter: a health check, a plugin.
        self._only_ids = None
        self._only_label = ''
        # Set while a duplicate scan is in flight for a caller that asked for
        # the view in copy order: the sorter reads the map, so it waits.
        self._sort_by_duplicates_pending = False
        # Holds back refreshes while something does bulk work, and coalesces
        # them into one when the last holder releases. See suspend_updates().
        self._gate = UpdateGate(self.update)
        # True from the moment a scan is handed to a worker until its result
        # comes back. Guards re-entry only; it is not a global app state.
        self._scan_in_flight = False
        self._setup_workspace()
        self._setup_logic()
        self._was_pending = None
        self._update_pending = False
        self._update_timeout_id = None
        # Set by the incremental handler so the trailing full re-scan is skipped
        # when a per-file update already covered the change.
        self._skip_next_full_update = False

        # Allow plug-ins to make their job
        self.connect('workspace-view-updated', self._on_filter_selected)
        self.app.connect('application-started', self._on_finish_configuration)
        self.app.connect('application-finished', self._on_application_finished)
        self.connect('workspace-loaded', self._on_loaded)
        self.connect('workspace-view-filtered', self._update_filter_tags)
        self.connect('workspace-view-updated', self._update_filter_tags)

    def _on_loaded(self, *args):
        pass

    def initialize_caches(self):
        repo = self.app.get_service('repo')

        if repo.conf is None:
            return
        self.fcache = os.path.join(repo.conf, 'cache.json')
        self.app.get_service('index').invalidate_cache()
        self.log.debug("Caches initialized")

    def _on_config_used_updated(self, config, changed):
        """Drop the description cache entries for the keys that changed.

        Renaming one country used to clear the whole cache, so every document
        in the view had its six field descriptions rebuilt. The signal now says
        which keys moved, and only those go.

        'changed' is None when the config could not read its previous contents,
        which is the one case that still has to clear everything.
        """
        index = self.app.get_service('index')
        if changed is None:
            index.invalidate_cache()
            return
        model = getattr(config, 'model', None)
        name = getattr(model, '__gtype_name__', None)
        if name is None:
            index.invalidate_cache()
            return
        for key in changed:
            index.invalidate_cache(name, key)

    def _setup_logic(self):
        actions = self.app.get_service('actions')
        util = self.app.get_service('util')
        repository = self.app.get_service('repo')

        # Dropdowns data loading
        dropdowns = self.app.get_widget('ws-dropdowns')

        ## Date dropdown
        i_type = Date.__gtype_name__
        dd_date = dropdowns[i_type]
        # On the first build this selects the period the repository opens on.
        self._update_dropdown_date()
        self._sid_date_selected = dd_date.connect("notify::selected-item", self.update)

        ## Rest of dropdowns
        # Only the selection signal. The sidebar owns 'ws-dropdowns' and fills
        # all five from the configuration on 'repository-switch-finished',
        # which switch_finish emits a few lines after it builds this page, so
        # filling them here as well did the same work twice at startup.
        #
        # No 'used-updated' connection either. It ran dropdown_populate for
        # every vocabulary change, and the debounced update that the same
        # signal starts ends in _update_dropdowns_after_filter, which rebuilds
        # these models from the filter and lands last. The config fill was
        # always overwritten.
        for item_type in [Country, Group, SentBy, Purpose, SentTo]:
            i_type = item_type.__gtype_name__
            dropdown = dropdowns[i_type]
            dropdown.connect("notify::selected-item", self._on_filter_selected)

        # Connect Watcher service. 'repository-changed' carries the changed path
        # for a targeted, incremental update; 'repository-updated' is the full
        # re-scan, kept as the safety net and skipped when the incremental path
        # already handled the change.
        watcher = self.app.get_service('watcher')
        watcher.connect('repository-changed', self._on_repository_item_changed)
        watcher.connect('repository-updated', self._on_workspace_update)

        # The index turns a filesystem event into store operations. A full
        # reload emits 'index-loaded' instead, so this never double-applies.
        index = self.app.get_service('index')
        index.connect('index-changed', self._on_index_changed)
        index.connect('duplicates-scanned', self._on_duplicates_scanned)

        # Connect Repository
        repository = self.app.get_service('repo')
        repository.connect('repository-switched', self._update_dropdowns)
        # Marking a repository remote takes views away; unmarking is the only
        # way back, so it has to land without a restart.
        repository.connect('remote-changed', self._on_remote_changed)
        repository.connect('date-preset-changed', self._on_date_preset_changed)

        # Observe config changes
        for node in self.config:
            self.config[node].connect('used-updated', self._on_config_used_updated)

        # Trigger events
        self._do_connect_filter_signals()
        self.workspace_loaded = True

    def _on_finish_configuration(self, *args):
        self.log.debug("Finishing loading workspace")
        window = self.app.get_widget('window')
        window.present()
        if not self._finish_config_done:
            self._finish_config_done = True
            srvutl = self.app.get_service('util')
            srvutl.connect('filename-renamed', self._schedule_update)
            srvutl.connect('filename-deleted', self._schedule_update)
            srvutl.connect('filename-added', self._schedule_update)
        # Every switch reaches here: switch_start emits 'application-started'
        # once the new repository is loaded and its caches are fresh, which is
        # the only point where reconnecting to the configurations picks up the
        # new objects rather than the ones being replaced. Listening to
        # 'repository-switch-started' instead would run this before the swap.
        self._on_repo_switch()
        self.emit('workspace-loaded')
        # Last, so the views of the plugins are there too.
        self._restore_view()

    def _on_repo_switch(self, *args):
        self.selected_items = []
        # A fresh repository (also the initial load) opens on its own period.
        # When that holds no documents, the next parse picks the nearest longer
        # one that does, instead of showing an empty workspace.
        dd_date = self.app.get_widget('ws-dropdowns')[Date.__gtype_name__]
        with dd_date.handler_block(self._sid_date_selected):
            dd_date.set_selected(self._date_opening_position(dd_date))
        self._auto_date_pending = True
        self.update()
        for node in self.config:
            if node in self._repo_switch_signals:
                prev_obj, sid_used, sid_avail = self._repo_switch_signals[node]
                if prev_obj is self.config[node]:
                    prev_obj.disconnect(sid_used)
                    prev_obj.disconnect(sid_avail)
            sid_used = self.config[node].connect('used-updated', self._schedule_update)
            sid_avail = self.config[node].connect('available-updated', self._schedule_update)
            self._repo_switch_signals[node] = (self.config[node], sid_used, sid_avail)

    def _update_dropdowns(self, *args):
        actions = self.app.get_service('actions')
        dropdowns = self.app.get_widget('ws-dropdowns')
        for item_type in [Country, Group, SentBy, Purpose, SentTo]:
            i_type = item_type.__gtype_name__
            config = self.config[i_type]
            actions.dropdown_populate(  config=config,
                                    dropdown=dropdowns[i_type],
                                    item_type=item_type,
                                    any_value=True,
                                    none_value=False)

    def _on_workspace_update(self, *args):
        # The watcher emits 'repository-changed' (handled incrementally) right
        # before this full-refresh signal. If the incremental path fully applied
        # the change, skip the O(N) re-scan; otherwise fall back to it.
        if self._skip_next_full_update:
            self._skip_next_full_update = False
            return
        self._schedule_update()

    def _schedule_update(self, *args):
        """Debounce rapid update requests into a single deferred execution."""
        self._update_pending = True
        if self._update_timeout_id is None:
            self._update_timeout_id = GLib.timeout_add(100, self._flush_update)

    def _flush_update(self):
        """Execute pending update if one was scheduled."""
        self._update_timeout_id = None
        if self._update_pending:
            self._update_pending = False
            self.update()
        return False

    def _on_repository_item_changed(self, watcher, path, other, event):
        """Apply a single-file change without re-scanning the whole repository.

        Sets the skip flag only when the change was fully applied, so the
        trailing 'repository-updated' full re-scan (which does a complete
        splice-replace) is skipped. On any doubt it does nothing and lets that
        full re-scan produce the correct view, so an imperfect incremental path
        can never corrupt the list, only cost a redundant re-scan.
        """
        try:
            if self._apply_incremental(path, other, event):
                self._skip_next_full_update = True
        except Exception as error:
            self.log.warning(f"Incremental update failed for '{path}': {error}")

    def _apply_incremental(self, path, other, event):
        """Return True if the single-file change was fully applied to the view.

        The index decides what the change means; this only translates its
        operations into store splices.
        """
        repository = self.app.get_service('repo')
        if repository.conf is None or repository.docs is None:
            return False

        index = self.app.get_service('index')
        return index.apply_change(path, event, other=other)

    def _on_index_changed(self, index, ops):
        """Translate the index operations into store splices."""
        splices = []
        for action, payload in ops:
            if action == 'remove':
                splices.append(('remove', _ItemRef(id=payload)))
                self._num_total_items = max(0, self._num_total_items - 1)
            else:
                splices.append((action, payload))
                if action == 'add':
                    self._num_total_items += 1
        self.view.update_incremental(splices)
        self._publish_concepts(index)
        self._update_duplicate_column()
        self.emit('workspace-view-updated')

    def _on_duplicates_scanned(self, index, *args):
        """Show the column when there is something in it, and redraw.

        refilter re-binds every visible row, which is what re-runs the
        duplicate column's bind, so the visibility is decided after it: the
        filter is what says which rows the column would have to mark.
        """
        self.view.refilter()
        self._update_duplicate_column()
        if self._sort_by_duplicates_pending:
            self._sort_by_duplicates_pending = False
            self._sort_by_duplicates()

    def _update_duplicate_column(self):
        """Show the copy column only when a document on screen has a twin.

        Two things have to hold, and each one was a way to leave the column
        standing empty.

        The map has to be fresh. Every workspace update reloads the index,
        which invalidates it, and the column binds each cell from the map, so
        over a stale one it draws nothing at all.

        A document on screen has to have a twin. The map covers the whole
        repository, so asking it whether anything anywhere has one keeps the
        column over a filtered list where none of the rows do. That is what
        MiAZDoctor's Show left behind: a finding that is not about duplicates
        lists documents with no twins.
        """
        column = getattr(self.view, 'column_duplicate', None)
        if column is None:
            return
        index = self.app.get_service('index')
        if index is None or index.duplicates_stale() or not index.duplicates_of_any():
            column.set_visible(False)
            return
        model = self.view.cv.get_model()
        for position in range(len(model)):
            item = model.get_item(position)
            if item is not None and index.duplicates_of(item.id):
                column.set_visible(True)
                return
        column.set_visible(False)

    def is_loaded(self):
        return self.workspace_loaded

    def unselect_items(self):
        self.selected_items = []

    def update_dropdown_filter(self, config, changed, item_type):
        """Fill one sidebar dropdown from the configuration.

        Nothing in core connects this any more, see _setup_logic. Kept because
        it works and a plugin that changes a vocabulary behind MiAZ's back can
        use it to show the result without waiting for a full update.
        """
        # 'changed' is the key set the config signal carries. Repopulating reads
        # the whole file, so it is not needed here.
        actions = self.app.get_service('actions')
        dropdowns = self.app.get_widget('ws-dropdowns')
        i_type = item_type.__gtype_name__
        actions.dropdown_populate(  config=config,
                                    dropdown=dropdowns[i_type],
                                    item_type=item_type,
                                    any_value=True,
                                    none_value=False)

    def show_pending_documents(self, *args):
        if self._clearing_filters:
            # Somebody is writing the whole filter state (a saved search, an
            # explicit list) and set the toggle as part of it. Clearing the
            # filters here would undo what they just wrote; they refresh once
            # when they are done.
            return
        togglebutton = self.app.get_widget('workspace-togglebutton-pending-docs')
        self._review = togglebutton.get_active()

        # Clear filters
        sidebar = self.app.get_widget('sidebar')
        sidebar.clear_filters()

        # Show all documents in review mode. sidebar.clear_filters() already
        # triggered one full rescan; this only needs to change which date
        # range is visible, so the Date dropdown's rescan-triggering signal
        # is blocked here (its separate refilter-only signal stays connected
        # and applies the new range to the already-loaded items).
        i_type = Date.__gtype_name__
        dropdowns = self.app.get_widget('ws-dropdowns')
        if self._review:
            dd = dropdowns[i_type]
            model = dd.get_model()
            for i in range(model.get_n_items()):
                if model.get_item(i).id == 'All-All':
                    if self._sid_date_selected is not None:
                        dd.handler_block(self._sid_date_selected)
                    dd.set_selected(i)
                    if self._sid_date_selected is not None:
                        dd.handler_unblock(self._sid_date_selected)
                    break
        if self._review:
            self._scan_duplicates()

    def _scan_duplicates(self):
        """Mark documents whose bytes match another one, for review triage.

        Reads files, about 0.9s for 1336 documents, so it runs in a worker and
        only when something asks: review mode, or a caller wanting the copies
        told apart. A user who does neither pays nothing.

        Never on a remote repository: the scan reads every file in any same
        size group, measured at 222.5 MB on a 1322 document repository, and
        review mode starts it without being asked.
        """
        repository = self.app.get_service('repo')
        if repository is not None and repository.remote:
            self.log.debug("Duplicate scan skipped: the repository is remote")
            return False
        index = self.app.get_service('index')
        if index is None or not index.duplicates_stale():
            return False
        run_in_background(index.scan_duplicates,
                          on_error=lambda error: self.log.error(
                              f"Duplicate scan failed: {error}"),
                          name='workspace-duplicates')
        return True

    def show_duplicates(self):
        """Say which of the documents on screen are copies of which.

        A list of copies is not usable until the copies are told apart, and
        the answer is a column that is hidden until something has been
        scanned. This scans if the map is stale and puts the view in copy
        order, so a group's members sit next to each other; the column marks
        them and its tooltip names the twins.

        The sort waits for the scan when there is one, because the sorter
        reads the map and would otherwise order the rows against an empty one.
        """
        index = self.app.get_service('index')
        if index is None:
            return
        self.show_view('details')
        if self._scan_duplicates():
            self._sort_by_duplicates_pending = True
            return
        self._sort_by_duplicates()

    def _sort_by_duplicates(self):
        """Order the view by the copy column, groups first.

        The column is not forced visible here. It used to be, which overrode
        the check in _on_duplicates_scanned two lines after it had run and
        showed an empty column whenever the shown documents had no twins.
        """
        column = getattr(self.view, 'column_duplicate', None)
        if column is None or column.get_sorter() is None:
            return
        self._update_duplicate_column()
        self.view.cv.sort_by_column(column, Gtk.SortType.ASCENDING)

    def _update_dropdown_date(self):
        util = self.app.get_service('util')
        dropdowns = self.app.get_widget('ws-dropdowns')
        dd_date = dropdowns[Date.__gtype_name__]
        dt2str = util.datetime_to_string
        now = datetime.now().date()
        model_filter = dd_date.get_model()
        model_sort = model_filter.get_model()
        model = model_sort.get_model()

        # Preserve the selected preset across the rebuild by its title: the key
        # encodes the day and changes when the day rolls over, so it cannot be
        # matched by key. Block update() while the model is torn down and rebuilt
        # so the transient empty selection does not re-enter the filter pass.
        selected = dd_date.get_selected_item()
        selected_title = selected.title if selected is not None else None
        if self._sid_date_selected is not None:
            dd_date.handler_block(self._sid_date_selected)

        model.remove_all()

        # Each entry carries a stable token as well as its resolved range. The
        # id holds today's dates and the title is translated, so the token is
        # the only thing that still identifies an entry tomorrow, or in another
        # language. set_query() writes a query back to this dropdown by token.
        #
        # What a token means and what it is called live in backend/query.py, so
        # the sidebar and anything else asking cannot drift apart.
        titles = preset_titles()
        for token in DATE_PRESETS:
            if token == DATE_PRESET_ALL:
                continue
            ll, ul = resolve_preset(token, now, util)
            model.append(Date(id=f"{dt2str(ll)}-{dt2str(ul)}", title=titles[token],
                              preset=token))

        # One entry per calendar year the repository holds: "everything from
        # 2025" for the tax advisor, which the relative presets cannot say.
        for year in self._date_years:
            token = year_preset(year)
            ll, ul = resolve_preset(token, now, util)
            model.append(Date(id=f"{dt2str(ll)}-{dt2str(ul)}", title=str(year),
                              preset=token))

        ## All documents
        model.append(Date(id="All-All", title=titles[DATE_PRESET_ALL],
                          preset=DATE_PRESET_ALL))

        self._date_presets_day = now

        # Reselect the same preset by title, then unblock update(). With
        # nothing selected yet (the first load) it is the period the repository
        # opens on.
        target = self._date_opening_position(dd_date)
        if selected_title is not None:
            for i in range(model.get_n_items()):
                if model.get_item(i).title == selected_title:
                    target = i
                    break
        dd_date.set_selected(target)
        if self._sid_date_selected is not None:
            dd_date.handler_unblock(self._sid_date_selected)

        # The presets were (re)built (initial load or a day/month rollover): let
        # the next parse pick the nearest non-empty preset if the default is now
        # empty.
        self._auto_date_pending = True

    def _date_opening_position(self, dropdown):
        """Where the period the repository opens on is in the Date dropdown."""
        return self._date_position(dropdown, self.app.get_service('repo').date_preset)

    def _date_all_position(self, dropdown):
        """Where "All documents" is in the Date dropdown."""
        return self._date_position(dropdown, DATE_PRESET_ALL)

    @staticmethod
    def _date_position(dropdown, token):
        """Where a preset is in the Date dropdown (0 if it is not)."""
        model = dropdown.get_model() if dropdown is not None else None
        if model is None:
            return 0
        for pos in range(model.get_n_items()):
            if getattr(model.get_item(pos), 'preset', None) == token:
                return pos
        return 0

    def _setup_columnview(self):
        frame = Gtk.Frame()
        self.view = MiAZColumnViewWorkspace(self.app)
        self.app.add_widget('workspace-view', self.view)
        self._install_list_shortcuts(self.view.cv, 'workspace-shortcut-controller')
        # Documents can be dragged out of the list into another application.
        # On the column view itself, so a drag started anywhere in a row works
        # rather than only over one column.
        install_for_workspace_selection(self.view.cv, self.app,
                                        'workspace-view-drag-source')
        self.view.add_css_class('monospace')
        self._workspace_filters['main'] = self._do_filter_view_main
        self._query_undated = None
        self._query_undated_source = None
        self.view.set_filter(self._do_filter_view)
        frame.set_child(self.view)

        # Columns give way, in COLUMN_FIT_STEPS order, as the table gets
        # narrower. The bin measures the table itself rather than the window,
        # so an open sidebar or preview counts too.
        fit = Adw.BreakpointBin()
        fit.set_size_request(160, 120)
        fit.set_child(frame)
        self._column_fit_breakpoints = []
        # {chooser key: shown by choice}, and the keys the width hides now.
        self._column_wanted = {}
        self._column_fitted_out = set()
        for width, _keys in COLUMN_FIT_STEPS:
            breakpoint_ = Adw.Breakpoint.new(
                Adw.BreakpointCondition.parse(f'max-width: {width}sp'))
            fit.add_breakpoint(breakpoint_)
            self._column_fit_breakpoints.append(breakpoint_)
        fit.connect('notify::current-breakpoint', self._on_column_fit_changed)
        self.app.add_widget('workspace-column-fit', fit)
        return fit

    def _install_list_shortcuts(self, widget, widget_key):
        """The bare keys, on a list of documents rather than on the window.

        Return, F2, Delete and Ctrl+A are what a file manager uses, and they
        are also what a text entry uses. LOCAL scope means they fire only
        while this list, or something inside it, has focus, so Delete cannot
        remove documents while somebody is typing in the sidebar search.

        The accelerators come from the registry, so the four keys are written
        down in exactly one place, the same place the Keyboard Shortcuts
        window reads.
        """
        registry = self.app.get_service('shortcuts')
        if registry is None:
            return
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.LOCAL)
        for binding in registry.bindings(scope=SHORTCUT_LIST):
            trigger = Gtk.ShortcutTrigger.parse_string(binding.accelerator)
            if trigger is None:
                self.log.warning(f"'{binding.accelerator}' is not a trigger "
                                 f"GTK can read, so '{binding.action}' has "
                                 "no key on the document list")
                continue
            action = Gtk.NamedAction.new(f'app.{binding.action}')
            controller.add_shortcut(Gtk.Shortcut.new(trigger, action))
        widget.add_controller(controller)
        self.app.add_widget(widget_key, controller)

    def register_filter_view(self, name: str, callback):
        registered = False
        if name not in self._workspace_filters:
            self._workspace_filters[name] = callback
            self.log.debug(f"Added new workspace filter: {name}")
            registered = True
        else:
            self.log.error(f"Workspace filter {name} already registered. Skip.")
        return registered

    def unregister_filter_view(self, name):
        unregistered = False
        if name in self._workspace_filters:
            del(self._workspace_filters[name])
            unregistered = True
        else:
            self.log.error(f"Workspace filter {name} was not registered. Skip.")
        return unregistered

    def _setup_workspace(self):
        # ViewStack for workspace-internal pages
        self._stack = Adw.ViewStack()
        self._stack.set_hexpand(True)
        self._stack.set_vexpand(True)
        # Size to the page being shown, not to the widest page there is. A
        # homogeneous stack asked every page how wide it wanted to be, so one
        # plugin page wanting 519px set the floor for the whole window and
        # made a narrow window impossible.
        self._stack.set_hhomogeneous(False)
        self._stack.set_vhomogeneous(False)

        # Documents page. Details, Grid and Timeline are three shapes of the
        # same documents under the same filters, so they are buttons on a
        # toolbar inside this one page rather than tabs of their own: a tab
        # says "somewhere else", and none of them is somewhere else.
        frmView = self._setup_columnview()
        self._view_stack = Gtk.Stack()
        self._view_stack.set_hexpand(True)
        self._view_stack.set_vexpand(True)
        self._view_stack.set_hhomogeneous(False)
        self._view_stack.set_vhomogeneous(False)
        self._view_stack.add_named(frmView, 'details')

        grid = MiAZGridView(self.app)
        self._view_stack.add_named(grid, 'grid')
        self.app.add_widget('workspace-grid', grid)

        timeline = MiAZTimelineView(self.app)
        self._view_stack.add_named(timeline, 'timeline')
        self.app.add_widget('workspace-timeline', timeline)

        conversation = MiAZConversationView(self.app)
        self._view_stack.add_named(conversation, 'conversation')
        self.app.add_widget('workspace-conversation', conversation)
        filenames = MiAZFilenamesView(self.app)
        self._view_stack.add_named(filenames, 'filenames')
        self.app.add_widget('workspace-filenames', filenames)
        calendar_view = MiAZCalendarView(self.app, workspace=self)
        self._view_stack.add_named(calendar_view, 'calendar')
        self.app.add_widget('workspace-calendar', calendar_view)

        # The keys of the document list, on the other views that select.
        for name, listing in (('grid', grid.gridview),
                              ('timeline', timeline.listview),
                              ('conversation', conversation.thread),
                              ('filenames', filenames.listview)):
            self._install_list_shortcuts(listing, f'workspace-shortcut-controller-{name}')

        # What each view name shows. Details is a plain column view with no
        # set_active, so nothing is driven for it.
        self._views = {'details': None, 'grid': grid, 'timeline': timeline,
                       'conversation': conversation, 'filenames': filenames,
                       'calendar': calendar_view}

        self._view_stack.set_visible_child_name('details')
        self._view_stack.connect('notify::visible-child-name', self._on_view_changed)

        # With no documents to show, a status page takes the place of the
        # views and the toolbar is hidden. The page has its own Add button and
        # stays a drop target. It used to replace the whole workspace with a
        # page that had no buttons, so an empty repository could not add one.
        self._empty_page = self.app.add_widget('workspace-empty', MiAZPageNotFound(self.app))
        self._content_stack = Gtk.Stack()
        self._content_stack.set_hexpand(True)
        self._content_stack.set_vexpand(True)
        self._content_stack.set_hhomogeneous(False)
        self._content_stack.set_vhomogeneous(False)
        self._content_stack.add_named(self._view_stack, 'views')
        self._content_stack.add_named(self._empty_page, 'empty')
        self._content_stack.set_visible_child_name('views')
        self.connect('workspace-view-updated', self._update_empty_page)
        self.connect('workspace-view-filtered', self._update_empty_page)

        page_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, vexpand=True)
        self._view_toolbar = self._setup_view_toolbar_fit()
        # Shown while the user works on a project (services/projects.py).
        banner = Adw.Banner(button_label=_('Stop'))
        page_content.append(self.app.add_widget('workspace-project-banner', banner))
        page_content.append(self._view_toolbar)
        # Both bars on top: what is on screen, then what acts on it.
        # The main window labels the Actions bar, so it does the restyling.
        page_content.append(self.app.add_widget(
            'workspace-selection-bar-fit',
            MiAZFitBin(self._setup_selection_bar(), self._restyle_actions_bar)))
        page_content.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        page_content.append(self._content_stack)
        documents_page = self._stack.add_titled(page_content, 'workspace-default', _('Documents'))
        documents_page.set_icon_name('io.github.t00m.MiAZ-documents-symbolic')
        self._setup_drop_target(page_content)

        # Browser page. Hidden from the view switcher when no plugin registers a
        # page to load, so only the Documents tab shows in that case.
        browser_widget = MiAZBrowserPage(self.app)
        browser_page = self._stack.add_titled(browser_widget, 'workspace-browser', _('Browser'))
        browser_page.set_icon_name('io.github.t00m.MiAZ-webbrowser-symbolic')
        self.app.add_widget('workspace-browser', browser_widget)
        self._browser_page = browser_page
        browser_page.set_visible(browser_widget.has_pages())
        browser_widget.connect('pages-updated', self._on_browser_pages_updated)

        # InlineViewSwitcher
        self._switcher = self.app.get_widget('workspace-view-switcher')
        if self._switcher is not None:
            self._switcher.set_stack(self._stack)

        # Preview comes up from the bottom, not in from the side: a phone has
        # height to spare and no width, and a document list needs its columns.
        # Not modal, so the list stays usable and the preview follows the row
        # being clicked instead of blocking it.
        preview = MiAZDocPreview(self.app)
        self.app.add_widget('workspace-preview', preview)
        sheet = Adw.BottomSheet()
        sheet.set_hexpand(True)
        sheet.set_vexpand(True)
        sheet.set_modal(False)
        sheet.set_can_close(True)
        sheet.set_show_drag_handle(True)
        sheet.set_open(False)
        sheet.set_content(self._stack)
        sheet.set_sheet(preview)
        self.app.add_widget('workspace-preview-sheet', sheet)
        sheet.connect('notify::open', self._on_preview_open_changed)
        preview.connect('close-requested', lambda *_a: sheet.set_open(False))
        self.connect('workspace-view-selection-changed', self._update_preview)

        self.append(self._setup_filter_tags_bar())
        self.append(sheet)
        self.set_default_columnview_attrs()
        self.add_css_class('toolbar')
        self._stack.connect('notify::visible-child-name', self._on_stack_page_changed)
        self._on_stack_page_changed(self._stack, None)

    # The columns the View menu offers, in the order the table shows them.
    _COLUMNS = (
        ('column_date', _('Date')),
        ('column_country', _('Country')),
        ('column_flag', _('Flag')),
        ('column_icon_type', _('Type')),
        ('column_group', _('Group')),
        ('column_purpose', _('Purpose')),
        ('column_subtitle', _('Concept')),
        ('column_sentby', _('Sent by')),
        ('column_sentto', _('Sent to')),
        ('column_extension', _('Extension')),
    )

    # The shapes the documents can be shown in: stack name, icon, label.
    # Standard view icons, not the application icon and a magnifier: the
    # buttons have to say list, grid and chronology at a glance.
    # The views MiAZ ships. A plugin adds its own through add_view, and the
    # registry below is what every other part of this file walks.
    _BUILTIN_VIEWS = (
        ('details', 'view-list-symbolic', _('Details')),
        ('grid', 'view-grid-symbolic', _('Grid')),
        ('timeline', 'view-continuous-symbolic', _('Timeline')),
        ('conversation', 'mail-send-receive-symbolic', _('Conversations')),
        ('filenames', 'text-x-generic-symbolic', _('Filenames')),
        ('calendar', 'x-office-calendar-symbolic', _('Calendar')),
    )

    # Views that render one thumbnail per bound row, and bound is not visible:
    # GTK keeps a buffer well past the screen. Measured on a 1322 document
    # repository, opening the grid reads 386.8 MB. They are unreachable while
    # the repository is marked remote. The other views read nothing but the
    # index, so they stay.
    _REMOTE_DISABLED_VIEWS = ('grid',)

    def _setup_view_toolbar_fit(self):
        """The Show bar, showing icons only while its text does not fit."""
        # The bar is built first, and building it asks for the bin.
        self._toolbar_fit = None
        bar = self.app.add_widget('workspace-toolbar', self._setup_view_toolbar())
        self._toolbar_fit = self.app.add_widget(
            'workspace-toolbar-fit', MiAZFitBin(bar, self._restyle_show_bar))
        return self._toolbar_fit

    def _queue_toolbar_fit(self):
        """Call after changing what the Show bar holds."""
        if self._toolbar_fit is not None:
            self._toolbar_fit.queue_fit()

    def _setup_view_toolbar(self):
        """The toolbar above the documents.

        Views on the left, what acts on the documents in the middle, and what
        belongs to the current view on the right. The middle is filled by the
        main window, which owns those actions, and by plugins.
        """
        bar = Gtk.CenterBox()
        bar.set_margin_top(6)
        bar.set_margin_start(6)
        bar.set_margin_end(6)
        # The gap that keeps the toolbar off the documents underneath it.
        bar.set_margin_bottom(6)
        linked = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        linked.add_css_class('linked')
        self._view_buttons = {}
        # Buttons that belong to one plugin view: its name -> the button.
        self._view_controls = {}
        # Kept so a view added later joins the same radio group and the same box.
        self._view_button_group = None
        self._view_button_box = linked
        self._rebuild_view_buttons()
        # The Review toggle sits next to the views: it is another way of
        # choosing which documents are on screen. The main window makes it
        # and moves it here, the way it does with the document actions.
        start = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self._bar_captions = []
        start.append(self._bar_caption(_('Show')))
        start.append(linked)
        # An explicit list of documents (Repository health's Show, for one)
        # has no control in the sidebar, so its tag lives here, next to the
        # views: it says what is on screen, which is what this bar is for.
        shown = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        shown.set_valign(Gtk.Align.CENTER)
        shown.set_visible(False)
        start.append(shown)
        self._shown_list_box = shown
        self.app.add_widget('workspace-shown-list', shown)
        bar.set_start_widget(start)
        self.app.add_widget('workspace-view-buttons', linked)
        self.app.add_widget('workspace-toolbar-start', start)

        # What acts on the selected documents. The main window packs its
        # buttons here and plugins reach it through 'headerbar-right-box'.
        center = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        center.set_halign(Gtk.Align.CENTER)
        bar.set_center_widget(center)
        self.app.add_widget('workspace-toolbar-center', center)

        # What belongs to the view being shown: columns for Details, page size
        # for Grid. Only one of them is ever visible.
        end = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        end.set_halign(Gtk.Align.END)
        self._button_columns = self._setup_columns_menu()
        end.append(self._button_columns)
        grid = self.app.get_widget('workspace-grid')
        self._grid_controls = grid.get_size_controls()
        end.append(self._grid_controls)
        bar.set_end_widget(end)
        self.app.add_widget('workspace-toolbar-end', end)
        return bar

    def _restyle_actions_bar(self):
        mainwindow = self.app.get_widget('mainwindow')
        if mainwindow is not None:
            mainwindow.restyle_actions_bar()

    def _setup_selection_bar(self):
        """The bar under the views bar that holds every document action.

        Always shown. Add is on the left and needs no selection; the count,
        Clear and the actions on the selection (Open, Preview, Rename…, Copy
        names, More, Move to Trash) show only while something is selected.
        The views bar above it only says what is on screen. The main window fills
        the bar, and plugin buttons arrive through 'headerbar-right-box', which
        sits in the middle.
        """
        bar = Gtk.ActionBar()
        bar.add_css_class('miaz-selection-bar')
        # Packed before the start box, so the main window's Add, which it
        # prepends to that box, stays right of the caption.
        bar.pack_start(self._bar_caption(_('Actions')))
        start = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        clear = Gtk.Button(label=_('Clear'))
        clear.set_tooltip_text(_('Select nothing'))
        # Escape clears the filters, not the selection, so Clear has no key.
        clear.add_css_class('flat')
        clear.connect('clicked', self._on_select_none)
        start.append(clear)
        label = Gtk.Label()
        label.add_css_class('heading')
        start.append(label)
        bar.pack_start(start)
        center = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.set_center_widget(center)
        end = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.pack_end(end)
        self.app.add_widget('workspace-selection-bar', bar)
        self.app.add_widget('workspace-selection-start', start)
        self.app.add_widget('workspace-selection-clear', clear)
        self.app.add_widget('workspace-selection-label', label)
        self.app.add_widget('workspace-selection-center', center)
        self.app.add_widget('workspace-selection-end', end)
        return bar

    def _make_view_button(self, icon_name, label, name=None):
        """One view toggle, labelled the way the Show bar style says.

        Built-in views and the ones plugins add (Contacts, Income and
        expenses) go through here, so every view is named the same way.
        """
        button = Gtk.ToggleButton()
        button.miaz_label = label
        button.miaz_icon = icon_name
        barstyle.style_button(button, icon_name, label, self._show_bar_style())
        # Built-in views have Ctrl+1 to Ctrl+5; a plugin view has no key.
        srvsct = self.app.get_service('shortcuts')
        tooltip = srvsct.tooltip(label, f'view-{name}') if (srvsct and name) else label
        button.set_tooltip_text(tooltip)
        return button

    def _is_narrow(self):
        mainwindow = self.app.get_widget('mainwindow')
        return mainwindow is not None and mainwindow.get_property('narrow')

    def _show_bar_style(self):
        """The Show bar style in effect: icons only when there is no room for text."""
        if self._is_narrow() or (self._toolbar_fit is not None and self._toolbar_fit.compact):
            return barstyle.ICONS
        return barstyle.get_bar_style(self.app, barstyle.SHOW)

    def _bar_caption(self, text):
        """A small label naming what a bar holds: Show, Actions or Filtered by."""
        label = Gtk.Label(label=text)
        label.add_css_class('caption-heading')
        label.add_css_class('dim-label')
        label.set_width_chars(7)
        label.set_xalign(0)
        label.set_margin_start(6)
        self._bar_captions.append(label)
        return label

    def set_view_labels(self, show):
        """Show the bar captions when there is room, and restyle the view buttons."""
        # The captions are the first thing a phone-width window cannot afford.
        for caption in getattr(self, '_bar_captions', ()):
            caption.set_visible(show)
        self.apply_show_bar_style()

    def apply_show_bar_style(self):
        """Label the view buttons and Review as the Show bar style says."""
        self._restyle_show_bar()
        self._queue_toolbar_fit()

    def _restyle_show_bar(self):
        style = self._show_bar_style()
        for button in (*getattr(self, '_view_buttons', {}).values(),
                       *getattr(self, '_view_controls', {}).values()):
            label = getattr(button, 'miaz_label', None)
            if label is not None:
                barstyle.style_button(button, button.miaz_icon, label, style)
        self._label_review_button()

    def _setup_columns_menu(self):
        """The View menu: which columns the document table shows.

        One check item per column, kept in step with the column itself, so the
        menu always says what the table is actually doing.
        """
        menu = Gio.Menu.new()
        self._columns_menu = menu
        self._column_actions = {}
        # Columns a plugin added: name -> (column, action name).
        self._extra_columns = {}
        # Their cells on screen, for refresh_rows: name -> (factory, cells).
        self._extra_cells = {}
        self._extra_cell_handlers = {}
        saved = self._saved_columns()
        for name, title in self._COLUMNS:
            column = getattr(self.view, name, None)
            if column is None:
                continue
            wanted = bool(saved[name]) if name in saved else column.get_visible()
            action = Gio.SimpleAction.new_stateful(
                f'column-{name}', None, GLib.Variant.new_boolean(wanted))
            action.connect('change-state', self._on_column_toggled, column, name)
            self.app.add_action(action)
            self._column_actions[name] = action
            self._show_column(name, column, wanted)
            menu.append(title, f'app.column-{name}')
        button = Gtk.MenuButton()
        button.set_icon_name('view-more-symbolic')
        srvsct = self.app.get_service('shortcuts')
        text = _('Choose the columns to show')
        button.set_tooltip_text(srvsct.tooltip(text, 'columns-choose') if srvsct else text)
        button.add_css_class('flat')
        button.set_menu_model(menu)
        self.app.add_widget('workspace-button-columns', button)
        return button

    # App config key holding {column name: visible}. App scope, not per
    # repository: the same person wants the same columns everywhere.
    COLUMNS_CONFIG_KEY = 'workspace-columns'
    VIEW_CONFIG_KEY = 'workspace-view'

    def _saved_columns(self):
        appconf = self.app.get_config('App')
        saved = appconf.get(self.COLUMNS_CONFIG_KEY) if appconf is not None else None
        return saved if isinstance(saved, dict) else {}

    def _on_column_toggled(self, action, value, column, name=None):
        action.set_state(value)
        if name is None:
            column.set_visible(value.get_boolean())
            return
        self._show_column(name, column, value.get_boolean())
        appconf = self.app.get_config('App')
        if appconf is not None:
            saved = dict(self._saved_columns())
            saved[name] = value.get_boolean()
            appconf.set(self.COLUMNS_CONFIG_KEY, saved)

    def add_column(self, name, title, column, position=None):
        """Add a column to the document table, after the built-in ones.

        With position, it goes at that index instead (0 is first). It gets an
        entry in the column chooser like the columns MiAZ ships, so it can be
        hidden and shown the same way. Adding a name twice replaces the first
        column.
        """
        if name in self._extra_columns:
            self.remove_column(name)
        if position is None:
            self.view.cv.append_column(column)
        else:
            self.view.cv.insert_column(position, column)
        action_name = f'column-extra-{name}'
        saved = self._saved_columns()
        key = f'extra-{name}'
        wanted = bool(saved[key]) if key in saved else column.get_visible()
        action = Gio.SimpleAction.new_stateful(
            action_name, None, GLib.Variant.new_boolean(wanted))
        action.connect('change-state', self._on_column_toggled, column, key)
        self.app.add_action(action)
        self._columns_menu.append(title, f'app.{action_name}')
        self._extra_columns[name] = (column, action_name)
        self._track_extra_cells(name, column)
        self._show_column(key, column, wanted)
        self.log.debug(f"Workspace column added: {name}")

    def remove_column(self, name):
        """Take a column added with add_column away, with its chooser entry."""
        entry = self._extra_columns.pop(name, None)
        if entry is None:
            return
        column, action_name = entry
        self._untrack_extra_cells(name)
        getattr(self, '_column_wanted', {}).pop(f'extra-{name}', None)
        if column.get_column_view() is not None:
            self.view.cv.remove_column(column)
        detailed = f'app.{action_name}'
        for index in range(self._columns_menu.get_n_items()):
            value = self._columns_menu.get_item_attribute_value(
                index, Gio.MENU_ATTRIBUTE_ACTION, GLib.VariantType.new('s'))
            if value is not None and value.get_string() == detailed:
                self._columns_menu.remove(index)
                break
        self.app.remove_action(action_name)
        self.log.debug(f"Workspace column removed: {name}")

    def get_extra_columns(self):
        """The names of the columns plugins added."""
        return list(self._extra_columns)

    def _on_view_button_toggled(self, button, name):
        if button.get_active():
            self._view_stack.set_visible_child_name(name)

    def _on_view_button_clicked(self, _button, name):
        self._remember_view(name)

    def choose_view(self, name):
        """Show a view because the user asked for it, and open on it next time.

        show_view() alone remembers nothing: a click on a calendar day shows
        Details, which does not make Details the view the user prefers.
        """
        self._remember_view(name)
        self.show_view(name)

    def _remember_view(self, name):
        appconf = self.app.get_config('App')
        if appconf is not None and appconf.get(self.VIEW_CONFIG_KEY) != name:
            appconf.set(self.VIEW_CONFIG_KEY, name)

    def _restore_view(self):
        """Show the view the user chose last, when it exists here.

        A view of a plugin this repository does not use is skipped, and
        show_view() turns one a remote repository cannot have into Details.
        Neither forgets the choice.
        """
        appconf = self.app.get_config('App')
        name = appconf.get(self.VIEW_CONFIG_KEY) if appconf is not None else None
        if name in self._views:
            self.show_view(name)

    def get_view_stack(self):
        return self._view_stack

    def get_current_view(self):
        return self._view_stack.get_visible_child_name()

    def view_shows_documents(self):
        """Whether the view on screen shows documents that can be selected.

        A view that does not (the calendar) says so with a `shows_documents`
        attribute set to False.
        """
        widget = self._views.get(self.get_current_view())
        return getattr(widget, 'shows_documents', True)

    def _rebuild_view_buttons(self, keep=None):
        """Build one toggle per view the repository allows.

        Called again whenever the remote flag moves, so marking or unmarking a
        repository takes effect on the next frame rather than the next run.
        Views a plugin added are rebuilt too: they are not ours to judge, so
        they are never disabled, but dropping their buttons on a rebuild would
        take them away for good.
        """
        for button in list(self._view_buttons.values()):
            self._view_button_box.remove(button)
        self._view_buttons = {}
        repository = self.app.get_service('repo')
        remote = repository is not None and repository.remote
        definitions = list(self._BUILTIN_VIEWS)
        definitions += [(name, icon, label)
                        for name, (icon, label) in self._extra_views.items()]
        first = None
        for name, icon_name, label in definitions:
            if remote and name in self._REMOTE_DISABLED_VIEWS:
                continue
            button = self._make_view_button(icon_name, label, name)
            if first is None:
                first = button
            else:
                button.set_group(first)
            button.connect('toggled', self._on_view_button_toggled, name)
            button.connect('clicked', self._on_view_button_clicked, name)
            self._view_buttons[name] = button
            self._view_button_box.append(button)
        self._view_button_group = first
        wanted = keep if keep in self._view_buttons else 'details'
        self._view_buttons[wanted].set_active(True)
        self._queue_toolbar_fit()

    def _on_remote_changed(self, _repository, _remote):
        """Rebuild the toolbar and leave the user on a view that still exists."""
        if not hasattr(self, '_view_button_box'):
            return
        current = self._view_stack.get_visible_child_name()
        self._rebuild_view_buttons(keep=current)
        if current not in self._view_buttons:
            self.show_view('details')

    def _on_date_preset_changed(self, _repository, _token):
        """Show the new opening period now, widened when it holds nothing."""
        dd_date = self.app.get_widget('ws-dropdowns')[Date.__gtype_name__]
        position = self._date_opening_position(dd_date)
        if position != dd_date.get_selected():
            self._auto_date_pending = True
            dd_date.set_selected(position)

    def show_view(self, name):
        """Show one of details, grid, timeline, conversation or filenames.

        A view the repository does not allow lands on Details instead. This is
        the application's own policy, not a façade restricting plugins: a
        plugin calling show_view('grid') gets what the toolbar would give it.
        """
        repository = self.app.get_service('repo')
        if (repository is not None and repository.remote
                and name in self._REMOTE_DISABLED_VIEWS):
            self.log.debug(f"View '{name}' is disabled on a remote repository")
            name = 'details'
        button = self._view_buttons.get(name)
        if button is not None:
            button.set_active(True)
        self._view_stack.set_visible_child_name(name)

    def get_views(self):
        """The registered view names, in the order their buttons appear."""
        return list(self._views)

    def add_view(self, name, icon_name, label, widget, control=None):
        """Register one more view beside the built-in ones.

        The widget joins the view stack and gets a toggle in the same linked
        box, in the same radio group, so it behaves like a view MiAZ ships.
        A widget with set_active is driven like the others: no model unless it
        is the view on screen. `control` is (button, icon name, label): a
        button at the end of the bar, shown with the view.
        """
        if name in self._views:
            self.remove_view(name)
        button = self._make_view_button(icon_name, label, name)
        button.set_group(self._view_button_group)
        button.connect('toggled', self._on_view_button_toggled, name)
        button.connect('clicked', self._on_view_button_clicked, name)
        self._view_buttons[name] = button
        self._view_button_box.append(button)
        self._view_stack.add_named(widget, name)
        self._views[name] = widget
        # Remembered so _rebuild_view_buttons can put this button back: the
        # rebuild throws every button away and a plugin view would not return.
        self._extra_views[name] = (icon_name, label)
        if control is not None:
            button, button.miaz_icon, button.miaz_label = control
            button.add_css_class('flat')
            button.set_visible(self._view_stack.get_visible_child_name() == name)
            self._view_controls[name] = button
            self.app.get_widget('workspace-toolbar-end').append(button)
        self.apply_show_bar_style()
        self.log.debug(f"Workspace view added: {name}")

    def remove_view(self, name):
        """Take a view away, falling back to Details when it was on screen."""
        built_in = {view[0] for view in self._BUILTIN_VIEWS}
        if name not in self._views or name in built_in:
            return
        if self._view_stack.get_visible_child_name() == name:
            self.show_view('details')
        widget = self._views.pop(name)
        if widget is not None and hasattr(widget, 'set_active'):
            widget.set_active(False)
        child = self._view_stack.get_child_by_name(name)
        if child is not None:
            self._view_stack.remove(child)
        button = self._view_buttons.pop(name, None)
        if button is not None:
            self._view_button_box.remove(button)
        self._extra_views.pop(name, None)
        control = self._view_controls.pop(name, None)
        if control is not None:
            self.app.get_widget('workspace-toolbar-end').remove(control)
        self._queue_toolbar_fit()
        self.log.debug(f"Workspace view removed: {name}")

    def _on_view_changed(self, *args):
        """Only the view on screen carries a model, so the others cost nothing."""
        name = self._view_stack.get_visible_child_name()
        button = self._view_buttons.get(name)
        if button is not None and not button.get_active():
            button.set_active(True)
        showing_documents = self._stack.get_visible_child_name() == 'workspace-default'
        for view_name, widget in self._views.items():
            if widget is not None:
                widget.set_active(showing_documents and name == view_name)
        # Columns belong to the table, page size to the grid.
        if getattr(self, '_button_columns', None) is not None:
            self._button_columns.set_visible(name == 'details')
        if getattr(self, '_grid_controls', None) is not None:
            self._grid_controls.set_visible(name == 'grid')
        for view_name, button in getattr(self, '_view_controls', {}).items():
            button.set_visible(view_name == name)
        self._queue_toolbar_fit()

    def _update_empty_page(self, *args):
        """Show the toolbar and the views when there are documents to show,
        the empty page alone when not.

        Nothing changes while a scan is out: the list can be empty then
        because it is still loading, not because the repository is. The scan
        emits 'workspace-view-updated' when it lands, which decides again.
        """
        if not self.workspace_loaded or self._scan_in_flight:
            return
        empty = len(self.view.cv.get_model()) == 0
        if empty:
            self._empty_page.set_review_count(getattr(self, '_review_count', 0))
            self._empty_page.set_state(self.get_num_total_items(),
                                       self.active_filter_labels())
        self._view_toolbar.set_visible(not empty)
        self._content_stack.set_visible_child_name('empty' if empty else 'views')

    def _on_preview_open_changed(self, sheet, _pspec):
        # The sheet can be closed by dragging it down, so the headerbar toggle
        # follows the sheet rather than being the only thing that knows.
        button = self.app.get_widget('headerbar-button-preview')
        if button is not None:
            button.set_active(sheet.get_open())
        self._update_preview()

    def _update_preview(self, *args):
        """Feed the preview panel while it is open; do nothing when closed.

        Debounced: arrowing down the list asked for a render on every
        keystroke, and on a remote repository each render is a document
        fetched. Only the selection the user settles on is rendered.
        """
        if self._preview_debounce_id > 0:
            GLib.source_remove(self._preview_debounce_id)
        self._preview_debounce_id = GLib.timeout_add(300, self._apply_preview)

    def _apply_preview(self):
        self._preview_debounce_id = 0
        preview = self.app.get_widget('workspace-preview')
        sheet = self.app.get_widget('workspace-preview-sheet')
        if preview is None or sheet is None or not sheet.get_open():
            return False
        repo = self.app.get_service('repo')
        items = self.get_selected_items()
        if items:
            preview.set_document(os.path.join(repo.docs, os.path.basename(items[0].id)))
        else:
            preview.set_document(None)
        return False

    def _setup_filter_tags_bar(self):
        """Banner shown above the document list with the currently active
        sidebar filters rendered as removable tags."""
        # Tags share the pill palette, so a filter tag and a field pill match.
        palette.install_css()

        flowbox = Gtk.FlowBox()
        flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
        flowbox.set_max_children_per_line(100)
        flowbox.set_column_spacing(6)
        flowbox.set_row_spacing(6)
        flowbox.set_halign(Gtk.Align.START)
        flowbox.set_margin_top(6)
        flowbox.set_margin_bottom(6)
        flowbox.set_margin_start(6)
        flowbox.set_margin_end(6)

        # Captioned like the Show and Actions bars, so the three read as one
        # set. The caption sits outside the flowbox, which is rebuilt with
        # every filter change.
        caption = self._bar_caption(_('Filtered by'))
        caption.set_valign(Gtk.Align.CENTER)
        # The Show bar has a margin of its own; this lines the captions up.
        caption.set_margin_start(12)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        row.append(caption)
        row.append(flowbox)

        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_reveal_child(False)
        revealer.set_child(row)

        self._filter_tags_flowbox = flowbox
        self._filter_tags_revealer = revealer
        self.app.add_widget('workspace-filter-tags', flowbox)
        self.app.add_widget('workspace-filter-tags-revealer', revealer)
        return revealer

    def _setup_drop_target(self, widget):
        """Accept files dropped on the documents page.

        Only that page: dropping on the Browser tab, or anywhere else in the
        window, does nothing, so the gesture means what it looks like, the
        files join the list you dropped them on.
        """
        self._install_drop_target_css()
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect('accept', self._on_drop_accept)
        drop.connect('enter', self._on_drop_enter, widget)
        drop.connect('leave', self._on_drop_leave, widget)
        drop.connect('drop', self._on_drop, widget)
        widget.add_controller(drop)
        self._drop_target = drop
        self.app.add_widget('workspace-drop-target', drop)

    def _install_drop_target_css(self):
        if MiAZWorkspace._drop_target_css_installed:
            return
        display = Gdk.Display.get_default()
        if display is None:
            return
        # The Review toggle and the note badge take their colours from the
        # palette, light and dark.
        palette.install_css(display)
        css = (
            ".miaz-drop-active {"
            " background-image: image(alpha(currentColor, 0.08));"
            " outline: 2px dashed alpha(currentColor, 0.45);"
            " outline-offset: -4px; }"
            # The text of a ticked task, and not the document under it.
            " .miaz-task-done row.header box.title { opacity: 0.55; }"
            # Where a dragged task would land.
            " .miaz-drop-above { box-shadow: inset 0 2px @accent_color; }"
            " .miaz-drop-below { box-shadow: inset 0 -2px @accent_color; }"
            # The actions bar under the views bar is a tinted band with no
            # line of its own; the separator under it closes it off. Adwaita
            # draws that line as a border on some versions and as an inset
            # shadow on others, so both go.
            " actionbar.miaz-selection-bar > revealer > box {"
            " border-top: none; box-shadow: none;"
            " background-color: alpha(currentColor, 0.05); }"
        )
        provider = Gtk.CssProvider()
        provider.load_from_data(css.encode('utf-8'))
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        MiAZWorkspace._drop_target_css_installed = True

    def _on_drop_accept(self, target, drop):
        """Refuse the documents MiAZ is already holding, and anything that is
        not files at all.

        A selection dragged out of the workspace and dropped back onto it asks
        the import to copy every file onto itself. Nothing was lost, because
        filename_copy refuses that, but the workspace lit up as a drop target
        and the gesture went nowhere. Refused here rather than at the drop, so
        there is no highlight and no copy cursor: the drag says what it will
        not do before it is let go.

        The format check is ours to make. The accept signal accumulates
        first-wins, so a handler that answers at all runs instead of GTK's own
        check, and answering yes to everything let a text or an image drag
        light the workspace up for an import that could never happen.
        """
        if started_here(drop):
            return False
        formats = drop.get_formats()
        if formats is None:
            return False
        # What GTK's own handler does: the mime types a drag offers become the
        # types they can be read as, and one of those has to be the file list
        # the drop target asked for.
        readable = formats.union_deserialize_gtypes()
        return Gdk.ContentFormats.match_gtype(
            target.get_formats(), readable) == Gdk.FileList.__gtype__

    def _on_drop_enter(self, drop, x, y, widget):
        widget.add_css_class('miaz-drop-active')
        return Gdk.DragAction.COPY

    def _on_drop_leave(self, drop, widget):
        widget.remove_css_class('miaz-drop-active')

    def _on_drop(self, drop, value, x, y, widget):
        widget.remove_css_class('miaz-drop-active')
        importdoc = self.app.get_service('importdoc')
        if importdoc is None:
            self.log.error("No import service: the dropped files were ignored")
            return False
        if value is None:
            # An empty text/uri-list deserializes to a NULL GdkFileList, which
            # arrives here as None: a drag whose source offered files and then
            # had none to give, which is what a chat application does for a
            # message with no file behind it.
            self.log.warning("Nothing was dropped: the drag carried no files")
            return False
        # A file dropped from a remote location has no local path, and Gio
        # gives None for it. The import service reports those as failed.
        paths = [gfile.get_path() for gfile in value.get_files()]
        self.log.debug(f"{len(paths)} paths dropped on the workspace")
        importdoc.import_dropped(paths)
        return True

    def _create_filter_tag(self, dropdown_key, field_title, value_title):
        field = GLib.markup_escape_text(field_title)
        value = GLib.markup_escape_text(value_title)
        chip = MiAZChip(markup=f"<span alpha='80%'>{field}:</span> {value}",
                        style=dropdown_key)
        chip.set_tooltip_text(_('Remove filter: {field}').format(field=field_title))
        chip.connect('closed', self._on_filter_tag_clicked, dropdown_key)
        return chip

    def _on_filter_tag_clicked(self, button, dropdown_key):
        if dropdown_key is None:
            return
        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        dropdown = dropdowns.get(dropdown_key)
        if dropdown is not None:
            if dropdown_key == Date.__gtype_name__:
                dropdown.set_selected(self._date_all_position(dropdown))
            else:
                dropdown.set_selected(0)

    def _update_filter_tags(self, *args):
        """Ask for one rebuild of the filter tags banner, on idle.

        Three paths reach this for a single change: both 'workspace-view-filtered'
        and 'workspace-view-updated' are connected to it, and
        _update_dropdowns_after_filter calls it when it finishes. One
        'workspace-view-updated' also runs _on_filter_selected, which refilters
        and emits 'workspace-view-filtered' in turn. Rebuilding on each of them
        destroyed and recreated every chip three to six times per click.
        """
        if self._filter_tags_pending:
            return
        self._filter_tags_pending = True
        GLib.idle_add(self._idle_rebuild_filter_tags)

    def active_filter_labels(self):
        """The filters in effect, as "Field: value", in sidebar order.

        What the empty page names when the filters leave nothing. The date
        counts only when it narrows something: "All documents" hides nothing.
        """
        labels = []
        for key, title in (('searchentry', _('Search')),
                           ('searchentry-concept', _('Concept'))):
            entry = self.app.get_widget(key)
            text = entry.get_text().strip() if entry is not None else ''
            if text:
                labels.append(f'{title}: {text}')
        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        for item_type in [Date, Country, Group, SentBy, Purpose, SentTo]:
            dropdown = dropdowns.get(item_type.__gtype_name__)
            if dropdown is None:
                continue
            item = dropdown.get_selected_item()
            if item is None:
                continue
            if item_type is Date:
                if getattr(item, 'preset', None) == 'all-documents':
                    continue
            elif dropdown.get_selected() == 0:
                continue
            labels.append(f'{_(item_type.__title__)}: {item.title}')
        for dropdown in list(self.app.get_widget('plugin-dropdowns') or []):
            if dropdown.get_selected() in (0, Gtk.INVALID_LIST_POSITION):
                continue
            item = dropdown.get_selected_item()
            value = getattr(item, 'title', None)
            if value is None and hasattr(item, 'get_string'):
                value = item.get_string()
            title = getattr(dropdown, 'miaz_filter_title', '') or _('Plugin filter')
            labels.append(f'{title}: {value}')
        return labels

    def _idle_rebuild_filter_tags(self):
        self._filter_tags_pending = False
        self._rebuild_filter_tags()
        return False

    def _rebuild_filter_tags(self):
        """Rebuild the active-filter tags banner from the current dropdown state."""
        flowbox = getattr(self, '_filter_tags_flowbox', None)
        if flowbox is None:
            return

        while True:
            child = flowbox.get_first_child()
            if child is None:
                break
            flowbox.remove(child)

        shown_box = getattr(self, '_shown_list_box', None)
        if shown_box is not None:
            while (child := shown_box.get_first_child()) is not None:
                shown_box.remove(child)
            shown_box.set_visible(False)
            self._queue_toolbar_fit()

        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        count = 0
        # An explicit list of documents is a filter like any other, so it is
        # shown like one and taken off the same way. It has no sidebar control
        # to highlight, so its tag stays visible in the Show bar.
        if self._only_ids is not None:
            label = self._only_label or _('{count} documents').format(
                count=len(self._only_ids))
            chip = MiAZChip(
                markup=f"<span alpha='80%'>{GLib.markup_escape_text(_('Showing'))}:</span> "
                       f"{GLib.markup_escape_text(label)}",
                style='Concept')
            chip.set_tooltip_text(_('Show every document again'))
            chip.connect('closed', lambda *_a: self.clear_documents())
            if shown_box is not None:
                shown_box.append(chip)
                shown_box.set_visible(True)
                self._queue_toolbar_fit()
            else:
                flowbox.append(chip)
                count += 1
        for item_type in [Date, Country, Group, SentBy, Purpose, SentTo]:
            i_type = item_type.__gtype_name__
            dropdown = dropdowns.get(i_type)
            if dropdown is None:
                continue
            if item_type is not Date and dropdown.get_selected() == 0:
                continue
            # "All documents" restricts nothing, so it is not an active filter
            # and gets no chip, the same as "Any country".
            if item_type is Date and dropdown.get_selected() == self._date_all_position(dropdown):
                continue
            item = dropdown.get_selected_item()
            if item is None:
                continue
            field_title = _(item_type.__title__)
            flowbox.append(self._create_filter_tag(i_type, field_title, item.title))
            count += 1
        # The searches narrow the list too. With the sidebar hidden, a tag is
        # the only sign that text is still in one of them.
        for name, title, style in (('searchentry', _('Search'), None),
                                   ('searchentry-concept', _('Concept'), 'Concept')):
            entry = self.app.get_widget(name)
            text = entry.get_text().strip() if entry is not None else ''
            if not text:
                continue
            chip = self._create_filter_tag(style, title, text)
            chip.connect('closed', lambda *_a, e=entry: e.set_text(''))
            flowbox.append(chip)
            count += 1
        # A plugin's filter hides documents as surely as a built-in one, so it
        # gets a chip too; a forgotten project filter used to hide them silently.
        for dropdown in list(self.app.get_widget('plugin-dropdowns') or []):
            if dropdown.get_selected() in (0, Gtk.INVALID_LIST_POSITION):
                continue
            item = dropdown.get_selected_item()
            if item is None:
                continue
            value = getattr(item, 'title', None)
            if value is None and hasattr(item, 'get_string'):
                value = item.get_string()
            title = getattr(dropdown, 'miaz_filter_title', '') or _('Plugin filter')
            chip = self._create_filter_tag(None, title, str(value))
            chip.connect('closed', lambda *_a, d=dropdown: d.set_selected(0))
            flowbox.append(chip)
            count += 1
        # Each Gtk.FlowBoxChild is a focus stop of its own, so every chip cost
        # two Tab presses. Tab goes to the chip itself.
        row = flowbox.get_first_child()
        while row is not None:
            row.set_focusable(False)
            row = row.get_next_sibling()
        self._highlight_sidebar_filters()
        # The sidebar says the same thing when it is on screen, with each
        # active control in its field colour, so the banner only takes room
        # from the documents when the sidebar is hidden.
        self._filter_tags_revealer.set_reveal_child(
            count > 0 and not self._sidebar_shown())

    def _sidebar_shown(self):
        split_view = self.app.get_widget('main-split-view')
        if split_view is None:
            return False
        if not getattr(self, '_sid_sidebar_shown', None):
            # The split view is built after the workspace, so the handler is
            # connected on the first rebuild that finds it.
            self._sid_sidebar_shown = split_view.connect(
                'notify::show-sidebar', self._update_filter_tags)
        return split_view.get_show_sidebar()

    def _highlight_sidebar_filters(self):
        """Paint every sidebar control that narrows the view in its field
        colour, and only those, so the active filters read at a glance."""
        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        for key, dropdown in dropdowns.items():
            if key == Date.__gtype_name__:
                item = dropdown.get_selected_item()
                active = item is not None and getattr(item, 'preset', None) != DATE_PRESET_ALL
            else:
                active = dropdown.get_selected() not in (0, Gtk.INVALID_LIST_POSITION)
            palette.set_filter_highlight(dropdown, key if active else None)
        for dropdown in list(self.app.get_widget('plugin-dropdowns') or []):
            active = dropdown.get_selected() not in (0, Gtk.INVALID_LIST_POSITION)
            palette.set_filter_highlight(dropdown, 'Other' if active else None)
        for name in ('searchentry', 'searchentry-concept'):
            entry = self.app.get_widget(name)
            if entry is not None:
                active = bool(entry.get_text().strip())
                palette.set_filter_highlight(entry, 'Other' if active else None)

    def set_default_columnview_attrs(self):
        # Setup columnview
        self.view.column_country.set_visible(False)
        self.view.column_flag.set_visible(True)
        self.view.column_icon_type.set_visible(True)
        self.view.column_title.set_visible(False)
        self.view.column_subtitle.set_visible(True)
        self.view.column_subtitle.set_expand(True)
        self.view.column_group.set_visible(True)
        self.view.column_purpose.set_visible(True)
        self.view.column_sentby.set_visible(True)
        self.view.column_sentto.set_visible(True)
        self.view.column_sentto.set_expand(False)
        self.view.column_sentby.set_expand(False)
        self.view.column_date.set_visible(True)
        self.view.column_extension.set_visible(False)
        self._apply_saved_columns()

    def _apply_saved_columns(self):
        """Put back the columns the user chose, and make the chooser agree.

        The chooser is built before these defaults are applied, so its check
        marks have to be brought in line here: Country and Extension used to
        show as ticked while hidden.
        """
        saved = self._saved_columns()
        actions = getattr(self, '_column_actions', {})
        for name, _title in self._COLUMNS:
            column = getattr(self.view, name, None)
            if column is None:
                continue
            wanted = bool(saved[name]) if name in saved else column.get_visible()
            action = actions.get(name)
            if action is not None:
                action.set_state(GLib.Variant.new_boolean(wanted))
            self._show_column(name, column, wanted)

    def _column_for_key(self, key):
        """The column and its chooser action for a chooser key, or (None, None)."""
        if key.startswith('extra-'):
            entry = getattr(self, '_extra_columns', {}).get(key[len('extra-'):])
            if entry is None:
                return None, None
            column, action_name = entry
            return column, self.app.lookup_action(action_name)
        return (getattr(self.view, key, None),
                getattr(self, '_column_actions', {}).get(key))

    def _show_column(self, key, column, wanted):
        """Show a column if the user wants it and the table has room for it.

        The chooser records the choice; the width only overrides it while the
        table is too narrow, and greys the chooser entry meanwhile, since
        ticking a column there would show nothing.
        """
        if not hasattr(self, '_column_wanted'):
            self._column_wanted = {}
            self._column_fitted_out = set()
        self._column_wanted[key] = wanted
        fitted_out = key in self._column_fitted_out
        column.set_visible(wanted and not fitted_out)
        _column, action = self._column_for_key(key)
        if action is not None:
            action.set_enabled(not fitted_out)

    def get_column_fit_level(self):
        """How many COLUMN_FIT_STEPS the table width applies now (0 is none)."""
        bin_ = self.app.get_widget('workspace-column-fit')
        current = bin_.get_current_breakpoint() if bin_ is not None else None
        breakpoints = getattr(self, '_column_fit_breakpoints', [])
        if current is None or current not in breakpoints:
            return 0
        return breakpoints.index(current) + 1

    def _on_column_fit_changed(self, *_args):
        self._column_fitted_out = columns_fitted_out(self.get_column_fit_level())
        for key, wanted in list(self._column_wanted.items()):
            column, _action = self._column_for_key(key)
            if column is not None:
                self._show_column(key, column, wanted)

    def get_stack(self):
        return self._stack

    def get_view_switcher(self):
        return self._switcher

    def add_stack_page(self, widget, name, title, icon_name=None):
        """Add a page, replacing any child already holding that name.

        Adw.ViewStack keys its children by name and warns on a duplicate, so a
        leftover page from an earlier owner is removed rather than reused. The
        caller passed a widget and expects to see that widget.
        """
        existing = self._stack.get_child_by_name(name)
        if existing is not None:
            if existing is widget:
                page = self._stack.get_page(widget)
                page.set_visible(True)
                return page
            self._stack.remove(existing)
        page = self._stack.add_titled(widget, name, title)
        if icon_name is not None:
            page.set_icon_name(icon_name)
        return page

    def remove_stack_page(self, name):
        """Take a page out of the stack, freeing its name.

        This used to only hide the child, so the name stayed taken for the life
        of the process and a plugin re-adding its page had to find the hidden
        one and adopt it instead.
        """
        child = self._stack.get_child_by_name(name)
        if child is not None:
            self._stack.remove(child)

    def get_stack_page(self, name):
        return self._stack.get_child_by_name(name)

    def show_stack_page(self, name):
        self._stack.set_visible_child_name(name)

    def _on_stack_page_changed(self, stack, _pspec):
        visible = stack.get_visible_child_name()
        # The filter-tags revealer applies only to the Documents view.
        revealer = getattr(self, '_filter_tags_revealer', None)
        if revealer is not None:
            revealer.set_visible(visible == 'workspace-default')
        # Leaving the Documents page puts the grid and the timeline to sleep
        # too, whichever of them was showing.
        self._on_view_changed()

    def _on_browser_pages_updated(self, _browser, count):
        # Show the Browser tab only when at least one page is available. If it
        # gets hidden while selected, fall back to the Documents view. The
        # user help is always listed, so in practice the count is never zero.
        page = getattr(self, '_browser_page', None)
        if page is None:
            return
        page.set_visible(count > 0)
        if count == 0 and self._stack.get_visible_child_name() == 'workspace-browser':
            self._stack.set_visible_child_name('workspace-default')

    def update_review_button(self):
        """Label the Review toggle, whose count changes the width it needs."""
        self._label_review_button()
        self._queue_toolbar_fit()

    def _label_review_button(self):
        """Label the Review toggle, short enough for the window it is in.

        Narrow it goes down to the count. With icons only it keeps the icon and
        the count. The tooltip always says it in full.
        """
        togglebutton = self.app.get_widget('workspace-togglebutton-pending-docs')
        if togglebutton is None:
            return
        review = getattr(self, '_review_count', 0)
        full = ngettext('{review} to review', '{review} to review', review).format(review=review)
        style = self._show_bar_style()
        if self._is_narrow():
            togglebutton.set_label(str(review))
        elif style == barstyle.ICONS:
            # The count is what Review is for, so it stays next to the icon.
            togglebutton.set_child(Adw.ButtonContent(icon_name=REVIEW_ICON, label=str(review)))
        else:
            barstyle.style_button(togglebutton, REVIEW_ICON, full, style)
        togglebutton.set_tooltip_text(full)

    def get_workspace_view(self):
        return self.view

    def get_selected_items(self):
        return self.selected_items

    def _reset_filter_controls(self, date=True, review=True):
        """Put the filter controls back to "everything", signals muted.

        `date` and `review` say whether those two go back with the rest.
        Clearing the filters resets the date range and then picks a preset that
        holds something, and leaves Review to the handler that is running it.
        Showing an explicit list is the other way round: the date is ignored
        while a list is in effect, so it is left as the user had it and comes
        back when the list is dropped, while Review has to go, because it asks
        for pending documents only and would hide the whole list.
        """
        search_entry = self.app.get_widget('searchentry')
        concept_entry = self.app.get_widget('searchentry-concept')
        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        plugin_dropdowns = self.app.get_widget('plugin-dropdowns') or []
        togglebutton = self.app.get_widget('workspace-togglebutton-pending-docs')

        self._clearing_filters = True
        try:
            if search_entry is not None:
                search_entry.set_text('')
            if concept_entry is not None:
                concept_entry.set_text('')
            for name, dd in dropdowns.items():
                if name == Date.__gtype_name__:
                    if date:
                        # "Everything" for a date is every date, not the first
                        # preset, which is the narrowest one.
                        dd.set_selected(self._date_all_position(dd))
                    continue
                dd.set_selected(0)
            for dd in plugin_dropdowns:
                dd.set_selected(0)
            if review and togglebutton is not None:
                togglebutton.set_active(False)
                self._review = False
        finally:
            self._clearing_filters = False

    def clear_filters(self):
        """Reset every filter"""
        self._reset_filter_controls(date=True, review=False)

        # The explicit list (Doctor's Show, the "Showing" tag) is a filter
        # like any other, so clearing filters drops it too.
        self._only_ids = None
        self._only_label = ''

        # Clearing used to move the date on to the narrowest preset holding a
        # document, so "clear all filters" showed 1 document of 62 (F-01 in
        # design/ui-redesign/baseline.md). It now means what it says: the reset
        # above selected "All documents".

        self._refresh_filter_cache()
        self.view.refilter()
        self.emit('workspace-view-filtered')
        # On idle, like every other caller. Inline it ran against a filter model
        # that had not caught up, and it skipped the pending flag, so a queued
        # update still ran afterwards and the dropdowns were narrowed twice.
        if not self._dropdown_update_pending:
            self._dropdown_update_pending = True
            GLib.idle_add(self._idle_update_dropdowns)

    def _parse_files_worker(self, repo_docs, result_dict):
        """Run in a background thread: rebuild the index and hand back its items.

        The parse itself lives in MiAZDocumentIndex, so the full scan and the
        single-file update share one implementation. Everything here is the
        thread marshalling the index does not do.
        """
        index = self.app.get_service('index')
        index.reload()
        self._publish_concepts(index)

        result_dict['items'] = index.documents()
        result_dict['invalid'] = index.invalid()
        result_dict['show_pending'] = len(index.pending()) > 0
        result_dict['_repo_docs'] = repo_docs
        return result_dict

    def _publish_concepts(self, index):
        """Expose the concept vocabulary the rename dialog completes against."""
        active, inactive = index.concepts()
        ENV['CACHE']['CONCEPTS']['ACTIVE'] = active
        ENV['CACHE']['CONCEPTS']['INACTIVE'] = inactive

    def _apply_parse_results(self, result_dict):
        """Apply parsed results on the main thread."""
        repository = self.app.get_service('repo')

        # A scan that started before a repository switch comes back after it,
        # holding the documents of the repository that was left. Applying it
        # would show the previous repository's documents in the new one and,
        # worse, spend the armed date-preset selection on them, leaving the new
        # repository filtered by a range that predates it (an empty view). The
        # switch already asked for its own scan, so this one is dropped.
        scanned = result_dict.get('_repo_docs')
        if scanned is not None and scanned != repository.docs:
            self.log.debug(f"Discarding scan of '{scanned}': the repository is now '{repository.docs}'")
            self._scan_in_flight = False
            self._schedule_update()
            return False

        items = result_dict['items']
        invalid = result_dict['invalid']
        show_pending = result_dict['show_pending']

        ds = result_dict.get('_ds', datetime.now())

        # Update workspace view. When armed (load / repo switch / rollover),
        # switch an empty default date filter to the nearest non-empty preset
        # before the filter cache is read, so the view is built once against it.
        if self._auto_date_pending:
            self._auto_date_pending = False
            self._auto_select_date_preset(items)
        self._refresh_filter_cache()
        self._num_total_items = len(items)
        GLib.idle_add(self._idle_view_update, items, ds)

        # Rename invalid files (rare, stays on main thread)
        util = self.app.get_service('util')
        renamed = 0
        for filename in invalid:
            source = os.path.join(repository.docs, filename)
            btarget = util.filename_upper(util.filename_normalize(filename))
            # A name already in the seven-field shape but with empty fields
            # ('-----BANK_STATEMENT-.pdf') is listed here on every scan and
            # normalizes to itself. It has nowhere to go.
            if os.path.join(repository.docs, btarget) == source:
                continue
            # The normalized name can already be taken: a file dropped into
            # the folder by hand normalizes to the same name as one filed
            # earlier. free_target numbers the concept instead, as an import
            # does; otherwise the rename is skipped on every scan and the file
            # stays in the view with a name the rename dialog cannot read.
            target = free_target(repository.docs, btarget)
            rename = util.filename_rename(source, target)
            if rename:
                renamed += 1
        if renamed > 0:
            self.log.debug(f"Documents renamed: {renamed}")

        review = 0
        for item in items:
            if not item.active:
                review += 1

        togglebutton = self.app.get_widget('workspace-togglebutton-pending-docs')
        self._review_count = review
        self.update_review_button()
        # Amber, not red: documents waiting for a field are work to do, not
        # something broken.
        if show_pending:
            togglebutton.add_css_class('miaz-review')
            togglebutton.remove_css_class('flat')
        else:
            togglebutton.remove_css_class('miaz-review')
            togglebutton.add_css_class('flat')
        if show_pending != self._was_pending:
            if show_pending:
                self.log.debug("Pending documents detected: showing Review button")
            else:
                self.log.debug("No pending documents: hiding Review button")
            self._was_pending = show_pending
        togglebutton.set_visible(show_pending)

        if not show_pending:
            togglebutton.set_active(False)
        self._review = togglebutton.get_active()

        self._scan_in_flight = False
        self.selected_items = []
        return False

    def suspend_updates(self):
        """Hold back workspace refreshes until the returned handle is released.

        Nestable and safe to overlap: the view refreshes once, after the last
        holder lets go, and only if something asked for a refresh meanwhile.

            with workspace.suspend_updates():
                for path in files:
                    util.filename_import(path, target)

        Work that finishes on another thread keeps the handle and releases it
        from the main loop instead:

            handle = workspace.suspend_updates()
            run_on_main(handle.release)

        run_on_main rather than GLib.idle_add: release() returns True the first
        time, and an idle source repeats until its callback returns something
        falsy.
        """
        return self._gate.suspend()

    def update(self, *args):
        """Update Workspace columnview"""
        if self._clearing_filters:
            return

        # Something is doing bulk work. The gate remembers that a refresh is due
        # and runs this once when the last holder releases.
        if not self._gate.request():
            return

        if self.app.get_status() == MiAZStatus.BUSY:
            # A repository switch is in progress; it triggers its own update.
            self._schedule_update()
            return

        if self._scan_in_flight:
            # A previous scan has not come back yet. Try again shortly.
            self._schedule_update()
            return

        repository = self.app.get_service('repo')
        if repository.conf is None:
            return

        self._scan_in_flight = True

        # Rebuild the relative date presets if the calendar day rolled over since
        # they were built (the app left running past midnight). Otherwise a
        # document dated today falls outside the today bounded ranges and only
        # appears under "Future". Preserves the selected preset.
        if self._date_presets_day != datetime.now().date():
            self._update_dropdown_date()

        ds = datetime.now()

        # Read and process the files in the background so the window does not
        # freeze. The result comes back on the main loop.
        run_in_background(
            lambda: self._parse_files_worker(repository.docs, {'_ds': ds}),
            on_done=self._apply_parse_results,
            on_error=self._on_scan_failed,
            name='workspace-scan')

    def refresh_rows(self):
        """Refilter, and repaint the cells of added columns, without re-reading.

        update() lists the directory, rebuilds the index and parses every
        filename. A caller that only needs its own column or filter redrawn
        wants none of that.

        A refilter alone is not enough to repaint: Gtk.FilterListModel reports
        only the rows whose filter result changed, so a row that was shown and
        stays shown is never bound again. A note added to a document on screen
        kept its empty Notes cell until something rebuilt the rows. So the
        cells of every column added with add_column are bound again here, from
        the set of cells on screen that add_column keeps.
        """
        self.view.refilter()
        for factory, cells in list(getattr(self, '_extra_cells', {}).values()):
            for cell in list(cells):
                if cell.get_item() is not None:
                    factory.emit('bind', cell)

    def _track_extra_cells(self, name, column):
        """Remember which cells of an added column are on screen."""
        factory = column.get_factory()
        if not isinstance(factory, Gtk.SignalListItemFactory):
            return
        cells = set()
        handlers = (factory.connect('bind', lambda _f, cell: cells.add(cell)),
                    factory.connect('unbind', lambda _f, cell: cells.discard(cell)),
                    factory.connect('teardown', lambda _f, cell: cells.discard(cell)))
        self._extra_cells[name] = (factory, cells)
        self._extra_cell_handlers[name] = handlers

    def _untrack_extra_cells(self, name):
        entry = self._extra_cells.pop(name, None)
        handlers = self._extra_cell_handlers.pop(name, ())
        if entry is not None:
            factory, _cells = entry
            for handler in handlers:
                factory.disconnect(handler)

    def _on_scan_failed(self, error):
        """Let the next scan through when this one could not finish.

        Only the success path used to clear the flag, so a worker that raised
        blocked every later update for the life of the process.
        """
        self.log.error(f"Workspace scan failed: {error}")
        self._scan_in_flight = False

    def _refresh_date_years(self):
        """List the years the repository holds now; rebuild the Date filter
        when that changed (a document from a new year arrived, or the last one
        of a year went)."""
        index = self.app.get_service('index')
        if index is None:
            return
        years = years_present(item.date for item in index.documents())
        if years != self._date_years:
            self._date_years = years
            # A new year in the list is not a reason to move the user off the
            # date filter they chose: keep the auto-pick as it was.
            pending = self._auto_date_pending
            self._update_dropdown_date()
            self._auto_date_pending = pending

    def _idle_view_update(self, items, ds):
        """Apply the store splice and emit the updated signal with correct post-filter counts."""
        self.view.update(items)
        self._refresh_date_years()
        model = self.view.cv.get_model()
        self._num_selected_items = len(self.selected_items)
        self._num_displayed_items = len(model)
        self._update_duplicate_column()
        self._apply_pending_select()
        dt = datetime.now() - ds
        self.log.debug(f"Workspace updated in {dt}s ({self._num_displayed_items} documents displayed)")
        self.emit('workspace-view-updated')
        return False

    def _auto_select_date_preset(self, items):
        """Switch an empty default date filter to the nearest preset that
        contains documents (see pick_date_preset). Runs only when armed; the
        selection signal is blocked so it does not re-enter the filter pass."""
        dropdowns = self.app.get_widget('ws-dropdowns')
        dd_date = dropdowns[Date.__gtype_name__]
        model = dd_date.get_model()
        if model is None:
            return
        util = self.app.get_service('util')
        today = datetime.now().date()

        presets = []
        for i in range(model.get_n_items()):
            entry = model.get_item(i)
            pid = entry.id
            if pid == 'All-All':
                presets.append(('all', None, None))
                continue
            if preset_year(getattr(entry, 'preset', None)) is not None:
                presets.append(('year', None, None))
                continue
            parts = pid.split('-')
            start = util.string_to_datetime(parts[0]) if len(parts) == 2 else None
            end = util.string_to_datetime(parts[1]) if len(parts) == 2 else None
            if start is None or end is None:
                # Unparseable id: make it a no-op that the walk skips.
                presets.append(('future', None, None))
                continue
            kind = 'future' if start > today else 'bounded'
            presets.append((kind, start, end))

        item_dates = []
        for item in items:
            adate = util.string_to_datetime(item.date) if item.date else None
            if adate is not None:
                item_dates.append(adate)

        current = dd_date.get_selected()
        target = pick_date_preset(current, item_dates, presets)
        if target != current and 0 <= target < model.get_n_items():
            if self._sid_date_selected is not None:
                dd_date.handler_block(self._sid_date_selected)
            dd_date.set_selected(target)
            if self._sid_date_selected is not None:
                dd_date.handler_unblock(self._sid_date_selected)

    def _refresh_filter_cache(self):
        """Read the filter widgets into a DocumentQuery, once per filter pass.

        The query is what actually filters. Reading the widgets here rather than
        per item is the same optimisation the previous _cached_* attributes
        were, expressed as a value the rest of the app can hold on to.
        """
        self._query = self._read_query()

    def _read_query(self, include_list=True):
        """Build the query the filter widgets currently describe.

        include_list=False leaves out the explicit list of show_documents(),
        and with it the checks that list lifts.
        """
        dropdowns = self.app.get_widget('ws-dropdowns')
        entry = self.app.get_widget('searchentry')
        entry_concept = self.app.get_widget('searchentry-concept')

        query = DocumentQuery(
            search=entry.get_text(),
            concept=entry_concept.get_text() if entry_concept is not None else '',
            country=self._selected_id(dropdowns, Country.__gtype_name__),
            group=self._selected_id(dropdowns, Group.__gtype_name__),
            sentby=self._selected_id(dropdowns, SentBy.__gtype_name__),
            purpose=self._selected_id(dropdowns, Purpose.__gtype_name__),
            sentto=self._selected_id(dropdowns, SentTo.__gtype_name__),
            only_pending=self._review)
        self._read_date_range(dropdowns, query)
        if include_list and self._only_ids is not None:
            query.only_ids = self._only_ids
            query.ignore_date = True
            query.ignore_active = True

        # A plugin filtering on something the repository config knows nothing
        # about (project membership, for one) lifts the checks that would hide
        # its documents. The core filter does not know which plugins exist.
        for name, hook in list(self._query_hooks.items()):
            try:
                hook(query)
            except Exception as error:
                self.log.error(f"Query hook '{name}' failed: {error}")
        return query

    @staticmethod
    def _selected_id(dropdowns, gtype_name):
        """The selected item id, or 'Any' when the dropdown has no selection."""
        selected = dropdowns[gtype_name].get_selected_item()
        return ANY if selected is None else selected.id

    def _read_date_range(self, dropdowns, query):
        """Translate the date preset into a mode and, for a range, its bounds."""
        util = self.app.get_service('util')
        selected = dropdowns[Date.__gtype_name__].get_selected_item()
        if selected is None:
            return
        query.date_preset = selected.preset
        ll, ul = selected.id.split('-')
        if ll == 'None' and ul == 'None':
            query.date_mode = DATE_NONE
        elif ll != 'All' and ul != 'All':
            query.date_mode = DATE_RANGE
            query.date_since = util.string_to_datetime(ll)
            query.date_until = util.string_to_datetime(ul)

    def get_query(self):
        """The DocumentQuery the view is currently filtered by."""
        return self._query

    def set_query(self, query):
        """Filter the view by a query built elsewhere (a plugin, a saved search).

        The filter widgets are set to match, then the query is read back from
        them, so the sidebar and the view always agree and the next widget
        change builds on this query instead of discarding it.

        Reading back is also what resolves a date preset: a saved search stores
        'this month' rather than the dates it meant when it was saved, and the
        sidebar entry supplies the range for today.

        An explicit list (`only_ids`) has no sidebar control. The workspace
        holds it, as show_documents does, and it shows as a removable tag. A
        query without one drops a list shown earlier: this replaces the whole
        query. Unlike show_documents it leaves the current view on screen.

        `ignore_date` and `ignore_active` cannot be held the same way: nothing
        on screen would say they are in effect or let the user remove them.
        Outside an explicit list (which lifts both) they are reported as not
        applied; a plugin that needs them registers a query hook.

        Returns the query fields it could not represent in the sidebar, empty
        when everything was applied.
        """
        unrepresented = self._write_widgets(query)
        self._only_ids = None if query.only_ids is None else frozenset(query.only_ids)
        self._only_label = ''
        if query.only_ids is None:
            unrepresented += [flag for flag in ('ignore_date', 'ignore_active')
                              if getattr(query, flag)]
        self._query = self._read_query()
        self.view.refilter()
        self.emit('workspace-view-filtered')
        # Narrow the dropdowns back to the visible values on idle, the way a
        # normal filter change does. Doing it inline runs it against a filter
        # model that has not caught up yet, so the value just selected looks
        # absent and the dropdown resets itself to "Any".
        if not self._dropdown_update_pending:
            self._dropdown_update_pending = True
            GLib.idle_add(self._idle_update_dropdowns)
        if unrepresented:
            self.log.warning(
                f"Query applied without {', '.join(unrepresented)}: "
                f"the sidebar has no control for it")
        return unrepresented

    def _write_widgets(self, query):
        """Set every filter control to what the query says.

        Returns the names of the fields with no control to hold them. Signals
        are muted throughout, so the whole query lands in one refilter instead
        of one per control.
        """
        dropdowns = self.app.get_widget('ws-dropdowns') or {}
        search_entry = self.app.get_widget('searchentry')
        concept_entry = self.app.get_widget('searchentry-concept')
        togglebutton = self.app.get_widget('workspace-togglebutton-pending-docs')
        unrepresented = []

        self._clearing_filters = True
        try:
            if search_entry is not None:
                search_entry.set_text(query.search)
            if concept_entry is not None:
                concept_entry.set_text(query.concept)
            # Refill the field dropdowns from the repository vocabulary first.
            # Between filter passes they hold only the values the visible
            # documents use, so a query naming anything outside the current
            # view had nothing to select. The trailing
            # _update_dropdowns_after_filter narrows them again, keeping the
            # selection made here.
            self._repopulate_field_dropdowns(dropdowns)
            for item_type, value in (
                    (Country, query.country),
                    (Group, query.group),
                    (SentBy, query.sentby),
                    (Purpose, query.purpose),
                    (SentTo, query.sentto)):
                dropdown = dropdowns.get(item_type.__gtype_name__)
                if not self._select_by_id(dropdown, value):
                    unrepresented.append(f'{item_type.__gtype_name__}={value}')
            if not self._select_date_preset(dropdowns.get(Date.__gtype_name__),
                                            query):
                unrepresented.append('date')
            if togglebutton is not None:
                togglebutton.set_active(query.only_pending)
                self._review = query.only_pending
        finally:
            self._clearing_filters = False
        return unrepresented

    def _repopulate_field_dropdowns(self, dropdowns):
        """Put every enabled value back in the five field dropdowns."""
        actions = self.app.get_service('actions')
        for item_type in (Country, Group, SentBy, Purpose, SentTo):
            dropdown = dropdowns.get(item_type.__gtype_name__)
            if dropdown is None:
                continue
            actions.dropdown_populate(
                config=self.app.get_config(item_type.__gtype_name__),
                dropdown=dropdown, item_type=item_type,
                any_value=True, none_value=False)

    @staticmethod
    def _select_by_id(dropdown, value):
        """Select the entry whose id is `value`. False when there is none."""
        if dropdown is None:
            return False
        model = dropdown.get_model()
        for pos in range(model.get_n_items()):
            if model.get_item(pos).id == value:
                dropdown.set_selected(pos)
                return True
        return False

    def _select_date_preset(self, dropdown, query):
        """Select the date entry the query names, by token.

        A query carrying raw bounds and no token came from somewhere other than
        this sidebar, so there may be no entry that means it; the range is left
        as the query gave it and the caller is told.
        """
        if dropdown is None:
            return False
        if not query.date_preset:
            # No preset: representable only if it asks for everything.
            return query.date_mode == DATE_ALL
        model = dropdown.get_model()
        for pos in range(model.get_n_items()):
            if model.get_item(pos).preset == query.date_preset:
                dropdown.set_selected(pos)
                return True
        return False

    def show_documents(self, ids, label='', select=False):
        """Show these documents and nothing else, whatever the filters say.

        The date range and the pending check are lifted: a list worth putting
        in front of somebody usually holds the documents that are wrong, and
        those are exactly the ones the ordinary view hides. The restriction
        appears as a tag in the filter bar, so it is visible and removable
        like any other filter.

        The rest of the filters are cleared first. The list is the whole
        request, and whatever the sidebar happened to hold would otherwise
        veto it: a search box with anything in it, or a field narrowed to a
        value these documents do not use, hides them. Review hides all of
        them, every time, because it asks for pending documents while the
        list lifts the pending check.
        """
        self._reset_filter_controls(date=False, review=True)
        self._only_ids = frozenset(ids)
        self._only_label = label
        # With select, the rows are selected once a refresh has put them in
        # the view: they are not in the model yet. The watcher usually sends
        # a second refresh a moment later, which rebuilds the rows and drops
        # the selection, so the request stands for a few seconds.
        self._pending_select = frozenset(ids) if select else None
        self._pending_select_until = datetime.now() + timedelta(seconds=5)
        self.show_view('details')
        self.update()

    def reveal_documents(self, ids, label=''):
        """Go to the Documents page with these documents selected.

        When the list already shows them all it is left as it is and scrolled
        to the first; otherwise the list becomes these documents, under a
        removable tag.
        """
        ids = frozenset(ids)
        if not ids:
            return
        self.show_stack_page('workspace-default')
        model = self.view.get_model_filter()
        positions = [position for position in range(len(model))
                     if model.get_item(position).id in ids]
        if len(positions) < len(ids):
            self.show_documents(ids, label, select=True)
            return
        self.show_view('details')
        selection = self.view.get_selection()
        selection.unselect_all()
        for position in positions:
            selection.select_item(position, False)
        # The action of the list inside the column view: ColumnView.scroll_to
        # needs GTK 4.12.
        child = self.view.cv.get_first_child()
        while child is not None and not isinstance(child, Gtk.ListView):
            child = child.get_next_sibling()
        if child is not None:
            child.activate_action('list.scroll-to-item',
                                  GLib.Variant('u', positions[0]))

    def _apply_pending_select(self):
        """Select the rows show_documents(select=True) asked for."""
        ids = getattr(self, '_pending_select', None)
        if not ids:
            return
        if datetime.now() > self._pending_select_until:
            self._pending_select = None
            return
        model = self.view.get_model_filter()
        selection = self.view.get_selection()
        selection.unselect_all()
        for position in range(len(model)):
            if model.get_item(position).id in ids:
                selection.select_item(position, False)

    def clear_documents(self):
        """Drop the explicit list and go back to what the filters say."""
        if self._only_ids is None:
            return
        self._only_ids = None
        self._only_label = ''
        self._pending_select = None
        self.update()

    def get_shown_documents(self):
        return self._only_ids

    def register_query_hook(self, name: str, callback):
        """Let a component adjust the query after it is read from the widgets.

        The callback takes the DocumentQuery and may set any of its fields; the
        usual use is switching off ignore_date / ignore_active.
        """
        self._query_hooks[name] = callback

    def unregister_query_hook(self, name: str):
        self._query_hooks.pop(name, None)

    def _do_filter_view(self, item, filter_list_model):
        show_item = True
        lresults = []
        for name in self._workspace_filters:
            filter_func = self._workspace_filters[name]
            result = filter_func(item, filter_list_model)
            lresults.append(f"{name}[{result}]")
            show_item = show_item and result
        # DEBUG FILTERS
        # ~ msg = '\t\t' + ' and '.join(lresults) # DEBUG FILTERS
        # ~ msg += f" = {show_item}" # DEBUG FILTERS
        # ~ self.log.error(msg)
        return show_item

    def _do_filter_view_main(self, item, filter_list_model):
        return self._query.matches(item)

    def matches_ignoring_date(self, item, ignore_list=False):
        """What the filters say about item, with the date range left out.

        For a view that chooses its own period, such as Calendar: there the
        sidebar date would only blank out the months the user moves to. Every
        other condition applies, plugin filters included. ignore_list also
        leaves out the explicit list of show_documents(), for a caller that
        set that list itself.
        """
        cached = self._query_undated_source
        if cached is None or cached[0] is not self._query or cached[1] != ignore_list:
            base = self._read_query(include_list=False) if ignore_list else self._query
            self._query_undated = dataclasses.replace(base, ignore_date=True)
            self._query_undated_source = (self._query, ignore_list)
        if not self._query_undated.matches(item):
            return False
        for name, filter_func in self._workspace_filters.items():
            if name != 'main' and not filter_func(item, self.view.filter_model):
                return False
        return True

    def _do_connect_filter_signals(self):
        searchentry = self.app.get_widget('searchentry')
        searchentry.connect('changed', self._on_filter_selected)
        concept_entry = self.app.get_widget('searchentry-concept')
        if concept_entry is not None:
            concept_entry.connect('changed', self._on_filter_selected)
        dropdowns = self.app.get_widget('ws-dropdowns')
        for dropdown in dropdowns:
            dropdowns[dropdown].connect("notify::selected-item", self._on_filter_selected)
        selection = self.view.get_selection()
        selection.connect('selection-changed', self._on_selection_changed)

    def _update_dropdowns_after_filter(self):
        """Rebuild the five field dropdowns to contain only values
        present in the current workspace view"""
        if self._clearing_filters or self._updating_dropdowns:
            return

        self._updating_dropdowns = True
        try:
            filter_model = self.view.filter_model
            n = filter_model.get_n_items()

            field_values = {
                Country: {},
                Group: {},
                SentBy: {},
                Purpose: {},
                SentTo: {},
            }

            for i in range(n):
                item = filter_model.get_item(i)
                if item.country:
                    field_values[Country][item.country] = item.country_dsc or item.country
                if item.group:
                    field_values[Group][item.group] = item.group_dsc or item.group
                if item.sentby_id:
                    field_values[SentBy][item.sentby_id] = item.sentby_dsc or item.sentby_id
                if item.purpose:
                    field_values[Purpose][item.purpose] = item.purpose_dsc or item.purpose
                if item.sentto_id:
                    field_values[SentTo][item.sentto_id] = item.sentto_dsc or item.sentto_id

            dropdowns = self.app.get_widget('ws-dropdowns')
            for item_type, values in field_values.items():
                i_type = item_type.__gtype_name__
                dropdown = dropdowns[i_type]
                i_title = _(item_type.__title__)

                selected_item = dropdown.get_selected_item()
                selected_id = selected_item.id if selected_item else 'Any'

                model_filter = dropdown.get_model()
                model_sort = model_filter.get_model()
                model = model_sort.get_model()

                new_items = [
                    item_type(id='Any', title=_('Any') + ' ' + i_title.lower()),
                ]
                for key in sorted(values.keys()):
                    title = values[key]
                    new_items.append(item_type(id=key, title=title if title else key))
                model.splice(0, model.get_n_items(), new_items)

                # Selection preservation
                pos_map = {}
                n_dd = model_filter.get_n_items()
                for pos in range(n_dd):
                    dd_item = model_filter.get_item(pos)
                    if dd_item:
                        pos_map[dd_item.id] = pos
                if selected_id in pos_map:
                    dropdown.set_selected(pos_map[selected_id])
                else:
                    dropdown.set_selected(0)
        finally:
            self._updating_dropdowns = False
        self._update_filter_tags()

    def _idle_update_dropdowns(self):
        self._dropdown_update_pending = False
        # When a filter changes, update values of the others
        self._update_dropdowns_after_filter()
        return False

    def filters_changed(self, *args):
        """Refilter after a filter outside the sidebar's own controls changed.

        For a plugin's dropdown or condition (register_filter_view): the same
        pass a built-in dropdown runs, so the counts, the dropdowns and the
        'workspace-view-filtered' listeners all follow. update() would also
        work, but it lists the repository and parses every filename again.
        Connectable as a signal handler.
        """
        self._on_filter_selected()

    def _on_filter_selected(self, *args):
        # Do nothing if filters are being updated
        if self._clearing_filters or self._updating_dropdowns or self._filter_in_progress:
            return

        repository = self.app.get_service('repo')

        # Do nothing if no repository is loaded
        if repository.conf is None:
            return

        # Do nothing while the repository is being switched or a scan is out:
        # both replace the store, and this pass would be thrown away.
        if self.app.get_status() == MiAZStatus.BUSY or self._scan_in_flight:
            return

        self._filter_in_progress = True
        try:
            if self.workspace_loaded:
                self._refresh_filter_cache()
                self.view.refilter()
                model = self.view.cv.get_model()
                self._num_selected_items = len(self.selected_items)
                self._num_displayed_items = len(model)
                if not self._dropdown_update_pending:
                    self._dropdown_update_pending = True
                    GLib.idle_add(self._idle_update_dropdowns)
                self.emit('workspace-view-filtered')
        finally:
            self._filter_in_progress = False

    def _on_selection_changed(self, selection, position, n_items):
        self.selected_items = []
        model = selection.get_model()
        bitset = selection.get_selection()
        for index in range(bitset.get_size()):
            pos = bitset.get_nth(index)
            item = model.get_item(pos)
            self.selected_items.append(item)
        self._num_selected_items = len(self.selected_items)
        self.emit('workspace-view-selection-changed')

    def get_num_selected_items(self):
        return self._num_selected_items

    def get_num_total_items(self):
        return self._num_total_items

    def get_num_displayed_items(self):
        return self._num_displayed_items

    def _on_select_all(self, *args):
        selection = self.view.get_selection()
        selection.select_all()

    def _on_select_none(self, *args):
        selection = self.view.get_selection()
        selection.unselect_all()

    def _on_application_finished(self, *args):
        util = self.app.get_service('util')
        index = self.app.get_service('index')
        util.json_save(self.fcache, index.cache)
        self.log.debug(f"Workspace cache saved to {self.fcache}")

    def get_workspace_filters(self):
        return self._workspace_filters
