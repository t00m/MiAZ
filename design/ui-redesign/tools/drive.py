"""Drive MiAZ for the UX baseline: seed, start, capture, audit.

Run inside the miaz-ux container with HOME pointing at a throwaway dir.
Usage: python3 drive.py <outdir> [firstrun]
"""
import json
import os
import random
import subprocess
import sys
import time

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import GLib, Gio, Gtk  # noqa: E402

OUT = sys.argv[1]
MODE = sys.argv[2] if len(sys.argv) > 2 else 'normal'
os.makedirs(OUT, exist_ok=True)
REPORT = {}

SENDERS = {'BANKX': 'Bank X', 'ACME': 'ACME Energy', 'CITY': 'City Council',
           'TAXAG': 'Tax Agency', 'INSUR': 'Insurance Co', 'SCHOOL': 'The School',
           'TELCO': 'Telco', 'DOCTOR': 'Family Doctor'}
PEOPLE = {'JOHNDOE': 'John Doe', 'JANEDOE': 'Jane Doe', 'FAMILY': 'Family'}
COUNTRIES = {'ES': 'Spain', 'DE': 'Germany', 'PT': 'Portugal'}
GROUPS = {'FIN': 'Finance', 'HOU': 'Housing', 'ADM': 'Administration',
          'EDU': 'Education', 'HEA': 'Health'}
PURPOSES = {'INV': 'Invoice', 'NTF': 'Notification', 'RPT': 'Report',
            'CTR': 'Contract', 'RCP': 'Receipt'}
CONCEPTS = ['electricity', 'mortgage', 'water_bill', 'annual_tax', 'grades',
            'policy_renewal', 'phone_bill', 'checkup', 'permit', 'statement']

MINIPDF = (b'%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n'
           b'2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n'
           b'3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj\n'
           b'trailer<</Root 1 0 R>>\n%%EOF\n')


def write(path, payload):
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh)


def seed(home):
    rnd = random.Random(7)
    root = os.path.join(home, 'Documents', 'Family')
    conf = os.path.join(root, '.conf')
    os.makedirs(conf, exist_ok=True)
    write(os.path.join(conf, 'repo.json'), {'FORMAT': 1})
    write(os.path.join(conf, 'countries-used.json'), COUNTRIES)
    write(os.path.join(conf, 'groups-used.json'), GROUPS)
    write(os.path.join(conf, 'purposes-used.json'), PURPOSES)
    write(os.path.join(conf, 'senders-used.json'), SENDERS)
    write(os.path.join(conf, 'recipients-used.json'), PEOPLE)
    people = dict(SENDERS)
    people.update(PEOPLE)
    write(os.path.join(conf, 'people-available.json'), people)
    write(os.path.join(conf, 'people-used.json'), people)
    write(os.path.join(conf, 'plugins-used.json'),
          {'MiAZProjectMgt': 'Project management',
           'MiAZPeriodicity': 'Periodicity'})
    names = set()
    while len(names) < 60:
        y = rnd.choice([2024, 2025, 2026])
        m = rnd.randint(1, 12)
        d = rnd.randint(1, 28)
        names.add(f'{y}{m:02d}{d:02d}-{rnd.choice(list(COUNTRIES))}-'
                  f'{rnd.choice(list(GROUPS))}-{rnd.choice(list(SENDERS))}-'
                  f'{rnd.choice(list(PURPOSES))}-{rnd.choice(CONCEPTS)}-'
                  f'{rnd.choice(list(PEOPLE))}.pdf')
    # Pending: values the repository does not know.
    names.add('20260401-ES-FIN-STRANGER-INV-unknown_sender-JOHNDOE.pdf')
    names.add('20260402-FR-HOU-ACME-INV-foreign_country-JOHNDOE.pdf')
    for n in names:
        with open(os.path.join(root, n), 'wb') as fh:
            fh.write(MINIPDF)
    # Inbox folder for import tasks
    inbox = os.path.join(home, 'Downloads')
    os.makedirs(inbox, exist_ok=True)
    for i in range(20):
        with open(os.path.join(inbox, f'scan_{i:03d}.pdf'), 'wb') as fh:
            fh.write(MINIPDF)
    etc = os.path.join(home, '.MiAZ', 'etc')
    os.makedirs(etc, exist_ok=True)
    beta = os.path.join(home, 'Documents', 'Work')
    os.makedirs(os.path.join(beta, '.conf'), exist_ok=True)
    write(os.path.join(beta, '.conf', 'repo.json'), {'FORMAT': 1})
    repos = {'Family': {'description': 'Family', 'path': root},
             'Work': {'description': 'Work', 'path': beta}}
    write(os.path.join(etc, 'repos-used.json'), repos)
    write(os.path.join(etc, 'repos-available.json'), repos)
    write(os.path.join(etc, 'MiAZ-application.json'),
          {'current': 'Family', 'source': root})
    return root


