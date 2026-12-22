# MiAZ needs Libadwaita >= 1.7; Ubuntu 26.04 ships it. Used for the UX
# baseline/validation runs and to run the test suites and the help build.
FROM ubuntu:26.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    ca-certificates xvfb xauth dbus-x11 locales x11-apps imagemagick \
    python3 python3-gi python3-gi-cairo python3-markdown python3-pytest \
    python3-yaml python3-venv python3-pip python3-lxml python3-markupsafe \
    gir1.2-gtk-4.0 gir1.2-adw-1 libpeas-2-0 gir1.2-peas-2 \
    gir1.2-webkit-6.0 gir1.2-secret-1 iso-codes poppler-utils tesseract-ocr \
    librsvg2-common adwaita-icon-theme fonts-cantarell fonts-dejavu-core \
    at-spi2-core python3-pyatspi gir1.2-atspi-2.0 >/dev/null && rm -rf /var/lib/apt/lists/*
# KB4IT 0.8.0 and its pure-Python dependencies, downloaded beforehand into
# wheels/ (pip download 'KB4IT==0.8.0'; drop the compiled wheels, apt has them).
COPY wheels /tmp/wheels
RUN python3 -m venv --system-site-packages /opt/kb4it && /opt/kb4it/bin/pip install --quiet --no-index --no-deps /tmp/wheels/*.whl
ENV PATH=/opt/kb4it/bin:$PATH
