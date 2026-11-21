#!/usr/bin/python3
"""Screenshot every MiAZ window, for UI review: main views, dialogs, settings.

Env: THEME=light|dark  WIDTH=1360  HEIGHT=880  SIDEBAR=0|1  MAINONLY=1  OUT=<dir> (required)
Use a throwaway HOME, never your real ~/.MiAZ. Each PNG is flattened onto the theme's
window colour when PIL is installed.

HOME=<scratch>/home GDK_DEBUG=no-portals THEME=dark OUT=<dir> PYTHONPATH=. python3 scripts/devel/ui_tour.py
"""
import os
import sys

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
from gi.repository import GLib, Gtk, Gsk, Adw

THEME = os.environ.get('THEME', 'light')
W = int(os.environ.get('WIDTH', '1360'))
H = int(os.environ.get('HEIGHT', '880'))
if not os.environ.get('OUT'):
    sys.exit('usage: OUT=<dir> [THEME=light|dark] [WIDTH=] [HEIGHT=] [SIDEBAR=0|1] [MAINONLY=1] '
             'PYTHONPATH=. python3 scripts/devel/ui_tour.py (run with a throwaway HOME)')
OUT = os.environ['OUT']
os.makedirs(OUT, exist_ok=True)

sys.argv = ['miaz']
from MiAZ.env import ENV
from MiAZ.miaz import MiAZ
MiAZ(ENV)
_o = Adw.ApplicationWindow.set_default_size
Adw.ApplicationWindow.set_default_size = lambda s, w, h: _o(s, W, H)

_present = Adw.Dialog.present


def _floating(self, parent=None):
    w, h = self.get_content_width(), self.get_content_height()
    if (w > 0 or h > 0) and self.get_child() is not None:
        self.get_child().set_size_request(min(w, W) if w > 0 else -1, h)
    _present(self, None)


Adw.Dialog.present = _floating

from MiAZ.frontend.desktop.app import MiAZApp

app = MiAZApp(application_id=f'io.github.t00m.MiAZ.Tour{THEME}{W}')
app.set_env(ENV)
state = {}
PLUGINS = ['MiAZContacts', 'MiAZOikos', 'MiAZDoctor', 'MiAZInsights', 'MiAZExport2Dir',
           'MiAZProjectMgt', 'MiAZPeriodicity', 'MiAZRelated']


try:
    from PIL import Image
except ImportError:
    Image = None
    print("note: PIL not found, PNGs keep a transparent background", flush=True)

BACKGROUND = {'light': '#fafafb', 'dark': '#222226'}


def flatten(path):
    """Composite the capture onto the theme's window colour (it is transparent)."""
    if Image is None:
        return
    shot = Image.open(path).convert('RGBA')
    flat = Image.new('RGBA', shot.size, BACKGROUND.get(THEME, BACKGROUND['light']))
    flat.alpha_composite(shot)
    flat.convert('RGB').save(path)


def remap(widget):
    widget.set_visible(False)
    widget.set_visible(True)


def shoot(widget, name):
    snapshot = Gtk.Snapshot()
    Gtk.Widget.do_snapshot(widget, snapshot)
    node = snapshot.to_node()
    if node is None:
        print(f"  {name}: EMPTY", flush=True)
        return
    renderer = Gsk.CairoRenderer()
    renderer.realize(None)
    texture = renderer.render_texture(node, None)
    path = os.path.join(OUT, f"{name}.png")
    texture.save_to_png(path)
    flatten(path)
    renderer.unrealize()
    print(f"  SHOT {name} {texture.get_width()}x{texture.get_height()}", flush=True)


def toplevels():
    return [w for w in Gtk.Window.list_toplevels() if w.get_visible()]


def info(name):
    for i in app.get_service('plugin-system').plugins:
        if i.get_name() == name:
            return i
    return None


def view():
    return app.get_widget('workspace-view')


def select(*rows):
    sel = view().get_selection()
    sel.unselect_all()
    for r in rows:
        sel.select_item(r, False)


def close_extra():
    win = app.get_widget('window')
    for w in toplevels():
        if w is not win:
            w.close()


def capture(name, action, wait=2.0):
    """Run action, then shoot the newest window (or the main window)."""
    before = {}
    yield 0.5, lambda: before.setdefault('w', set(toplevels()))
    yield 0.5, action
    yield wait, lambda: None
    target = {}

    def pick():
        new = [w for w in toplevels() if w not in before['w']]
        target['w'] = new[-1] if new else app.get_widget('window')
    yield 0.3, pick
    yield 0.8, lambda: remap(target['w'])
    yield 1.5, lambda: shoot(target['w'], name)
    yield 0.8, close_extra