def pump(seconds=0.2):
    ctx = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        while ctx.pending():
            ctx.iteration(False)
        time.sleep(0.005)


def wait_until(pred, timeout=30):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        pump(0.05)
        try:
            if pred():
                return True
        except Exception:
            pass
    return False


def shot(name):
    pump(0.8)
    path = os.path.join(OUT, f'{name}.png')
    subprocess.run(['import', '-window', 'root', path], check=False)
    # Crop to the union of visible toplevels.
    boxes = []
    for w in Gtk.Window.get_toplevels():
        if w.get_visible() and w.get_width() > 1:
            boxes.append((w.get_width(), w.get_height()))
    print('shot', name, boxes, flush=True)


# ------------------------------------------------------------------ menus
def menu_items(model, depth=0, out=None):
    out = [] if out is None else out
    if model is None:
        return out
    for i in range(model.get_n_items()):
        label = model.get_item_attribute_value(i, 'label', None)
        action = model.get_item_attribute_value(i, 'action', None)
        accel = model.get_item_attribute_value(i, 'accel', None)
        sec = model.get_item_link(i, 'section')
        sub = model.get_item_link(i, 'submenu')
        entry = {'depth': depth,
                 'label': label.unpack() if label else None,
                 'action': action.unpack() if action else None,
                 'accel': accel.unpack() if accel else None,
                 'kind': 'section' if sec else 'submenu' if sub else 'item'}
        out.append(entry)
        if sec:
            menu_items(sec, depth, out)
        if sub:
            menu_items(sub, depth + 1, out)
    return out


# ------------------------------------------------------------------ a11y
def walk(widget, out, path=''):
    child = widget.get_first_child()
    while child is not None:
        out.append(child)
        walk(child, out)
        child = child.get_next_sibling()
    return out


def label_of(w):
    for getter in ('get_label', 'get_title', 'get_text', 'get_tooltip_text'):
        fn = getattr(w, getter, None)
        if fn:
            try:
                v = fn()
            except Exception:
                v = None
            if v:
                return v
    return None


def audit_window(win, tag):
    widgets = walk(win, [win])
    findings = []
    focusable = 0
    for w in widgets:
        if not w.get_mapped():
            continue
        cls = type(w).__name__
        interactive = isinstance(w, (Gtk.Button, Gtk.MenuButton, Gtk.ToggleButton,
                                     Gtk.DropDown, Gtk.Switch, Gtk.CheckButton))
        if w.get_focusable() or interactive:
            focusable += 1
        if not interactive:
            continue
        text = None
        if isinstance(w, (Gtk.Button,)):
            text = w.get_label()
        if isinstance(w, Gtk.MenuButton):
            text = w.get_label()
        tooltip = w.get_tooltip_text()
        # an icon-only button with neither label nor tooltip
        if not text and not tooltip:
            icon = None
            if hasattr(w, 'get_icon_name'):
                try:
                    icon = w.get_icon_name()
                except Exception:
                    pass
            alloc = w.get_allocation()
            findings.append({'class': cls, 'icon': icon,
                             'name': w.get_name(),
                             'w': alloc.width, 'h': alloc.height,
                             'css': list(w.get_css_classes())})
        alloc = w.get_allocation()
        if 0 < alloc.width < 24 or 0 < alloc.height < 24:
            findings.append({'class': cls, 'small_target': True,
                             'label': text or tooltip,
                             'w': alloc.width, 'h': alloc.height})
    REPORT.setdefault('a11y', {})[tag] = {
        'mapped_interactive_or_focusable': focusable,
        'findings': findings}


