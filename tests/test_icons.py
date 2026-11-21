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
