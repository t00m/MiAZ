# File: icons.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: what an icon file is, decided from its SVG text

"""Icon names and the rule that decides which icons are symbolic.

GTK recolours an icon to follow the theme only when its name ends in
'-symbolic'. A single-colour drawing installed under any other name keeps
the colour it was drawn in, which is a dark grey that nearly disappears in
dark mode. is_single_colour() tells those drawings apart from real
multi-colour icons (the application icon, flags, file-type badges).
"""

import re
import xml.etree.ElementTree as ET

ICON_PREFIX = 'io.github.t00m.MiAZ-'

# Values that are not a colour of their own.
_NOT_A_COLOUR = {'', 'none', 'currentcolor', 'inherit', 'transparent'}
_PAINT = ('fill', 'stroke')
_CSS_PAINT = re.compile(r'(?<![-\w])(fill|stroke)\s*:\s*([^;}]+)', re.IGNORECASE)


def resource_icon(name: str) -> str:
    """Icon name of a vocabulary or field, as in resource_icon('countries')."""
    return f'{ICON_PREFIX}res-{name}-symbolic'


# File type families, each drawn by MiAZ as one symbolic icon. Decided from
# the extension rather than from the shared MIME database, which differs
# between distributions: the same document gets the same icon everywhere.
FILETYPE_FAMILIES = {
    'pdf': ('pdf',),
    'image': ('png', 'jpg', 'jpeg', 'gif', 'webp', 'tif', 'tiff', 'svg'),
    'text': ('txt', 'md'),
    'document': ('odt', 'doc', 'docx', 'rtf'),
    'spreadsheet': ('ods', 'xls', 'xlsx', 'csv'),
    'presentation': ('odp', 'ppt', 'pptx'),
    'archive': ('zip', '7z', 'tar', 'gz', 'rar'),
    'generic': (),
}

_FAMILY_OF = {ext: family for family, exts in FILETYPE_FAMILIES.items() for ext in exts}


def filetype_family(extension: str) -> str:
    """The family of an extension ('PDF', '.pdf' and 'pdf' alike); 'generic' when unknown."""
    return _FAMILY_OF.get((extension or '').lower().lstrip('.'), 'generic')


def filetype_icon(family: str) -> str:
    """Icon name of a file type family, as in filetype_icon('pdf')."""
    return f'{ICON_PREFIX}filetype-{family}-symbolic'


# What a project may look like. The first is the one it starts with.
PROJECT_ICONS = (
    'io.github.t00m.MiAZ-project-symbolic',
    'io.github.t00m.MiAZ-project-money-symbolic',
    'io.github.t00m.MiAZ-go-home-symbolic',
    'io.github.t00m.MiAZ-project-car-symbolic',
    'io.github.t00m.MiAZ-project-health-symbolic',
    'io.github.t00m.MiAZ-study-symbolic',
    'io.github.t00m.MiAZ-project-work-symbolic',
    'io.github.t00m.MiAZ-project-travel-symbolic',
    'io.github.t00m.MiAZ-res-senders-symbolic',
    'io.github.t00m.MiAZ-project-star-symbolic',
)


def project_icon(name: str) -> str:
    """The icon of a project, the default for none or one MiAZ does not have."""
    return name if name in PROJECT_ICONS else PROJECT_ICONS[0]


def _local(tag: str) -> str:
    return tag.rsplit('}', 1)[-1] if isinstance(tag, str) else ''


def _style(element) -> dict:
    props = {}
    for decl in (element.get('style') or '').split(';'):
        if ':' in decl:
            key, value = decl.split(':', 1)
            props[key.strip().lower()] = value.strip()
    return props


def _is_zero(value) -> bool:
    if value is None:
        return False
    try:
        return float(value) == 0
    except ValueError:
        return False


def _prop(element, style, name):
    """A presentation property: the style attribute wins over the attribute."""
    if name in style:
        return style[name]
    return element.get(name)


def is_single_colour(svg_text: str) -> bool:
    """True when the SVG is drawn in one colour and could be symbolic.

    Not single colour: an embedded <image>, any gradient or pattern, or more
    than one distinct fill or stroke colour. 'none', 'currentColor' and the
    colours of elements made invisible with opacity 0 do not count. A file
    with no explicit colour at all is single colour.
    """
    try:
        root = ET.fromstring(svg_text)
    except ET.ParseError:
        return False

    colours = set()

    def add(value):
        value = (value or '').strip().lower()
        if value in _NOT_A_COLOUR:
            return True
        if value.startswith('url('):
            return False
        colours.add(value)
        return True

    def walk(element, hidden):
        tag = _local(element.tag)
        if tag == 'image' or tag.endswith('Gradient') or tag == 'pattern':
            return False
        # Editor metadata (sodipodi:namedview and friends) is not drawn.
        if isinstance(element.tag, str) and element.tag.startswith('{') \
                and not element.tag.startswith('{http://www.w3.org/2000/svg}'):
            return True
        if tag == 'style':
            for _key, value in _CSS_PAINT.findall(element.text or ''):
                if not add(value):
                    return False
            return True
        style = _style(element)
        hidden = hidden or _is_zero(_prop(element, style, 'opacity'))
        for paint in _PAINT:
            value = _prop(element, style, paint)
            if value is None:
                continue
            if _is_zero(_prop(element, style, f'{paint}-opacity')) or hidden:
                if (value or '').strip().lower().startswith('url('):
                    return False
                continue
            if not add(value):
                return False
        return all(walk(child, hidden) for child in element)

    if not walk(root, False):
        return False
    return len(colours) <= 1