def headerbar_inventory(app):
    hb = app.get_widget('headerbar')
    items = []
    for w in walk(hb, []):
        if not w.get_mapped():
            continue
        if isinstance(w, (Gtk.Button, Gtk.MenuButton, Gtk.ToggleButton)):
            items.append({'class': type(w).__name__,
                          'label': getattr(w, 'get_label', lambda: None)(),
                          'tooltip': w.get_tooltip_text(),
                          'icon': getattr(w, 'get_icon_name', lambda: None)()})
    return items


def main():
    home = os.environ['HOME']
    if MODE != 'firstrun':
        seed(home)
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

    if MODE == 'firstrun':
        pump(6)
        for i, w in enumerate(Gtk.Window.get_toplevels()):
            print('toplevel', type(w).__name__, w.get_title(), w.get_visible())
        shot('01-firstrun-welcome')
        asst = None
        for w in Gtk.Window.get_toplevels():
            if type(w).__name__ == 'MiAZRepoAssistant':
                asst = w
        if asst is not None:
            audit_window(asst, 'assistant')
            REPORT['assistant_attrs'] = [a for a in dir(asst) if not a.startswith('__')][:0]
            # Walk pages: press the visible suggested-action button repeatedly.
            for step in range(2, 6):
                btns = [b for b in walk(asst, []) if isinstance(b, Gtk.Button)
                        and b.get_mapped() and b.is_sensitive()
                        and 'suggested-action' in b.get_css_classes()]
                print('step', step, [b.get_label() for b in btns])
                if not btns:
                    break
                # Fill the name entry if present
                for e in walk(asst, []):
                    if isinstance(e, (Gtk.Entry, Gtk.Editable)) and e.get_mapped() \
                            and hasattr(e, 'set_text') and not e.get_text():
                        try:
                            e.set_text('Family')
                        except Exception:
                            pass
                pump(0.5)
                btns = [b for b in walk(asst, []) if isinstance(b, Gtk.Button)
                        and b.get_mapped() and b.is_sensitive()
                        and 'suggested-action' in b.get_css_classes()]
                shot(f'0{step}-firstrun-step')
                if btns:
                    btns[0].emit('clicked')
                    pump(1.5)
        with open(os.path.join(OUT, 'report-firstrun.json'), 'w') as fh:
            json.dump(REPORT, fh, indent=1, default=str)
        return

    wait_until(lambda: started and app.get_widget('workspace')
               and app.get_widget('workspace').is_loaded(), 60)
    pump(3)
    win = app.get_widget('window') or app.get_widget('mainwindow')
    win = win if isinstance(win, Gtk.Window) else win.get_root()
    ws = app.get_widget('workspace')

    # --- widths
    for width, tag in ((1280, 'wide'), (1024, 'laptop'), (800, 'narrow'),
                       (560, 'very-narrow')):
        win.set_default_size(width, 860)
        win.unmaximize()
        pump(1.2)
        shot(f'10-main-{tag}')
        REPORT.setdefault('widths', {})[tag] = {
            'width': win.get_width(), 'height': win.get_height(),
            'sidebar_shown': app.get_widget('main-split-view').get_show_sidebar(),
            'sidebar_collapsed': app.get_widget('main-split-view').get_collapsed()}
    win.set_default_size(1280, 860)
    pump(1.2)

    REPORT['headerbar_idle'] = headerbar_inventory(app)
    audit_window(win, 'main-idle')

    # --- menus
    REPORT['menus'] = {
        'app': menu_items(app.get_widget('window-menu-app')),
        'add': menu_items(app.get_widget('headerbar-add-menu')),
        'selection': menu_items(app.get_widget('workspace-menu-selection')),
    }
    for key in ('massrename-menu',):
        m = app.get_widget(key)
        if isinstance(m, Gio.MenuModel):
            REPORT['menus'][key] = menu_items(m)
    REPORT['app_actions'] = sorted(app.list_actions())
    REPORT['accels'] = {a: app.get_accels_for_action(f'app.{a}')
                        for a in app.list_actions()
                        if app.get_accels_for_action(f'app.{a}')}

    # --- sidebar dropdowns / filter widgets
    dd = app.get_widget('ws-dropdowns') or {}
    REPORT['sidebar_dropdowns'] = sorted(dd.keys())
    REPORT['plugin_dropdowns'] = len(app.get_widget('plugin-dropdowns') or [])

    # --- views
    view_names = []
    try:
        stack = ws.get_stack()
        pages = stack.get_pages()
        for i in range(pages.get_n_items()):
            p = pages.get_item(i)
            view_names.append({'name': p.get_name(), 'title': p.get_title(),
                               'visible': p.get_visible()})
    except Exception as e:
        view_names = str(e)
    REPORT['workspace_pages'] = view_names
    for v in ('details', 'grid', 'timeline', 'conversations', 'filenames'):
        try:
            ws.show_view(v)
            pump(1.2)
            shot(f'20-view-{v}')
        except Exception as e:
            REPORT.setdefault('errors', []).append(f'view {v}: {e}')
    ws.show_view('details')
    pump(1)

    # --- counts
    view = app.get_widget('workspace-view')
    try:
        REPORT['displayed'] = len(view.get_model_filter())
        REPORT['store'] = len(view.store)
    except Exception as e:
        REPORT['displayed'] = str(e)
    idx = app.get_service('index')
    try:
        REPORT['pending'] = len(idx.pending())
    except Exception as e:
        REPORT['pending'] = str(e)

    # --- review toggle label
    rv = app.get_widget('workspace-togglebutton-pending-docs')
    if rv is not None:
        REPORT['review_button'] = {'label': rv.get_label(), 'tooltip': rv.get_tooltip_text(),
                                   'visible': rv.get_visible()}
        rv.set_active(True)
        pump(1.5)
        shot('30-review-mode')
        REPORT['displayed_review'] = len(view.get_model_filter())
        rv.set_active(False)
        pump(1)

    # --- filter to nothing: empty state
    se = app.get_widget('searchentry')
    if se is not None:
        se.set_text('zzzz-no-match')
        pump(1.5)
        shot('31-empty-search')
        se.set_text('')
        pump(1)

    # --- filter task 4: invoices from one sender in 2025
    try:
        ddsent = dd['SentBy']
        m = ddsent.get_model()
        for i in range(len(m)):
            if m.get_item(i).id == 'BANKX':
                ddsent.set_selected(i)
        ddp = dd['Purpose']
        m = ddp.get_model()
        for i in range(len(m)):
            if m.get_item(i).id == 'INV':
                ddp.set_selected(i)
        pump(1)
        shot('32-filtered-sender-invoice')
        REPORT['task4_after_two_dropdowns'] = len(view.get_model_filter())
        dm = dd['Date'].get_model()
        REPORT['date_presets'] = [getattr(dm.get_item(i), 'preset', None) or
                                  getattr(dm.get_item(i), 'title', None)
                                  for i in range(len(dm))]
    except Exception as e:
        REPORT.setdefault('errors', []).append(f'task4: {e}')
    try:
        ws.clear_filters()
    except Exception:
        pass
    pump(1)

    # --- selection, headerbar change
    sel = view.get_selection()
    sel.unselect_all()
    sel.select_item(0, True)
    pump(1)
    REPORT['headerbar_one_selected'] = headerbar_inventory(app)
    shot('40-one-selected')
    sel.select_item(1, False)
    sel.select_item(2, False)
    pump(1)
    REPORT['headerbar_three_selected'] = headerbar_inventory(app)
    shot('41-three-selected')

    # --- preview pane
    sel.unselect_all()
    sel.select_item(0, True)
    pump(0.5)
    btn = app.get_widget('headerbar-button-preview')
    if btn is not None:
        try:
            btn.set_active(not btn.get_active())
        except Exception:
            btn.emit('clicked')
        pump(2)
        shot('42-preview')
        try:
            btn.set_active(not btn.get_active())
        except Exception:
            btn.emit('clicked')
        pump(1)

    # --- rename dialog
    try:
        app.get_service('actions').document_rename()
        pump(3)
        dlg = app.get_widget('dialog-rename')
        shot('50-rename-dialog')
        if dlg is not None:
            root = dlg if isinstance(dlg, Gtk.Window) else dlg.get_root()
            audit_window(root, 'rename')
            REPORT['rename_size'] = (root.get_width(), root.get_height())
            REPORT['rename_buttons'] = [
                (type(b).__name__, b.get_label(), b.get_tooltip_text())
                for b in walk(root, []) if isinstance(b, (Gtk.Button, Gtk.MenuButton))
                and b.get_mapped()]
            REPORT['rename_entries'] = sum(
                1 for b in walk(root, []) if isinstance(b, (Gtk.Entry, Gtk.DropDown))
                and b.get_mapped())
            root.close()
            pump(1)
    except Exception as e:
        REPORT.setdefault('errors', []).append(f'rename: {e!r}')

    # --- mass rename (date)
    # --- settings
    for action, tag in (('show_app_settings', '60-app-settings'),):
        try:
            getattr(app.get_service('actions'), action)()
            pump(2.5)
            shot(tag)
        except Exception as e:
            REPORT.setdefault('errors', []).append(f'{action}: {e!r}')
    # close any dialogs presented on the window
    try:
        d = win.get_visible_dialog()
        if d:
            audit_window(win, 'app-settings')
            d.force_close()
            pump(1)
    except Exception as e:
        REPORT.setdefault('errors', []).append(f'close dialog: {e!r}')
    for act in ('settings-repo', 'repository-settings', 'repo-settings'):
        if app.lookup_action(act):
            app.activate_action(act, None)
            pump(3)
            shot('61-repo-settings')
            d = win.get_visible_dialog()
            if d:
                audit_window(win, 'repo-settings')
                # cycle tabs
                for st in walk(d, []):
                    if isinstance(st, Gtk.Stack) or type(st).__name__ == 'ViewStack':
                        pass
                d.force_close()
                pump(1)
            break
    for act in ('repository-manage', 'repositories', 'manage-repositories'):
        if app.lookup_action(act):
            app.activate_action(act, None)
            pump(2.5)
            shot('62-repositories')
            d = win.get_visible_dialog()
            if d:
                d.force_close()
                pump(1)
            break
    for act in ('shortcuts',):
        if app.lookup_action(act):
            app.activate_action(act, None)
            pump(2.5)
            shot('63-shortcuts')
            for w in Gtk.Window.get_toplevels():
                if w is not win and w.get_visible():
                    w.close()
            d = win.get_visible_dialog()
            if d:
                d.force_close()
            pump(1)

    # --- notes page
    try:
        ws.show_stack_page('workspace-notes') if ws.get_stack_page('workspace-notes') else None
    except Exception:
        pass

    with open(os.path.join(OUT, 'report.json'), 'w') as fh:
        json.dump(REPORT, fh, indent=1, default=str)
    print('done', flush=True)


if __name__ == "__main__":
    main()
