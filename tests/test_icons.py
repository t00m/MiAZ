"""Single-colour icons must be installed as symbolic.

GTK recolours an icon for the theme only when its name ends in
'-symbolic'. A one-colour drawing installed under another name keeps its
dark grey in dark mode and nearly disappears.
"""
import re
from pathlib import Path

import pytest

from MiAZ.backend.icons import is_single_colour, resource_icon
from MiAZ.backend.models import Country, Group, Purpose, SentBy, SentTo

ROOT = Path(__file__).resolve().parent.parent
SCALABLE = ROOT / 'data' / 'resources' / 'icons' / 'hicolor' / 'scalable'
PREFIX = 'io.github.t00m.MiAZ-'
# Where the code asks for icons by name.
SOURCES = [ROOT / 'MiAZ', ROOT / 'data']
SUFFIXES = {'.py', '.ui', '.plugin', '.desktop', '.xml', '.in'}
ICON_LITERAL = re.compile(r'io\.github\.t00m\.MiAZ-[A-Za-z0-9_.-]*[A-Za-z0-9_]')


def _icons():
    return sorted(p for p in SCALABLE.glob('*.svg') if p.is_file())


def _single_colour_names():
    return {p.stem for p in _icons()
            if is_single_colour(p.read_text(encoding='utf-8'))}


def _literals():
    """Yield (file, name) for every icon name written out in the source."""
    for base in SOURCES:
        for path in base.rglob('*'):
            if path.suffix not in SUFFIXES or not path.is_file():
                continue
            if SCALABLE in path.parents:
                continue
            text = path.read_text(encoding='utf-8', errors='replace')
            for match in ICON_LITERAL.finditer(text):
                name = match.group(0)
                end = match.end()
                # An f-string prefix ('...MiAZ-res-{...}') is not a name.
                if text[end:end + 1] in ('{', '-'):
                    continue
                yield path.relative_to(ROOT), name


# is_single_colour itself

def test_one_fill_colour_is_single_colour():
    svg = '<svg xmlns="http://www.w3.org/2000/svg"><path fill="#2e3436"/></svg>'
    assert is_single_colour(svg)


def test_no_explicit_colour_is_single_colour():
    assert is_single_colour('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0"/></svg>')


def test_two_colours_are_not_single_colour():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">'
           '<path fill="#444444"/><path style="fill:#f44336"/></svg>')
    assert not is_single_colour(svg)


def test_style_overrides_the_attribute():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">'
           '<path fill="#2e3436" style="fill:#c93232"/></svg>')
    assert is_single_colour(svg)


def test_gradient_or_image_is_not_single_colour():
    gradient = ('<svg xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="g">'
                '<stop stop-color="#fff"/></linearGradient></defs>'
                '<path fill="url(#g)"/></svg>')
    image = '<svg xmlns="http://www.w3.org/2000/svg"><image href="a.png"/></svg>'
    assert not is_single_colour(gradient)
    assert not is_single_colour(image)


def test_none_current_colour_and_invisible_elements_are_ignored():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg">'
           '<path style="fill:currentColor;stroke:none"/>'
           '<g opacity="0"><rect fill="#ff0000"/></g>'
           '<rect fill="#00ff00" fill-opacity="0"/>'
           '<path fill="#2e3436"/></svg>')
    assert is_single_colour(svg)


# The installed icons and the names the code asks for

def test_every_single_colour_icon_has_a_symbolic_name():
    offenders = sorted(name for name in _single_colour_names()
                       if not name.endswith('-symbolic'))
    assert offenders == []


def test_the_code_asks_for_symbolic_names():
    single = _single_colour_names()
    offenders = []
    for path, name in _literals():
        if name in single and not name.endswith('-symbolic'):
            offenders.append(f'{path}: {name}')
        # A name renamed to -symbolic but still requested under the old one.
        elif not (SCALABLE / f'{name}.svg').exists() and \
                (SCALABLE / f'{name}-symbolic.svg').exists():
            offenders.append(f'{path}: {name} (now {name}-symbolic)')
    assert offenders == []


@pytest.mark.parametrize('item_type', [Country, Group, Purpose, SentBy, SentTo])
def test_resource_icon_names_an_installed_symbolic_icon(item_type):
    name = resource_icon(item_type.__config_name__)
    assert name == f'{PREFIX}res-{item_type.__config_name__}-symbolic'
    assert (SCALABLE / f'{name}.svg').exists()


@pytest.mark.parametrize('field', ['date', 'concept', 'plugins'])
def test_resource_icon_for_the_other_fields(field):
    assert (SCALABLE / f'{resource_icon(field)}.svg').exists()


# Spec 001: symbolic icons everywhere in the interface.
#
# The tests below that fail today carry a strict xfail naming the task of
# docs/specs/changes/001 that makes them pass; that task removes the marker.

import ast
import logging

FAMILIES = ('pdf', 'image', 'text', 'document', 'spreadsheet', 'presentation',
            'archive', 'generic')
