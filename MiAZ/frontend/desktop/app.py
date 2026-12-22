# File: app.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Frontent/Desktop entry point

from gettext import gettext as _

from gi.repository import Adw
from gi.repository import Gio
from gi.repository import GObject
from gi.repository import GLib
from gi.repository import Gtk


from MiAZ.backend.log import MiAZLog
from MiAZ.backend.plugins import RETIRED_PLUGINS
from MiAZ.frontend.desktop.services.notes import MiAZNotes
from MiAZ.frontend.desktop.services.projects import MiAZProjects
from MiAZ.frontend.desktop.services.pluginsystem import MiAZPluginSystem
from MiAZ.frontend.desktop.services.pluginsystem import format_load_failure_toast
from MiAZ.frontend.desktop.services.icm import MiAZIconManager
from MiAZ.frontend.desktop.services.shortcuts import MiAZShortcuts
from MiAZ.frontend.desktop.services.factory import MiAZFactory
from MiAZ.frontend.desktop.services.actions import MiAZActions
from MiAZ.frontend.desktop.services.dialogs import MiAZDialog
from MiAZ.frontend.desktop.services.crash import MiAZCrashHandler
from MiAZ.frontend.desktop.services.workflow import MiAZWorkflow
from MiAZ.frontend.desktop.services.extlibs import MiAZExtLibs
from MiAZ.frontend.desktop.services.progress import MiAZProgress
from MiAZ.frontend.desktop.widgets.mainwindow import MiAZMainWindow

from MiAZ.backend.util import MiAZUtil
from MiAZ.backend.index import MiAZDocumentIndex
from MiAZ.backend.config import MiAZConfigApp
from MiAZ.backend.repository import MiAZRepository
from MiAZ.frontend.desktop.services.massrename import MiAZMassRename
from MiAZ.frontend.desktop.services.importdoc import MiAZImportDoc
from MiAZ.frontend.desktop.services.doctabs import MiAZDocumentTabs
from MiAZ.backend.config import MiAZConfigRepositories
from MiAZ.backend.status import MiAZStatus
from MiAZ.backend.dr import MiAZDR
from MiAZ.backend.secrets import MiAZSecretStore
from MiAZ.backend.venv import MiAZVenv
from MiAZ.backend.webserver import MiAZWebServer
from MiAZ.backend.jobs import MiAZJobQueue
from MiAZ.backend.tasks import set_job_queue


def _can_host_dialog(win) -> bool:
    """True for a shown window an Adw.Dialog can open inside.

    Only Adw.Window and Adw.ApplicationWindow host an Adw.Dialog; a plain
    Gtk.Window would make it open as a separate window of its own.
    """
    return (isinstance(win, (Adw.Window, Adw.ApplicationWindow))
            and win.get_visible())


def _toplevels():
    """Every top-level window GTK knows about."""
    model = Gtk.Window.get_toplevels()
    return [model.get_item(i) for i in range(model.get_n_items())]



def remembered_size(width, height, maximized, previous):
    """The window size to store for the next start.

    A maximized window reports the screen as its width and height, and that is
    also what GTK restores to when the user unmaximizes, because the next start
    passes it to set_default_size. Saved while maximized, the restored window
    covers the screen and the unmaximize button looks broken. So the size is
    kept only while the window is not maximized, and what was stored last time
    is carried forward otherwise.
    """
    if maximized:
        return previous
    return (width, height)