def steps():
    win = app.get_widget('window')
    ws = app.get_widget('workspace')
    system = app.get_service('plugin-system')
    actions = app.get_service('actions')
    for name in PLUGINS:
        i = info(name)
        if i is not None and not i.is_loaded():
            yield 1, lambda i=i: system.load_plugin(i)
    yield 3, lambda: None
    dd = app.get_widget('ws-dropdowns')['Date']
    m = dd.get_model()
    yield 1, lambda: dd.set_selected(next(i for i in range(len(m))
                                          if getattr(m.get_item(i), 'preset', None) == 'all-documents'))
    yield 3, lambda: app.get_widget('main-split-view').set_show_sidebar(os.environ.get('SIDEBAR', '1') == '1')

    for vname in ('details', 'grid', 'timeline', 'conversation', 'filenames', 'contacts', 'oikos'):
        if vname not in getattr(ws, '_view_buttons', {}):
            print(f"  no view {vname}", flush=True)
            continue
        yield from capture(f'view-{vname}', lambda v=vname: ws.show_view(v),
                           wait=12 if vname == 'grid' else 3)
    yield 1, lambda: ws.show_view('details')
    yield from capture('main-selection', lambda: select(0, 3, 4))
    yield from capture('main-review', lambda: app.get_widget('workspace-togglebutton-pending-docs').set_active(True))
    yield 1, lambda: app.get_widget('workspace-togglebutton-pending-docs').set_active(False)
    yield from capture('main-empty-filter', lambda: app.get_widget('searchentry').set_text('zzzz-nothing'))
    yield 1, lambda: app.get_widget('searchentry').set_text('')
    yield 2, lambda: select(0)
    yield from capture('main-preview', lambda: app.get_widget('headerbar-button-preview').set_active(True), wait=4)
    yield 1, lambda: app.get_widget('headerbar-button-preview').set_active(False)
    yield from capture('page-notes', lambda: ws.show_stack_page('notes-all'))
    yield from capture('page-insights', lambda: app.activate_action('plugin-menuitem-MiAZInsights-open', None), wait=12)
    yield 1, lambda: ws.show_stack_page('workspace-default')

    if os.environ.get('MAINONLY'):
        yield 1, lambda: app.quit()
        return
    yield 1, lambda: select(0)
    yield from capture('dlg-rename', lambda: actions.document_rename(), wait=3)
    yield 1, lambda: select(0, 3, 4)
    from MiAZ.backend.models import Country, Concept
    mr = app.get_service('massrename')
    yield from capture('dlg-massrename-country', lambda: mr.rename_field(None, None, Country))
    yield from capture('dlg-massrename-date', lambda: mr.rename_date(None, None, None))
    yield from capture('dlg-massrename-concept', lambda: mr.rename_concept(None, None, Concept))
    yield from capture('dlg-export2dir', lambda: app.activate_action('plugin-menuitem-MiAZExport2Dir-export', None))
    yield from capture('dlg-oikos-set', lambda: app.activate_action('plugin-menuitem-MiAZOikos-set', None))
    yield 1, lambda: select(0)
    yield from capture('dlg-note-new', lambda: app.activate_action('plugin-menuitem-MiAZNotes-doc', None)
                       if app.lookup_action('plugin-menuitem-MiAZNotes-doc') else app.get_service('notes')._on_new_doc_note())
    yield from capture('dlg-doctor', lambda: app.activate_action('plugin-menuitem-MiAZDoctor-run', None), wait=25)
    contacts = app.get_widget('plugin-MiAZContacts')
    if contacts is not None:
        yield from capture('dlg-contacts', lambda: contacts.open_manager())
        yield from capture('dlg-contact-new', lambda: contacts.make_manager()._edit('BANKX'))

    def repo(section, page=None):
        def run():
            actions.show_repository_settings()
            app.get_widget('repository-settings-nav').show(section, page)
        return run
    yield from capture('settings-general', repo('settings', 'Repository-self'))
    yield from capture('settings-countries', repo('metadata', 'Country'))
    yield from capture('settings-plugins', repo('plugins'))
    yield from capture('settings-documents', repo('settings', 'Documents'))
    yield from capture('app-settings', lambda: actions.show_app_settings())
    yield from capture('help', lambda: actions.open_help('first-steps'), wait=5)
    yield from capture('assistant', lambda: actions.show_repository_assistant())
    yield 1, lambda: app.quit()


def advance():
    if 'gen' not in state:
        state['gen'] = steps()
    try:
        delay, action = next(state['gen'])
    except StopIteration:
        app.quit()
        return False

    def later():
        try:
            action()
        except Exception as error:
            print(f"  step failed: {type(error).__name__}: {error}", flush=True)
        GLib.idle_add(advance)
        return False
    GLib.timeout_add(int(delay * 1000), later)
    return False


def on_started(*args):
    if THEME == 'dark':
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)

    def ready():
        ws = app.get_widget('workspace')
        if ws is not None and ws.is_loaded():
            advance()
            return False
        return True
    GLib.timeout_add(500, ready)


app.connect('application-started', on_started)
app.run([])
print("DONE", flush=True)