PLUGINS = ROOT / 'data' / 'resources' / 'plugins'
UI_SOURCES = [ROOT / 'MiAZ' / 'frontend', PLUGINS]
ADWAITA = Path('/usr/share/icons/Adwaita')
HICOLOR = ROOT / 'data' / 'resources' / 'icons' / 'hicolor'

# Brand artwork stays in colour (spec 001, non-goals). Each exemption names
# the file, the function and the icon (constitution, article IX): exempting the
# name alone let the Documents tab wear the colour application icon.
APP_ICON = 'io.github.t00m.MiAZ'
COLOUR_ALLOWED = {
    # The window icon the desktop shows in its task switcher.
    ('MiAZ/frontend/desktop/app.py', 'MiAZApp._setup_ui', APP_ICON),
    # The welcome page, named after the application.
    ('MiAZ/frontend/desktop/widgets/mainwindow.py',
     'MiAZMainWindow._setup_page_welcome', APP_ICON),
    ('MiAZ/frontend/desktop/widgets/pages.py', 'MiAZWelcome.__init__', APP_ICON),
    # The first-run assistant opens on the application logo.
    ('MiAZ/frontend/desktop/widgets/assistant.py', 'MiAZRepoAssistant._build_page_welcome', APP_ICON),
}
# Icons libadwaita carries in its own resources, not in the Adwaita theme.
LIBADWAITA_ICONS = {'adw-external-link-symbolic'}
# Calls whose first argument is an icon name.
ICON_CALLS = {'set_icon_name', 'set_from_icon_name', 'new_from_icon_name',
              'get_image_by_name'}


def _family_icon(family):
    return f'{PREFIX}filetype-{family}-symbolic'


def _scopes(tree):
    """Yield (node, qualname of the function or class around it)."""
    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = f'{scope}.{child.name}' if scope else child.name
                yield child, inner
                yield from visit(child, inner)
            else:
                yield child, scope
                yield from visit(child, scope)
    yield from visit(tree, '')


