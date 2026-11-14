
"""
# File: extract.py
# Author: Tomás Vírseda
# License: GPL v3
# Description: Local, non-AI text extraction and vocabulary matching for the
#              rename dialog's "Detect" menu. No GTK/Adw/Gdk imports (backend
#              layer): only pdftotext/pdftoppm (poppler-utils) and tesseract,
#              which are core package dependencies (see miaz.spec,
#              debian/control), are shelled out to. No AI/network involved.
"""

import shutil
import pathlib
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Literal

ExtractMethod = Literal['pdftotext', 'tesseract', 'plain', 'note', 'none']

# Below this many characters, extracted text is not worth matching against
# the repository vocabulary: a title page or a mostly-blank scan produces a
# handful of characters that would otherwise match by pure chance.
MIN_USEFUL_TEXT_CHARS = 200

# poppler-utils (pdftotext, pdftoppm) and tesseract are core dependencies,
# declared as hard Requires/Depends in the deb and rpm packages. This list is
# still checked at call time: a manual/dev install, or an AppImage (which has
# no dependency resolution of its own), can still be missing them.
REQUIRED_TOOLS = ('pdftotext', 'pdftoppm', 'tesseract')

# OCR reads at most this many pages: the sender and the recipient are on the
# first ones, and a long scan would otherwise take minutes.
OCR_MAX_PAGES = 10


@dataclass
class ExtractResult:
    text: str
    method: ExtractMethod

    @property
    def is_useful(self) -> bool:
        return (
            self.method != 'none'
            and len(self.text) >= MIN_USEFUL_TEXT_CHARS
            and any(c.isalpha() for c in self.text)
        )


def missing_tools():
    """Required command line tools not found on PATH, or [] when all are."""
    return [tool for tool in REQUIRED_TOOLS if shutil.which(tool) is None]


def extract(path, lang='eng', known_text='') -> ExtractResult:
    """Try local text extraction: pdftotext, falling back to OCR for a PDF
    with no text layer; tesseract directly for an image; the file itself for
    plain text. Caller checks is_useful before trusting the result.

    `lang` is the tesseract language, for example 'spa' or 'deu+eng'.
    `known_text` is text already read from this document, such as the note
    MiAZOCR wrote: when it is useful, it is returned instead of running OCR
    again, which takes seconds per page.
    """
    path = pathlib.Path(path)
    suffix = path.suffix.lower()
    known = ExtractResult(known_text or '', 'note')
    if suffix == '.pdf':
        text = _pdftotext(path)
        if text and len(text) >= MIN_USEFUL_TEXT_CHARS:
            return ExtractResult(text, 'pdftotext')
        if known.is_useful:
            return known
        text = _ocr_pdf(path, lang)
        return ExtractResult(text, 'tesseract' if text else 'none')
    if suffix in {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.webp'}:
        if known.is_useful:
            return known
        return ExtractResult(_ocr_image(path, lang), 'tesseract')
    if suffix in {'.txt', '.md', '.markdown'}:
        try:
            return ExtractResult(path.read_text(errors='replace'), 'plain')
        except Exception:
            return ExtractResult('', 'none')
    return ExtractResult('', 'none')


def match_vocab(text: str, used: dict) -> str:
    """The key of the repository's used vocabulary (key -> description) whose
    description occurs in text, or '' when none does.

    Descriptions are checked longest first, so a specific match ("Bank of
    America") wins over a shorter, coincidental one ("America") that also
    happens to be a used value. Matching is a plain case-insensitive
    substring test: good enough for a scanned invoice's letterhead or a bank
    statement's issuer line, not a general NLP match.
    """
    if not text or not used:
        return ''
    haystack = text.upper()
    for key, description in sorted(used.items(), key=lambda kv: -len(kv[1] or '')):
        needle = (description or '').strip().upper()
        if needle and needle in haystack:
            return key
    return ''


def _pdftotext(path: pathlib.Path) -> str:
    if not shutil.which('pdftotext'):
        return ''
    try:
        result = subprocess.run(
            ['pdftotext', '-layout', '-q', str(path), '-'],
            capture_output=True, text=True, timeout=30, check=False,
        )
        return result.stdout
    except Exception:
        return ''


def _ocr_image(path: pathlib.Path, lang: str = 'eng') -> str:
    if not shutil.which('tesseract'):
        return ''
    try:
        result = subprocess.run(
            ['tesseract', str(path), '-', '-l', lang or 'eng'],
            capture_output=True, text=True, timeout=60, check=False,
        )
        return result.stdout
    except Exception:
        return ''


def _ocr_pdf(path: pathlib.Path, lang: str = 'eng') -> str:
    if not (shutil.which('pdftoppm') and shutil.which('tesseract')):
        return ''
    with tempfile.TemporaryDirectory() as td:
        out_prefix = pathlib.Path(td) / 'page'
        try:
            # Only the pages that will be read: rasterising a 60 page scan to
            # read ten of them took most of the time.
            subprocess.run(
                ['pdftoppm', '-r', '200', '-l', str(OCR_MAX_PAGES),
                 str(path), str(out_prefix)],
                timeout=60, check=False,
            )
        except Exception:
            return ''
        pages = sorted(pathlib.Path(td).glob('page-*.ppm'))
        chunks = [_ocr_image(img, lang) for img in pages[:OCR_MAX_PAGES]]
        return '\n'.join(chunks)
