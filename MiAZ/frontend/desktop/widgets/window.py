# File: window.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Custom Window widget

from gi.repository import Adw
from gi.repository import Gdk, Gtk

from MiAZ.backend.log import MiAZLog


class MiAZCustomWindow(Adw.Window):

    def __init__(self, app, name, title, **kwargs):
        super().__init__(**kwargs)
        self.app = app
        # Known to the application, so it is in the focus order that
        # app.get_dialog_parent() reads.
        self.set_application(app)
        self.name = name
        self.title = title
        self.set_title(title)
        logname = f"Miaz.{name.replace('-', '.').title()}"
        self.log = MiAZLog(logname)
        self.app.add_widget(f'window-{name}', self)
        self.connect('close-request', self._on_window_close_request)
        evk = Gtk.EventControllerKey.new()
        self.add_controller(evk)
        evk.connect("key-pressed", self._on_key_press)

        self._get_services()
        self._setup_window()
        self._build_ui()

    def _setup_window(self):
        headerbar = self.app.add_widget(f'window-{self.name}-headerbar', Adw.HeaderBar())
        self.mainbox = self.factory.create_box_vertical(margin=0, spacing=0, hexpand=True, vexpand=True)
        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(headerbar)
        toolbar_view.set_content(self.mainbox)
        toast_overlay = Adw.ToastOverlay()
        toast_overlay.set_child(toolbar_view)
        self.set_content(toast_overlay)

    def _get_services(self):
        self.icman = self.app.get_service('icons')
        self.factory = self.app.get_service('factory')
        self.actions = self.app.get_service('actions')
        self.config = self.app.get_config_dict()

    def _on_window_close_request(self, window):
        return False

    def _on_key_press(self, event, keyval, keycode, state):
        keyname = Gdk.keyval_name(keyval)
        self.log.debug(f"Key pressed: {keyname}")
        if keyname == 'Escape':
            self.close()

    def _build_ui(self):
        pass