def _icon_names_in(tree):
    """Yield (line, scope, name) for every icon name written as a literal."""
    for node, scope in _scopes(tree):
        if isinstance(node, ast.Call):
            func = node.func
            attr = getattr(func, 'attr', None) or getattr(func, 'id', '')
            first = node.args[0] if node.args else None
            is_text = isinstance(first, ast.Constant) and isinstance(first.value, str)
            if attr in ICON_CALLS and is_text:
                yield first.lineno, scope, first.value
            elif (attr == 'new' and is_text
                    and getattr(func.value, 'attr', None) == 'ThemedIcon'):
                yield first.lineno, scope, first.value
            for keyword in node.keywords:
                value = keyword.value
                if (keyword.arg == 'icon_name' and isinstance(value, ast.Constant)
                        and isinstance(value.value, str)):
                    yield value.lineno, scope, value.value
        elif (isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id.endswith('_ICON'):
                    yield node.lineno, scope, node.value.value


def _ui_icon_uses():
    """Yield (file, line, scope, name) for every icon named in interface code."""
    for base in UI_SOURCES:
        for path in sorted(base.rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            for line, scope, name in _icon_names_in(tree):
                yield str(path.relative_to(ROOT)), line, scope, name


def _ui_icon_names():
    """Yield (file:line, name) for every icon named in interface code."""
    for path, line, _scope, name in _ui_icon_uses():
        yield f'{path}:{line}', name


def _non_symbolic(uses, allowed=COLOUR_ALLOWED):
    return [f'{path}:{line}: {name}' for path, line, scope, name in uses
            if not name.endswith('-symbolic') and (path, scope, name) not in allowed]


class _Recorder(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record)


@pytest.fixture
def miaz_log():
    """Records off the 'MiAZ' logger, which does not propagate to caplog."""
    from MiAZ.backend.log import ROOT as LOG_ROOT
    handler = _Recorder()
    logger = logging.getLogger(LOG_ROOT)
    logger.addHandler(handler)
    yield handler
    logger.removeHandler(handler)


def _icon_manager():
    from MiAZ.frontend.desktop.services.icm import MiAZIconManager
    return MiAZIconManager(None)


def _gicon_names(gicon):
    """The name asked for. Gio.ThemedIcon appends the name without -symbolic
    itself, as a fallback for themes that lack the symbolic one."""
    return list(gicon.get_names())[:1]


# The detectors themselves, so a guard that finds nothing is not trusted blindly.

def test_icon_name_detector_finds_each_form():
    source = (
        "b = factory.create_button(icon_name='a-one')\n"
        "image.set_icon_name('a-two')\n"
        "Gtk.Image.new_from_icon_name('a-three')\n"
        "Gio.ThemedIcon.new('a-four')\n"
        "REVIEW_ICON = 'a-five'\n"
    )
    found = [name for _line, _scope, name in _icon_names_in(ast.parse(source))]
    assert sorted(found) == ['a-five', 'a-four', 'a-one', 'a-three', 'a-two']


def test_icon_name_detector_reports_the_enclosing_function():
    source = (
        "class Page:\n"
        "    def build(self):\n"
        "        image.set_icon_name('a-one')\n"
        "TOP_ICON = 'a-two'\n"
    )
    found = [(scope, name) for _line, scope, name in _icon_names_in(ast.parse(source))]
    assert sorted(found) == [('', 'a-two'), ('Page.build', 'a-one')]


def test_non_symbolic_detector_names_file_line_and_icon():
    uses = [('MiAZ/frontend/x.py', 3, 'A.f', 'io.github.t00m.MiAZ-rename'),
            ('MiAZ/frontend/x.py', 4, 'A.f', 'list-add-symbolic')]
    assert _non_symbolic(uses) == ['MiAZ/frontend/x.py:3: io.github.t00m.MiAZ-rename']


def test_an_exemption_covers_only_the_call_it_names():
    allowed = {('MiAZ/frontend/x.py', 'Welcome.build', APP_ICON)}
    uses = [('MiAZ/frontend/x.py', 5, 'Welcome.build', APP_ICON),
            ('MiAZ/frontend/x.py', 9, 'Tabs.build', APP_ICON),
            ('MiAZ/frontend/y.py', 2, 'Welcome.build', APP_ICON)]
    assert _non_symbolic(uses, allowed) == [f'MiAZ/frontend/x.py:9: {APP_ICON}',
                                            f'MiAZ/frontend/y.py:2: {APP_ICON}']


def test_every_colour_exemption_is_still_used():
    used = {(path, scope, name) for path, _line, scope, name in _ui_icon_uses()}
    assert sorted(COLOUR_ALLOWED - used) == []


# AC-1.1

def test_filetype_icon_set_is_complete():
    for family in FAMILIES:
        path = SCALABLE / f'{_family_icon(family)}.svg'
        assert path.exists(), path.name
        assert is_single_colour(path.read_text(encoding='utf-8')), path.name


# AC-2.1

def test_extension_maps_to_family_icon():
    icm = _icon_manager()
    cases = [('pdf', 'pdf'), ('odt', 'document'), ('xlsx', 'spreadsheet'),
             ('odp', 'presentation'), ('jpg', 'image'), ('txt', 'text'),
             ('zip', 'archive')]
    got = [_gicon_names(icm.get_mimetype_icon_for_extension(ext)) for ext, _f in cases]
    assert got == [[_family_icon(family)] for _ext, family in cases]


# AC-5.1

def test_unknown_extension_falls_back_to_generic(miaz_log):
    gicon = _icon_manager().get_mimetype_icon_for_extension('zzq')
    assert _gicon_names(gicon) == [_family_icon('generic')]
    assert [r.getMessage() for r in miaz_log.records if r.levelno > logging.DEBUG] == []


# AC-5.2

def test_no_extension_falls_back_to_generic():
    gicon = _icon_manager().get_mimetype_icon_for_extension('')
    assert _gicon_names(gicon) == [_family_icon('generic')]


# AC-8.1

def test_bundled_plugin_icons_are_single_colour():
    offenders = []
    for folder in sorted(p for p in PLUGINS.iterdir() if p.is_dir()):
        if (folder / 'icon.png').exists():
            offenders.append(f'{folder.name}/icon.png')
        svg = folder / 'icon.svg'
        if svg.exists() and not is_single_colour(svg.read_text(encoding='utf-8')):
            offenders.append(f'{folder.name}/icon.svg')
    assert offenders == []


# AC-11.1

def test_ui_icons_are_symbolic():
    assert _non_symbolic(_ui_icon_uses()) == []


# AC-12.1

def test_named_icons_are_installed():
    if not ADWAITA.is_dir():
        pytest.skip(f'{ADWAITA} is not installed; cannot tell a theme icon from a missing one')
    own = {p.stem for p in HICOLOR.rglob('*') if p.suffix in ('.svg', '.png')}
    theme = {p.stem for p in ADWAITA.rglob('*') if p.suffix in ('.svg', '.png')}
    known = own | theme | LIBADWAITA_ICONS
    missing = [f'{where}: {name}' for where, name in _ui_icon_names()
               if name not in known]
    assert missing == []


# AC-13.1

def test_no_full_colour_mimetype_icons():
    offenders = []
    for base in UI_SOURCES:
        for path in sorted(base.rglob('*.py')):
            lines = path.read_text(encoding='utf-8').splitlines()
            for number, text in enumerate(lines, start=1):
                if 'content_type_get_icon(' in text:
                    offenders.append(f'{path.relative_to(ROOT)}:{number}')
    assert offenders == []


# The mapping behind AC-2.1, without the icon manager.

def test_filetype_family_reads_any_spelling_of_an_extension():
    from MiAZ.backend.icons import filetype_family, filetype_icon
    assert filetype_family('PDF') == filetype_family('.pdf') == 'pdf'
    assert filetype_family('docx') == 'document'
    assert filetype_family('') == 'generic'
    assert filetype_family(None) == 'generic'
    assert filetype_icon('pdf') == f'{PREFIX}filetype-pdf-symbolic'
