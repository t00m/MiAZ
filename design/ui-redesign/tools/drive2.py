"""Second pass: first run, popovers, mass rename, notes, AT-SPI audit."""
import os
import subprocess
import sys

sys.argv_saved = list(sys.argv)
OUTDIR = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else 'normal'
sys.argv = [sys.argv[0], OUTDIR, 'normal']
import drive as D  # noqa: E402  (reuses seed / pump / shot)
from gi.repository import Gtk  # noqa: E402

D.OUT = OUTDIR
os.makedirs(OUTDIR, exist_ok=True)


def atspi(tag):
    proc = subprocess.Popen(['python3', '/work/atspi_dump.py', str(os.getpid()),
                             os.path.join(OUTDIR, f'atspi-{tag}.json'), tag])
    while proc.poll() is None:
        D.pump(0.1)


def walk(w):
    return D.walk(w, [w])


def find_toplevel(cls_name):
    for w in Gtk.Window.get_toplevels():
        if type(w).__name__ == cls_name and w.get_visible():
            return w
    return None


def main():
    home = os.environ['HOME']
    if MODE != 'firstrun':
        D.seed(home)
    sys.argv = ['miaz']
    from MiAZ.env import ENV
    from MiAZ.miaz import MiAZ
    MiAZ(ENV)
    from MiAZ.frontend.desktop.app import MiAZApp
    app = MiAZApp(application_id='io.github.t00m.MiAZ.UX2')
    app.set_env(ENV)
    app.register(None)
    app.activate()

    if MODE == 'firstrun':
        D.pump(6)
        D.shot('01-firstrun')
        atspi('firstrun')
        asst = find_toplevel('MiAZRepoAssistant')
        print('assistant', asst)
        if asst is None:
            return
        for step in range(2, 8):
            btns = [b for b in walk(asst) if isinstance(b, Gtk.Button)
                    and b.get_mapped() and b.is_sensitive()]
            print('step', step, [(b.get_label(), b.get_tooltip_text(),
                                  list(b.get_css_classes())) for b in btns])
            ents = [e for e in walk(asst) if isinstance(e, Gtk.Editable)
                    and e.get_mapped() and isinstance(e, (Gtk.Entry, Gtk.Text))]
            for e in ents:
                if not e.get_text():
                    e.set_text('Family')
            D.pump(0.6)
            D.shot(f'0{step}-firstrun')
            nxt = [b for b in walk(asst) if isinstance(b, Gtk.Button)
                   and b.get_mapped() and b.is_sensitive()
                   and 'suggested-action' in b.get_css_classes()]
            if not nxt:
                break
            nxt[0].emit('clicked')
            D.pump(2)
        return

    D.wait_until(lambda: app.get_widget('workspace') is not None
                 and app.get_widget('workspace').is_loaded(), 60)
    D.pump(3)
    win = app.get_widget('window')
    win = win if isinstance(win, Gtk.Window) else app.get_widget('mainwindow').get_root()
    win.set_default_size(1280, 860)
    D.pump(1)
    atspi('main')

    # popovers
    for key, tag in (('headerbar-button-add', '70-add-menu'),
                     ('headerbar-button-menu-system', '71-main-menu')):
        b = app.get_widget(key)
        if b is not None:
            b.popup()
            D.pump(1)
            D.shot(tag)
            b.popdown()
            D.pump(0.5)

    view = app.get_widget('workspace-view')
    ws = app.get_widget('workspace')
    ws.clear_filters()
    D.pump(1)
    print('after clear_filters', len(view.get_model_filter()))
    sel = view.get_selection()
    sel.unselect_all()
    for i in range(3):
        sel.select_item(i, False)
    D.pump(1)
    b = app.get_widget('headerbar-button-actions')
    if b is not None:
        b.popup()
        D.pump(1)
        D.shot('72-actions-menu')
        b.popdown()
        D.pump(0.5)
    b = app.get_widget('headerbar-button-massrename')
    if b is not None and b.get_mapped():
        b.popup()
        D.pump(1)
        D.shot('73-massrename-menu')
        b.popdown()
        D.pump(0.5)
    # context menu on the column view
    try:
        mb = [w for w in walk(win) if isinstance(w, Gtk.PopoverMenu)]
        print('popovermenus', len(mb))
    except Exception as e:
        print(e)

    # mass rename date dialog
    if app.lookup_action('massrename-date'):
        app.activate_action('massrename-date', None)
        D.pump(2.5)
        D.shot('74-massrename-date')
        atspi('massrename')
        d = win.get_visible_dialog()
        if d:
            d.force_close()
        for w in Gtk.Window.get_toplevels():
            if w is not win and w.get_visible():
                w.close()
        D.pump(1)

    # Notes page and Browser page
    for page, tag in (('notes-all', '80-notes-page'),
                      ('workspace-browser', '81-browser-page')):
        try:
            ws.show_stack_page(page)
            D.pump(3)
            D.shot(tag)
        except Exception as e:
            print('page', page, e)
    ws.show_stack_page('workspace-default')
    D.pump(1)

    # Repository management
    if app.lookup_action('repo-management'):
        app.activate_action('repo-management', None)
        D.pump(2.5)
        D.shot('62-repositories')
        d = win.get_visible_dialog()
        if d:
            d.force_close()
        for w in Gtk.Window.get_toplevels():
            if w is not win and w.get_visible():
                w.close()
        D.pump(1)

    # Repo settings: plugins tab
    if app.lookup_action('repo-settings'):
        app.activate_action('repo-settings', None)
        D.pump(3)
        top = [w for w in Gtk.Window.get_toplevels() if w is not win and w.get_visible()]
        root = top[0] if top else win
        for w in walk(root):
            if type(w).__name__ == 'ViewStack':
                names = []
                pages = w.get_pages()
                for i in range(pages.get_n_items()):
                    names.append(pages.get_item(i).get_name())
                print('repo-settings stack', names)
                for n in names:
                    w.set_visible_child_name(n)
                    D.pump(1.5)
                    D.shot(f'61-repo-settings-{n}')
                break
        for w in top:
            w.close()
        d = win.get_visible_dialog()
        if d:
            d.force_close()
        D.pump(1)

    # Shortcuts
    if app.lookup_action('app-shortcuts'):
        app.activate_action('app-shortcuts', None)
        D.pump(2.5)
        D.shot('63-shortcuts')
        for w in Gtk.Window.get_toplevels():
            if w is not win and w.get_visible():
                w.close()
        d = win.get_visible_dialog()
        if d:
            d.force_close()
        D.pump(1)

    # Keyboard: tab order through main window, record focus chain
    chain = []
    view.cv.grab_focus() if hasattr(view, 'cv') else None
    D.pump(0.3)
    for _ in range(40):
        win.child_focus(Gtk.DirectionType.TAB_FORWARD)
        D.pump(0.05)
        f = win.get_focus()
        chain.append(None if f is None else
                     f"{type(f).__name__}:{(D.label_of(f) or '')[:30]}")
    with open(os.path.join(OUTDIR, 'focus-chain.txt'), 'w') as fh:
        fh.write('\n'.join(str(c) for c in chain))
    print('done', flush=True)


main()
