"""Which widgets set the window's minimum width when narrow."""
import os
import sys

OUTDIR = sys.argv[1]
sys.argv = [sys.argv[0], OUTDIR, 'normal']
import drive as D  # noqa: E402
from gi.repository import Gtk  # noqa: E402
D.OUT = OUTDIR


def walk(w, depth, out):
    mn = w.measure(Gtk.Orientation.HORIZONTAL, -1)[0]
    if mn >= 40 and w.get_visible():
        out.append((depth, mn, type(w).__name__, w.get_name(),
                    ','.join(w.get_css_classes())))
    c = w.get_first_child()
    while c is not None:
        walk(c, depth + 1, out)
        c = c.get_next_sibling()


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
    win.set_default_size(360, 800)
    D.pump(1.5)
    out = []
    walk(win, 0, out)
    for d, mn, t, n, c in out:
        if d < 40 and mn >= 30 and d >= 8:
            print('  ' * d + f'{mn:4d} {t} {n} [{c}]')


main()