class MiAZApp(Adw.Application):
    """MiAZ Gtk Application class."""

    __gsignals__ = {
        "application-started": (GObject.SignalFlags.RUN_LAST, None, ()),
        "application-finished": (GObject.SignalFlags.RUN_LAST, None, ()),
    }

    def __init__(self, **kwargs):
        """Set up env, UI and services used by the rest of modules.

        The registries below are built here rather than on the class. As class
        attributes they were one dictionary shared by every instance, and
        __init__ assigned into it rather than rebinding it, so a second MiAZApp
        emptied the first one's widgets and services without a word.
        """
        application_id = kwargs['application_id']
        Adw.Application.__init__(self, application_id=application_id)
        self._plugins_loaded = False
        self._status = MiAZStatus.BUSY
        self._miazobjs = {'widgets': {}, 'services': {}, 'actions': {}}
        self._config = {}  # Dictionary holding configurations
        # Set before the crash handler, not after the services. Its excepthook
        # asks the application for its environment, so a failure while the
        # services were being built used to raise AttributeError inside the
        # handler and hide the error it was there to report.
        self._env = None
        self.conf = None
        self.log = MiAZLog("MiAZ.App")
        # Install the desktop crash handler early so it can report failures
        # raised while the rest of the services are being set up.
        self.set_service('crash', MiAZCrashHandler(self)).install()
        # Installed before any other service, because every one of them may
        # start background work while being built. Registered as a service for
        # anything holding the app, and as the module singleton that
        # run_in_background reads: the same object either way, or the
        # indicator would watch a queue nothing registers with.
        set_job_queue(self.set_service('jobs', MiAZJobQueue()))
        self.set_service('util', MiAZUtil(self))
        self.set_service('icons', MiAZIconManager(self))
        # Installed before the factory, because the factory asks it whether an
        # accelerator may be set, and both MiAZActions and MiAZImportDoc claim
        # one while the services are still being built. The core table loads
        # here, before any plugin can load, which is what makes the first
        # claim on a key the application's rather than a plugin's.
        self.set_service('shortcuts', MiAZShortcuts(self)).register_core()
        self.set_service('factory', MiAZFactory(self))
        self.set_service('dialogs', MiAZDialog(self))
        self.set_service('actions', MiAZActions(self))
        workflow = self.set_service('workflow', MiAZWorkflow(self))
        self.set_service('dr', MiAZDR(self))
        self.set_service('progress', MiAZProgress(self))
        self.set_service('secrets', MiAZSecretStore())
        self.set_service('venv', MiAZVenv(self))
        self.set_service('extlibs', MiAZExtLibs(self))
        self.set_service('webserver', MiAZWebServer(self))
        repository = self.set_service('repo', MiAZRepository(self))
        repository.connect('repository-switched', workflow.switch_finish)
        # Owns the parse from filename to MiAZItem. Registered after 'repo'
        # because it reads the repository directory through it.
        self.set_service('index', MiAZDocumentIndex(self))
        self.set_service('massrename', MiAZMassRename(self))
        self.set_service('importdoc', MiAZImportDoc(self))
        self.set_service('document-tabs', MiAZDocumentTabs(self))

    def get_status(self):
        """Return current app status.

        Statuses defined in the class MiAZStatus (backend mod. status.)
        """
        return self._status

    def set_status(self, status: MiAZStatus):
        """
        Set current application status.

        BUSY means a repository is being loaded or switched, and only
        MiAZWorkflow sets it. It is not a general "do not refresh" flag: to hold
        the workspace still while doing bulk work, take a handle from
        workspace.suspend_updates(), which counts holders and coalesces the
        refreshes instead of racing other callers through one global.
        """
        self._status = status

    def get_config_dict(self):
        return self._config

    def set_env(self, ENV: dict):
        """Receive and set the environment when the app is launched.

        Once MiAZ gets the environment, it starts loading basic config.
        """
        self._env = ENV
        self._config['App'] = MiAZConfigApp(self)
        self._config['Repository'] = MiAZConfigRepositories(self)
        self.conf = self.get_config_dict()
        GLib.set_application_name(ENV['APP']['name'])
        self.connect('activate', self._on_activate)

    def get_env(self):
        """Return current environment dictionary."""
        return self._env

    def _on_activate(self, app):
        """Start application workflow.

        As soon as the the application become active, the app workflow
        is started.
        """
        workflow = self.get_service('workflow')
        # Put the optional external-libraries venv on sys.path before plugins
        # load, so a plugin can import its libraries (for example the AI SDKs).
        self.get_service('venv').ensure_on_syspath()
        self.set_service('plugin-system', MiAZPluginSystem(self))
        # Notes are core as of 0.3. Registered before _setup_ui because the
        # workspace menu is assembled there and asks the service for its
        # submenu; the service attaches to the workspace later, when there is
        # one.
        self.set_service('notes', MiAZNotes(self))
        # Projects are core since 0.6, for the same reasons.
        self.set_service('projects', MiAZProjects(self))
        self.get_service('webserver').start()
        self._setup_ui()
        # Offer the optional external-libraries download once, after the active
        # repository's plugins have loaded. 'application-started' fires after
        # load_plugins(), so enabled plugins are known here; 'repository-switch-
        # finished' fires earlier, before plugins load. Guarded to show once.
        self.connect('application-started', self._on_app_started_extlibs)
        workflow.switch_start()
        self.log.debug("Executing MiAZ Desktop mode")

    def _on_app_started_extlibs(self, *_args):
        self.get_service('extlibs').maybe_prompt_first_run()

    def _setup_ui(self):
        """Set up main application window."""
        ENV = self.get_env()

        # Main MiAZ Window
        window = self.add_widget('window', Adw.ApplicationWindow(application=self))
        window.set_default_size(1280, 800)
        _settings = self._get_window_settings()
        if _settings is not None:
            window.set_default_size(
                _settings.get_int('window-width'),
                _settings.get_int('window-height')
            )
            if _settings.get_boolean('window-maximized'):
                window.maximize()
        window.set_icon_name('io.github.t00m.MiAZ')
        window.connect('close-request', self._on_window_close_request)
        window.connect('map', self._on_window_visibility_changed, False)
        window.connect('unmap', self._on_window_visibility_changed, True)
        window.set_default_icon_name('io.github.t00m.MiAZ')

        # Theme
        theme = self.set_service('theme', Gtk.IconTheme.get_for_display(window.get_display()))
        theme.add_search_path(ENV['GPATH']['ICONS'])
        self.log.debug(f"Add ENV['GPATH']['ICONS'] ({ENV['GPATH']['ICONS']}) to the theme search path")
        theme.add_search_path(ENV['GPATH']['FLAGS'])
        theme.add_search_path(ENV['GPATH']['ICONS48'])
        self.log.debug(f"Add ENV['GPATH']['FLAGS'] ({ENV['GPATH']['FLAGS']}) to the theme search path")
        theme.add_search_path(ENV['LPATH']['ICONS'])
        self.log.debug(f"Add ENV['LPATH']['ICONS'] ({ENV['LPATH']['ICONS']}) to the theme search path")
        self.log.debug(f"MiAZ custom icons in: {ENV['GPATH']['ICONS']}")

        # Setup main window contents
        mainbox = self.add_widget('window-mainbox', MiAZMainWindow(self))
        window.set_content(mainbox)

        # FIXME: Setup menu bar
        menubar = self.get_widget('window-menu-app')
        self.set_menubar(menubar)

    def _on_window_visibility_changed(self, _window, paused):
        """Pause the remote poll while the window is off screen.

        A remote repository is listed on a timer, and each tick is a round
        trip. Nothing is waiting for the answer while the window is unmapped,
        so the poll is stopped rather than left running against the link.
        Only the poll is affected: a local repository uses a file monitor,
        which costs nothing to leave armed.
        """
        watcher = self.get_service('watcher')
        if watcher is not None:
            watcher.set_paused(paused)

    def _on_window_close_request(self, *args):
        self.log.debug("Close application requested")
        _settings = self._get_window_settings()
        if _settings is not None:
            window = self.get_widget('window')
            maximized = window.is_maximized()
            width, height = remembered_size(
                window.get_width(), window.get_height(), maximized,
                (_settings.get_int('window-width'),
                 _settings.get_int('window-height')))
            _settings.set_int('window-width', width)
            _settings.set_int('window-height', height)
            _settings.set_boolean('window-maximized', maximized)
        actions = self.get_service('actions')
        actions.exit_app()

    def _get_window_settings(self):
        # GLib aborts the process when reading a missing key, so the schema
        # and every required key must be verified before constructing
        # Gio.Settings. Older installs may have a stale compiled schema.
        required = ('window-width', 'window-height', 'window-maximized')
        source = Gio.SettingsSchemaSource.get_default()
        if source is None:
            return None
        schema = source.lookup('io.github.t00m.MiAZ', True)
        if schema is None:
            self.log.warning("GSettings schema 'io.github.t00m.MiAZ' not found; using window defaults")
            return None
        missing = [k for k in required if not schema.has_key(k)]
        if missing:
            self.log.warning(f"GSettings schema missing keys {missing}; run 'glib-compile-schemas' on the install prefix")
            return None
        return Gio.Settings(schema_id='io.github.t00m.MiAZ')

    def get_plugins_loaded(self):
        return self._plugins_loaded

    def set_plugins_loaded(self, loaded=True):
        self._plugins_loaded = loaded

    def load_plugins(self):
        workspace = self.get_widget('workspace')
        workspace_loaded = workspace is not None

        if workspace_loaded and not self.get_plugins_loaded():
            self.log.debug("Loading plugins...")
            plugin_manager = self.get_service('plugin-system')
            config_plugins = self.get_config('Plugin')
            na = 0  # activated
            nt = 0  # total
            for plugin in plugin_manager.plugins:
                plugin_name = plugin.get_name()
                if plugin_name in RETIRED_PLUGINS:
                    continue
                try:
                    if not plugin_manager.is_plugin_loaded(plugin):
                        plugins_used = config_plugins.load_used().keys() if config_plugins else []
                        if plugin_name in plugins_used:
                            if plugin_manager.load_plugin(plugin):
                                na += 1
                        else:
                            self.log.info(f"Plugin {plugin_name} skipped (not enabled for this repository)")
                    else:
                        na += 1
                except Exception as error:
                    self.log.error(error)
                nt += 1
            self.log.info(f"Plugins activated: {na} of {nt}")
            self.set_plugins_loaded(True)
            failures = plugin_manager.get_load_failures()
            if failures:
                GLib.idle_add(self._notify_plugin_load_failures, len(failures))

    def _notify_plugin_load_failures(self, count):
        """Show one summary toast for plugins that failed to load. Runs on idle
        so the toast overlay exists. Returns False so GLib does not repeat it."""
        dialogs = self.get_service('dialogs')
        if dialogs is not None:
            dialogs.show_toast(format_load_failure_toast(count), timeout=5)
        return False

    def get_config(self, name: str):
        try:
            config = self.get_config_dict()
            return config[name]
        except KeyError:
            return None

    def set_service(self, name: str, service: GObject.GObject) -> GObject.GObject:
        """Register a service, replace it, or with None take it away.

        It used to keep the first one registered and ignore every later call,
        which meant a service could never be removed: a plugin setting its
        service to None on deactivate left it in place, still connected to the
        signals it took and still writing to the repository it was built for.
        The core services are each registered once at startup, so replacing is
        the same thing for them and honest for everyone else.
        """
        if service is None:
            return self._miazobjs['services'].pop(name, None)
        self._miazobjs['services'][name] = service
        return service

    def get_service(self, name):
        """Return a service from the MiAZ objects dictionary."""
        try:
            return self._miazobjs['services'][name]
        except KeyError:
            return None

    def add_widget(self, name: str, widget: Gtk.Widget = None) -> Gtk.Widget or None:
        """Add widget to internal MiAZ objects dictionary."""
        self._miazobjs['widgets'][name] = widget
        return widget

    def get_widget(self, name):
        """Return a widget from the MiAZ objects dictionary."""
        try:
            return self._miazobjs['widgets'][name]
        except KeyError:
            return None

    def get_dialog_parent(self, widget: Gtk.Widget = None) -> Gtk.Window:
        """The window a dialog should open over, so it is never left behind.

        MiAZ has more than one top-level window: Repository settings, the
        rename window, Repository health, the notes list. A dialog presented
        over the main window while one of those is in front opens behind it,
        where the user cannot see it.

        With `widget`, its own window wins: the dialog belongs to whatever the
        user clicked. Without it, the window the user is working in now, then
        the one focused last, then the main window.
        """
        if widget is not None:
            root = widget.get_root() if hasattr(widget, 'get_root') else None
            if _can_host_dialog(root):
                return root
        # The application keeps its windows in focus order. Without a window
        # manager (Xvfb) every window can claim to be active, so the one
        # focused last decides before the plain list of toplevels does.
        last = self.get_active_window()
        if _can_host_dialog(last) and last.is_active():
            return last
        for win in _toplevels():
            if win.is_active() and _can_host_dialog(win):
                return win
        if _can_host_dialog(last):
            return last
        return self.get_widget('window')

    def remove_widget(self, name: str):
        """Forget a widget, and say whether there was one to forget.

        The registry entry is what goes. Both methods here used to call
        widget.dispose() behind a hasattr guard, which never held: PyGObject
        exposes run_dispose(), so the branch was dead and the widget was only
        ever dropped from the dictionary.

        run_dispose() is not the missing half. It breaks a GObject while other
        code may still hold it, which on a widget that is still parented buys a
        crash somewhere else later. A caller that knows a widget is finished
        with should unparent it itself.
        """
        deleted = False
        try:
            self._miazobjs['widgets'].pop(name)
            deleted = True
        except KeyError:
            self.log.debug(f"Widget '{name}' doesn't exists")
        return deleted

    def remove_widgets_with_prefix(self, prefix: str) -> int:
        """Forget every widget whose key starts with prefix. Returns how many."""
        keys = [k for k in list(self._miazobjs['widgets']) if k.startswith(prefix)]
        for key in keys:
            self._miazobjs['widgets'].pop(key)
        return len(keys)

    def get_logger(self):
        return self.log

    def find_widget(self, widget, widget_type=None, widget_id=None):
        """
        Recursively search for a widget inside `widget` by optional type and/or widget name (ID).

        :param widget: The root Gtk.Widget to start the search from.
        :param widget_type: The Gtk.Widget subclass to match (e.g., Gtk.Label), or None to match any type.
        :param widget_id: The widget name (set with set_widget_name()) to match, or None to match any name.
        :return: The first matching Gtk.Widget, or None if not found.
        """
        type_matches = widget_type is None or isinstance(widget, widget_type)
        id_matches = widget_id is None or widget.get_buildable_id() == widget_id

        if type_matches and id_matches:
            return widget

        child = widget.get_first_child()
        while child:
            result = self.find_widget(child, widget_type, widget_id)
            if result:
                return result
            child = child.get_next_sibling()

        return None

    def get_plugin_category_submenu(self, category: str):
        cid = category.lower().replace(' ', '-')
        key = f"workspace-menu-plugins-{cid}"
        category_submenu = self.get_widget(key)
        if category_submenu is None:
            category_submenu = Gio.Menu()
            self.add_widget(key, category_submenu)
        return category_submenu

    def get_plugin_subcategory_submenu(self, category: str, subcategory: str):
        cid = category.lower().replace(' ', '-')
        sid = subcategory.lower().replace(' ', '-')
        key = f"workspace-menu-plugins-{cid}-{sid}"
        subcategory_submenu = self.get_widget(key)
        if subcategory_submenu is None:
            subcategory_submenu = Gio.Menu()
            self.add_widget(key, subcategory_submenu)
        return subcategory_submenu

    def install_plugin_menu(self, category, subcategory):
        """The submenu a plugin's items go in, creating it on first use.

        The plugins section holds one submenu per subcategory, so an action
        reads as Subcategory > action (Annotation > Create a new note). It
        used to hold one per category with the subcategories inside, which
        put most actions three levels down (finding F-08 of the 2026 UI
        redesign). The subcategory names are distinct across categories, so
        the category level carried no information a person needed.

        A submenu is appended the first time it is asked for and looked up by
        key after that: a second plugin declaring the same pair lands in the
        same submenu. get_plugin_category_submenu still answers, for code
        written against the old shape, but that menu is no longer shown.
        """
        subcategory_is_new = self.get_plugin_subcategory_key(category, subcategory) is None
        subcategory_submenu = self.get_plugin_subcategory_submenu(category, subcategory)
        if subcategory_is_new:
            plugins_section = self.get_widget('workspace-plugins-section')
            target = plugins_section if plugins_section is not None else self.get_widget('workspace-menu-selection')
            target.append_submenu(_(subcategory), subcategory_submenu)
        return subcategory_submenu

    def get_plugin_subcategory_key(self, category, subcategory):
        cid = category.lower().replace(' ', '-')
        sid = subcategory.lower().replace(' ', '-')
        return self.get_widget(f"workspace-menu-plugins-{cid}-{sid}")

    def exit(self, *args):
        # Signal handler for CONTROL-C
        self.log.warning("CONTROL-C detected! Exiting gracefully...")
        actions = self.get_service('actions')
        actions.exit_app()  # Quit the GTK main loop
        return True  # Return True to stop further propagation
