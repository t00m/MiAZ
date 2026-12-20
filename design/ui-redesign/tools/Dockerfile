FROM ubuntu:26.04
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends \
    ca-certificates xvfb xauth dbus-x11 locales x11-apps imagemagick \
    python3 python3-gi python3-gi-cairo python3-markdown python3-pytest \
    gir1.2-gtk-4.0 gir1.2-adw-1 libpeas-2-0 gir1.2-peas-2 \
    gir1.2-webkit-6.0 gir1.2-secret-1 iso-codes poppler-utils tesseract-ocr \
    librsvg2-common adwaita-icon-theme fonts-cantarell fonts-dejavu-core \
    at-spi2-core python3-pyatspi gir1.2-atspi-2.0 >/dev/null && rm -rf /var/lib/apt/lists/*
