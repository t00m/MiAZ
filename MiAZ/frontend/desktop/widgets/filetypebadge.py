# File: filetypebadge.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: What stands in for a page when a document has no preview

import os
from gettext import gettext as _

from gi.repository import Gtk

from MiAZ.backend.icons import filetype_family, filetype_icon
from MiAZ.frontend.desktop.widgets import iconstyle


class MiAZFileTypeBadge(Gtk.Box):
    """The icon of the file type and its extension, in place of a page.

    Only PDFs and images render a preview. A Word file or a spreadsheet
    would otherwise leave a hole where the page goes, and the hole does not
    say why. The icon is MiAZ's own symbolic icon for the file type family
    (backend/icons.py), the same on every desktop, sized by the Card icons
    setting unless a pixel size is given.
    """
    __gtype_name__ = 'MiAZFileTypeBadge'

    def __init__(self, pixel_size=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.add_css_class('miaz-filetype-badge')
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.icon = Gtk.Image()
        if pixel_size is None:
            self.icon.add_css_class(iconstyle.CARD_CLASS)
        else:
            self.icon.set_pixel_size(pixel_size)
        self.label = Gtk.Label()
        self.label.add_css_class('caption-heading')
        self.label.add_css_class('dim-label')
        self.append(self.icon)
        self.append(self.label)

    def set_filepath(self, filepath):
        ext = os.path.splitext(filepath)[1].lower()
        self.label.set_text(ext[1:].upper() if ext else _('File'))
        family = filetype_family(ext)
        self.icon.set_from_icon_name(filetype_icon(family))
        iconstyle.set_family_class(self.icon, family)
        self.set_tooltip_text(_('No preview'))
