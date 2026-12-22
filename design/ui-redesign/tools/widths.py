"""Third pass: the widths the success criteria name (360, 720, 1280).

For each width: is every workspace page reachable (inline switcher or the
bottom bar), and is the primary action of the Documents page (Add) shown?
"""
import json
import os
import sys

OUTDIR = sys.argv[1]
sys.argv = [sys.argv[0], OUTDIR, 'normal']
import drive as D  # noqa: E402
from gi.repository import Gtk  # noqa: E402

D.OUT = OUTDIR
os.makedirs(OUTDIR, exist_ok=True)


def main():
    D.seed(os.environ['HOME'])
    sys.argv = ['miaz']
    from MiAZ.env import ENV
    from MiAZ.miaz import MiAZ
    MiAZ(ENV)
    from MiAZ.frontend.desktop.app import MiAZApp
    app = MiAZApp(application_id='io.github.t00m.MiAZ.UX')
    app.set_env(ENV)
    started = []
    app.connect('application-started', lambda *a: started.append(True))
    app.register(None)
    app.activate()
    D.wait_until(lambda: started and app.get_widget('workspace')
                 and app.get_widget('workspace').is_loaded(), 60)
    D.pump(3)
    win = app.get_widget('window')
    win = win if isinstance(win, Gtk.Window) else win.get_root()
    report = {}
    for width in (360, 720, 1280):
        win.set_default_size(width, 800)
        D.pump(1.5)
        inline = app.get_widget('workspace-view-switcher')
        bar = app.get_widget('workspace-view-switcher-bar')
        add = app.get_widget('headerbar-button-add')
        stack = app.get_widget('workspace').get_stack()
        pages = [stack.get_pages().get_item(i).get_name()
                 for i in range(stack.get_pages().get_n_items())
                 if stack.get_pages().get_item(i).get_visible()]
        report[width] = {
            'actual_width': win.get_width(),
            'inline_switcher_mapped': bool(inline and inline.get_mapped()),
            'bottom_bar_revealed': bool(bar and bar.get_reveal()),
            'add_mapped': bool(add and add.get_mapped()),
            'pages': pages,
        }
        D.shot(f'w{width}')
    with open(os.path.join(OUTDIR, 'widths.json'), 'w') as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))


main()
