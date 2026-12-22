#!/bin/bash
# Mount the checkout at /src (read-only) and this folder at /work. Output: /work/out/<run>.
export HOME=$(mktemp -d)
export LANG=C.UTF-8
export WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS=1 WEBKIT_DISABLE_COMPOSITING_MODE=1
export GDK_BACKEND=x11 GSK_RENDERER=cairo PYTHONUNBUFFERED=1 PYTHONPATH=/src
cd /work
Xvfb :99 -screen 0 1400x1000x24 >/dev/null 2>&1 &
sleep 1
export DISPLAY=:99
dbus-run-session -- python3 /work/${SCRIPT:-drive.py} /work/out/$1 $2
