"""Walk the AT-SPI tree of a process and report unnamed interactive nodes."""
import json
import sys

import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi  # noqa: E402

PID = int(sys.argv[1])
OUT = sys.argv[2]
TAG = sys.argv[3]

INTERACTIVE = {'push button', 'toggle button', 'combo box', 'check box',
               'radio button', 'menu item', 'entry', 'text', 'spin button',
               'switch', 'link', 'slider', 'page tab', 'list item',
               'tree item', 'table cell'}

desktop = Atspi.get_desktop(0)
apps = [desktop.get_child_at_index(i) for i in range(desktop.get_child_count())]
target = [a for a in apps if a is not None and a.get_process_id() == PID]
result = {'tag': TAG, 'roles': {}, 'unnamed': [], 'total': 0,
          'focusable_unnamed': 0, 'apps': [a.get_name() for a in apps if a]}


def visit(node, depth, path):
    if node is None or depth > 60:
        return
    try:
        role = node.get_role_name()
        name = node.get_name() or ''
        states = node.get_state_set()
        showing = states.contains(Atspi.StateType.SHOWING)
        focusable = states.contains(Atspi.StateType.FOCUSABLE)
        desc = node.get_description() or ''
    except Exception:
        return
    if showing:
        result['total'] += 1
        result['roles'][role] = result['roles'].get(role, 0) + 1
        if role in INTERACTIVE and not name.strip():
            result['unnamed'].append({'role': role, 'path': path[-3:],
                                      'focusable': focusable,
                                      'description': desc})
            if focusable:
                result['focusable_unnamed'] += 1
    try:
        n = node.get_child_count()
    except Exception:
        n = 0
    for i in range(min(n, 400)):
        try:
            child = node.get_child_at_index(i)
        except Exception:
            continue
        label = ''
        try:
            label = f"{child.get_role_name()}:{(child.get_name() or '')[:30]}"
        except Exception:
            pass
        visit(child, depth + 1, path + [label])


for app in target:
    visit(app, 0, [app.get_name()])
with open(OUT, 'w') as fh:
    json.dump(result, fh, indent=1)
print('atspi', TAG, result['total'], len(result['unnamed']), flush=True)
