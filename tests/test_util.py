#!/usr/bin/python3

"""
Tests for MiAZ.backend.util — runs without a display (GObject/Gio only, no GTK/Adw).

MockApp is intentionally minimal: MiAZUtil.__init__ only stores self.app, so any
object works.  None of the methods under test call self.app at all.
"""

import gi
gi.require_version('GLib', '2.0')
gi.require_version('Gio', '2.0')

from datetime import date, datetime

import os
import pytest
import shutil
import struct
import zipfile
import zlib

from MiAZ.backend.util import (MiAZUtil, clean_temp_dir, date_is_valid,
                               UNKNOWN_DATE)
from MiAZ.backend.util import trash_file as REAL_TRASH_FILE


class MockApp:
    """Minimal stand-in for the real application object."""
    def get_config(self, name):
        return None


@pytest.fixture(scope='module')
def util():
    return MiAZUtil(MockApp())


# ---------------------------------------------------------------------------
# filename_is_normalized
# ---------------------------------------------------------------------------

def test_normalized_seven_fields(util):
    assert util.filename_is_normalized('20240315-ES-HOU-BANK-INV-concept-PERSON') is True


def test_normalized_simple_name_false(util):
    assert util.filename_is_normalized('simple_file') is False


def test_normalized_exactly_seven_parts(util):
    name = 'A-B-C-D-E-F-G'
    assert util.filename_is_normalized(name) is True


def test_normalized_six_parts_false(util):
    assert util.filename_is_normalized('A-B-C-D-E-F') is False


def test_normalized_eight_parts_false(util):
    # Eight dashes means 9 parts, not 7
    assert util.filename_is_normalized('A-B-C-D-E-F-G-H') is False


# ---------------------------------------------------------------------------
# get_fields
# ---------------------------------------------------------------------------

def test_get_fields_standard(util):
    fields = util.get_fields('20240315-ES-HOU-BANK-INV-concept-PERSON.pdf')
    assert isinstance(fields, list)
    assert len(fields) == 7
    assert fields[0] == '20240315'
    assert fields[1] == 'ES'
    assert fields[6] == 'PERSON'


def test_get_fields_no_extension(util):
    fields = util.get_fields('20240315-ES-HOU-BANK-INV-concept-PERSON')
    assert len(fields) == 7


def test_get_fields_excess_hyphens_merged(util):
    # concept field itself contains a hyphen: 8 dash-segments total
    # get_fields should merge the excess into the last field
    fields = util.get_fields('FAKE-XX-GRP-SND-PRP-con-cept-RCV.pdf')
    assert len(fields) == 7
    # The merged last field must contain the excess parts joined by '-'
    assert 'RCV' in fields[6]


def test_get_fields_basename_stripped(util):
    # Absolute path: only the basename should be parsed
    fields = util.get_fields('/some/path/to/FAKE-XX-GRP-SND-PRP-concept-RCV.pdf')
    assert len(fields) == 7
    assert fields[0] == 'FAKE'


# ---------------------------------------------------------------------------
# filename_details
# ---------------------------------------------------------------------------

def test_filename_details_extension_lowercased(util):
    name, ext = util.filename_details('/path/to/file.PDF')
    assert name == 'file'
    assert ext == 'pdf'


def test_filename_details_lowercase_passthrough(util):
    name, ext = util.filename_details('document.txt')
    assert ext == 'txt'


def test_filename_details_no_extension(util):
    name, ext = util.filename_details('nodotfile')
    assert name == 'nodotfile'
    assert ext == ''


def test_filename_details_multiple_dots(util):
    # rfind means only the last dot is the separator
    name, ext = util.filename_details('archive.tar.gz')
    assert ext == 'gz'
    assert name == 'archive.tar'


# ---------------------------------------------------------------------------
# valid_key
# ---------------------------------------------------------------------------

def test_valid_key_spaces_become_underscores(util):
    result = util.valid_key('hello world')
    assert ' ' not in result
    assert '_' in result


def test_valid_key_hyphens_become_underscores(util):
    result = util.valid_key('hello-world')
    assert result == 'hello_world'


def test_valid_key_special_chars_stripped(util):
    result = util.valid_key('hello@world!')
    assert '@' not in result
    assert '!' not in result


def test_valid_key_alphanumeric_unchanged(util):
    result = util.valid_key('FakeKey123')
    assert result == 'FakeKey123'


def test_valid_key_mixed(util):
    result = util.valid_key('  fake key - value! ')
    assert ' ' not in result
    assert '!' not in result


# ---------------------------------------------------------------------------
# filename_validate
#
# filename_validate is a STRUCTURAL check only: exactly 7 non-empty fields.
# Field-value validity (date format, country/group/sender/etc. enabled) is
# repo-relative and lives in the Workspace parser, not here.
# ---------------------------------------------------------------------------

def test_filename_validate_standard(util):
    assert util.filename_validate('20240315-ES-HOU-BANK-INV-concept-PERSON.pdf') is True

def test_filename_validate_non_iso_country(util):
    # Invented / non-ISO country codes are accepted: the country universe is
    # user-defined, not restricted to ISO-3166.
    assert util.filename_validate('20240315-MARS-HOU-BANK-INV-concept-PERSON.pdf') is True
    assert util.filename_validate('20240315-es-HOU-BANK-INV-concept-PERSON.pdf') is True

def test_filename_validate_non_yyyymmdd_date(util):
    # Dates that are not YYYYMMDD are accepted structurally; the Workspace
    # decides whether a date value is interpretable.
    assert util.filename_validate('2024Q1-ES-HOU-BANK-INV-concept-PERSON.pdf') is True

def test_filename_validate_wrong_field_count(util):
    assert util.filename_validate('20240315-ES-HOU-BANK-INV-concept.pdf') is False

def test_filename_validate_hyphen_in_tail_field(util):
    # Hyphens inside Concept/SentTo produce >7 parts; get_fields merges the
    # excess back into SentTo, so the name must still validate.
    assert util.filename_validate('20240315-ES-HOU-BANK-INV-Q1-report-PERSON.pdf') is True

def test_filename_validate_full_path(util):
    # A directory component with hyphens must not affect validation.
    assert util.filename_validate('/home/t00m/my-repo/20240315-ES-HOU-BANK-INV-concept-PERSON.pdf') is True

def test_filename_validate_empty_fields(util):
    assert util.filename_validate('20240315-ES-----.pdf') is False

def test_filename_normalize_already_normalized(util):
    fname = 'FAKE-XX-GRP-SND-PRP-concept-RCV.pdf'
    result = util.filename_normalize(fname)
    # Already normalized: name part should remain identical
    assert result == fname


def test_filename_normalize_unnormalized_puts_name_in_field5(util):
    result = util.filename_normalize('invoice.pdf')
    parts = result.split('.')[0].split('-')
    assert len(parts) == 7
    # Field at index 5 (Concept) should contain a sanitised version of 'invoice'
    assert 'invoice' in parts[5]


def test_filename_normalize_preserves_extension(util):
    result = util.filename_normalize('fakefile.docx')
    assert result.endswith('.docx')


# ---------------------------------------------------------------------------
# since_date_last_n_months: first day of the month N calendar months back.
# A fixed 30-day delta used to drift at month boundaries, which hid documents
# from the previous month in the "Since past month" date filter.
# ---------------------------------------------------------------------------

def _ymd(dt):
    return dt.strftime('%Y%m%d')


def test_since_date_last_n_months_past_month_from_month_end(util):
    # The reported bug: on Jul 31, "past month" (n=1) must be Jun 1, not Jul 1.
    assert _ymd(util.since_date_last_n_months(date(2026, 7, 31), 1)) == '20260601'


def test_since_date_last_n_months_three_from_month_end(util):
    assert _ymd(util.since_date_last_n_months(date(2026, 7, 31), 3)) == '20260401'


def test_since_date_last_n_months_six_from_month_end(util):
    assert _ymd(util.since_date_last_n_months(date(2026, 7, 31), 6)) == '20260101'


def test_since_date_last_n_months_crosses_year_boundary(util):
    assert _ymd(util.since_date_last_n_months(date(2026, 1, 15), 1)) == '20251201'
    assert _ymd(util.since_date_last_n_months(date(2026, 3, 31), 6)) == '20250901'


def test_since_date_last_n_months_mid_month(util):
    # Day of adate is irrelevant; the result is always the first of the month.
    assert _ymd(util.since_date_last_n_months(date(2026, 6, 10), 1)) == '20260501'


def test_since_date_last_six_months_delegates(util):
    assert _ymd(util.since_date_last_six_months(date(2026, 7, 31))) == '20260101'


# ---------------------------------------------------------------------------
# filename_rename
# ---------------------------------------------------------------------------

class RecordingLog:
    """Collects what the util logs, so a message can be asserted on."""

    def __init__(self):
        self.messages = []

    def debug(self, message):
        self.messages.append(message)

    def info(self, message):
        self.messages.append(message)

    def warning(self, message):
        self.messages.append(message)

    def error(self, message):
        self.messages.append(message)


def test_rename_onto_an_existing_file_names_the_document_left_behind(tmp_path):
    """Two documents in one repository can normalize to the same name, and one
    of them then keeps its own for good. The message is the only sign of it, so
    it has to name that document: the target names the file that was already
    there, which is the one with nothing wrong with it."""
    util = MiAZUtil(MockApp())
    util.log = RecordingLog()
    source = tmp_path / 'FBN-V00602502 - Wir brauchen Ihre Mithilfe.pdf'
    source.write_text('one')
    target = tmp_path / '-----FBN_V00602502___WIR_BRAUCHEN_IHRE_MITHILFE-.pdf'
    target.write_text('two')

    assert util.filename_rename(str(source), str(target)) is False
    assert source.read_text() == 'one'
    assert target.read_text() == 'two'
    assert any(str(source) in message for message in util.log.messages)


# ---------------------------------------------------------------------------
# filename_rename_needed
# ---------------------------------------------------------------------------

DOC = '20240115-ES-HOU-BANK-INV-RENT-JOHN.pdf'


def test_rename_not_needed_when_the_name_is_unchanged(util):
    # The rename dialog leans on this: a document can be opened only to edit
    # what a plugin tab holds, leaving every filename field alone.
    assert util.filename_rename_needed(DOC, DOC) is False


def test_rename_not_needed_when_only_the_casing_differs(util):
    # filename_rename uppercases the target, so a lowercase target that
    # uppercases back to the source is not a rename either.
    assert util.filename_rename_needed(DOC, DOC.lower()) is False
    assert util.filename_rename_needed(DOC, '20240115-es-hou-bank-inv-rent-john.PDF') is False


def test_rename_needed_when_a_field_changes(util):
    target = '20240115-ES-HOU-BANK-INV-Q1INVOICE-JOHN.pdf'
    assert util.filename_rename_needed(DOC, target) is True


def test_rename_needed_compares_full_paths(util):
    assert util.filename_rename_needed(f'/docs/{DOC}', f'/docs/{DOC}') is False
    assert util.filename_rename_needed(f'/docs/{DOC}', f'/other/{DOC}') is True


def test_rename_needed_without_uppercasing(util):
    # upper=False (zip exports and other non-document files): the target is
    # compared as given.
    assert util.filename_rename_needed(DOC, DOC.lower(), upper=False) is True
    assert util.filename_rename_needed(DOC, DOC, upper=False) is False


# "Since last year" means the last twelve months, not since January 1st.
# It used to resolve through since_date_this_year, so on 7 August it covered
# seven months, and on 2 January it covered two days.

def test_since_date_last_n_months_twelve_is_one_year_back(util):
    assert _ymd(util.since_date_last_n_months(date(2026, 8, 7), 12)) == '20250801'


def test_since_date_last_n_months_twelve_from_january(util):
    """The case the old range got most wrong: on 2 January it covered two days."""
    assert _ymd(util.since_date_last_n_months(date(2026, 1, 2), 12)) == '20250101'


def test_since_date_last_n_months_twelve_from_december(util):
    assert _ymd(util.since_date_last_n_months(date(2026, 12, 31), 12)) == '20251201'


def test_since_date_this_year_still_means_january_first(util):
    """Kept for anything that genuinely wants the calendar year to date."""
    assert _ymd(util.since_date_this_year(date(2026, 8, 7))) == '20260101'


# ---------------------------------------------------------------------------
# clean_temp_dir: var/tmp is emptied on every startup
# ---------------------------------------------------------------------------

def test_clean_temp_dir_removes_files_and_subdirs(tmp_path):
    (tmp_path / 'scan.pdf').write_bytes(b'%PDF-1.4')
    (tmp_path / 'export').mkdir()
    (tmp_path / 'export' / 'data.csv').write_text('a,b\n')

    removed = clean_temp_dir(str(tmp_path))

    assert removed == 2
    assert tmp_path.is_dir()
    assert list(tmp_path.iterdir()) == []


def test_clean_temp_dir_missing_directory_is_not_an_error(tmp_path):
    assert clean_temp_dir(str(tmp_path / 'nope')) == 0


def test_clean_temp_dir_unlinks_symlink_without_touching_target(tmp_path):
    outside = tmp_path / 'outside'
    outside.mkdir()
    (outside / 'keep.txt').write_text('keep')
    tmpdir = tmp_path / 'tmp'
    tmpdir.mkdir()
    (tmpdir / 'link').symlink_to(outside, target_is_directory=True)

    assert clean_temp_dir(str(tmpdir)) == 1
    assert list(tmpdir.iterdir()) == []
    assert (outside / 'keep.txt').read_text() == 'keep'


def test_clean_temp_dir_skips_what_it_cannot_remove(tmp_path, monkeypatch):
    """One undeletable leftover must not stop MiAZ from starting."""
    (tmp_path / 'stuck').mkdir()
    (tmp_path / 'ok.txt').write_text('x')

    real_rmtree = shutil.rmtree

    def fail_on_stuck(path, *args, **kwargs):
        if path.endswith('stuck'):
            raise PermissionError(path)
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr('MiAZ.backend.util.shutil.rmtree', fail_on_stuck)

    assert clean_temp_dir(str(tmp_path)) == 1
    assert (tmp_path / 'stuck').is_dir()
    assert not (tmp_path / 'ok.txt').exists()


# ---------------------------------------------------------------------------
# dates_from_text / filename_guess_date
# ---------------------------------------------------------------------------

@pytest.mark.parametrize('text, expected', [
    # ISO order, any separator or none: the year comes first, nothing to guess.
    ('Factura_20240315', '20240315'),
    ('Factura_2024_03_15', '20240315'),
    ('Factura_2024-03-15', '20240315'),
    ('Factura_2024.03.15', '20240315'),
    ('2024_03_15_nomina', '20240315'),
    ('Recibo20240315', '20240315'),
    # A camera or scanner run of digits: the leading 8 are the date.
    ('IMG20240315123456', '20240315'),
    ('SCAN_20240315_0001', '20240315'),
    # Year last, and the day is over 12, so only one reading is a date.
    ('Factura_15_03_2024', '20240315'),
    ('Factura_15-03-2024', '20240315'),
    ('Factura_15032024', '20240315'),
    # Year last, month over 12 in the first position: month-first reading.
    ('Factura_03_15_2024', '20240315'),
])
def test_dates_from_text_reads_unambiguous_dates(util, text, expected):
    assert util.dates_from_text(text)[0] == expected


@pytest.mark.parametrize('text', [
    'Factura_03_04_2024',      # 3 April or 4 March, no way to tell
    'Factura_03042024',        # same, without separators
    'Factura_01_02_2024',
])
def test_dates_from_text_skips_ambiguous_dates(util, text):
    assert util.dates_from_text(text) == []


@pytest.mark.parametrize('text', [
    'Factura_240315',          # two digit year, century unknown
    'Factura_202403',          # year and month, no day
    'Presupuesto_12345678',    # not a date in any order
    'Importe_1234',
    'Factura_2024_13_45',      # out of range
    'Factura_1503_2024',       # year 1503 is outside the accepted range
    '',
])
def test_dates_from_text_finds_nothing(util, text):
    assert util.dates_from_text(text) == []


def test_dates_from_text_keeps_order_of_appearance(util):
    assert util.dates_from_text('20240315_a_20231114') == ['20240315', '20231114']


def test_filename_guess_date_reads_the_concept(util, tmp_path):
    doc = tmp_path / 'x.txt'
    doc.write_text('x')
    os.utime(doc, (1700000000, 1700000000))    # mtime is 2023-11-14
    assert util.filename_guess_date(str(doc), 'Factura_15_03_2024') == '20240315'


def test_filename_guess_date_returns_the_unknown_date_instead_of_the_mtime(util, tmp_path):
    """No date in the name means MiAZ says so, rather than passing off the file
    date as the document date: for a document downloaded today that read as
    today, every time."""
    doc = tmp_path / 'x.txt'
    doc.write_text('x')
    os.utime(doc, (1700000000, 1700000000))
    assert util.filename_guess_date(str(doc), 'Factura_del_banco') == UNKNOWN_DATE


def test_filename_guess_date_returns_the_unknown_date_for_an_ambiguous_one(util, tmp_path):
    doc = tmp_path / 'x.txt'
    doc.write_text('x')
    assert util.filename_guess_date(str(doc), 'Factura_03_04_2024') == UNKNOWN_DATE


def test_unknown_date_parses_as_a_date(util):
    """Everything downstream (the entry validator, the calendar, sorting) takes
    it as an ordinary date, so nothing has to special-case it."""
    assert datetime.strptime(UNKNOWN_DATE, '%Y%m%d').year == 9999


# ---------------------------------------------------------------------------
# dates_from_metadata: the document's own dates, with no third-party library
# ---------------------------------------------------------------------------

def make_pdf(tmp_path, body: bytes, name='doc.pdf'):
    path = tmp_path / name
    path.write_bytes(b'%PDF-1.4\n' + body + b'\n%%EOF\n')
    return str(path)


def make_jpeg_with_exif(tmp_path, stamp=b'2025:01:16 04:20:15', name='photo.jpg'):
    """A JPEG carrying one EXIF DateTimeOriginal and nothing else.

    Built by hand rather than with Pillow: Pillow is exactly the dependency the
    reader under test must not need.
    """
    stamp = stamp + b'\x00'
    # TIFF block, little endian, offsets counted from its own start.
    ifd0 = struct.pack('<H', 1)                          # one entry
    ifd0 += struct.pack('<HHII', 0x8769, 4, 1, 8 + len(ifd0) + 12 + 4)
    ifd0 += struct.pack('<I', 0)                         # no IFD1
    exif_ifd = struct.pack('<H', 1)
    stamp_at = 8 + len(ifd0) + len(exif_ifd) + 12 + 4
    exif_ifd += struct.pack('<HHII', 0x9003, 2, len(stamp), stamp_at)
    exif_ifd += struct.pack('<I', 0)
    tiff = b'II' + struct.pack('<HI', 42, 8) + ifd0 + exif_ifd + stamp
    app1 = b'Exif\x00\x00' + tiff
    path = tmp_path / name
    path.write_bytes(b'\xff\xd8'
                     + b'\xff\xe1' + struct.pack('>H', len(app1) + 2) + app1
                     + b'\xff\xd9')
    return str(path)


def test_pdf_creation_date_is_read_from_the_info_dictionary(util, tmp_path):
    """The case that started this: an invoice whose name carries no date, whose
    mtime is the day it was downloaded, and whose PDF metadata says January."""
    doc = make_pdf(tmp_path, b"<< /Title (x) /CreationDate (D:20250116042015+01'00') >>")
    assert util.dates_from_metadata(doc) == ['20250116']


def test_pdf_creation_date_is_read_without_the_d_prefix(util, tmp_path):
    doc = make_pdf(tmp_path, b'<< /CreationDate (20250116042015) >>')
    assert util.dates_from_metadata(doc) == ['20250116']


def test_pdf_xmp_creation_date_is_read(util, tmp_path):
    """Plenty of PDFs carry the date only in the XMP packet."""
    doc = make_pdf(tmp_path, b'<x:xmpmeta><xmp:CreateDate>2025-01-16T04:20:15+01:00'
                             b'</xmp:CreateDate></x:xmpmeta>')
    assert util.dates_from_metadata(doc) == ['20250116']


def test_pdf_date_is_read_out_of_a_compressed_stream(util, tmp_path):
    """The XMP packet is normally Flate compressed, so it is not in the plain
    bytes. Nothing is decoded until the plain scan comes back empty."""
    packet = zlib.compress(b'<x:xmpmeta><xmp:CreateDate>2025-01-16T04:20:15Z'
                           b'</xmp:CreateDate></x:xmpmeta>')
    doc = make_pdf(tmp_path, b'5 0 obj << /Subtype /XML /Filter /FlateDecode >> stream\n'
                             + packet + b'\nendstream endobj')
    assert util.dates_from_metadata(doc) == ['20250116']


def test_pdf_modification_date_is_not_a_creation_date(util, tmp_path):
    doc = make_pdf(tmp_path, b"<< /ModDate (D:20260816130000+02'00') >>")
    assert util.dates_from_metadata(doc) == []


def test_pdf_with_no_metadata_date_reads_nothing(util, tmp_path):
    doc = make_pdf(tmp_path, b'<< /Title (an invoice) /Producer (something) >>')
    assert util.dates_from_metadata(doc) == []


def test_pdf_rubbish_date_is_rejected(util, tmp_path):
    doc = make_pdf(tmp_path, b'<< /CreationDate (D:20259931000000) >>')
    assert util.dates_from_metadata(doc) == []


def test_pdf_keeps_the_earliest_creation_date(util, tmp_path):
    """An incrementally updated PDF carries one Info dictionary per revision.
    The document was created on the earliest of them."""
    doc = make_pdf(tmp_path, b'<< /CreationDate (D:20250116042015) >>\n'
                             b'<< /CreationDate (D:20260410090000) >>')
    assert util.dates_from_metadata(doc) == ['20250116']


def test_jpeg_exif_original_date_is_read(util, tmp_path):
    photo = make_jpeg_with_exif(tmp_path)
    assert util.dates_from_metadata(photo) == ['20250116']


def test_a_file_with_no_metadata_of_its_own_reads_nothing(util, tmp_path):
    doc = tmp_path / 'notes.txt'
    doc.write_text('20250116 is written in the body, which is not metadata')
    assert util.dates_from_metadata(str(doc)) == []


def test_filename_guess_date_falls_back_to_the_metadata(util, tmp_path):
    """The concept holds an invoice number, not a date. The answer must be the
    date in the file rather than the unknown date, and never the mtime."""
    doc = make_pdf(tmp_path, b"<< /CreationDate (D:20250116042015+01'00') >>")
    os.utime(doc, (1700000000, 1700000000))
    assert util.filename_guess_date(doc, 'RG990011223344') == '20250116'


def test_filename_guess_date_prefers_the_metadata_over_the_name(util, tmp_path):
    """A CreationDate field holds a date or holds nothing. A filename holds
    whatever the sender put there."""
    doc = make_pdf(tmp_path, b'<< /CreationDate (D:20250116042015) >>')
    assert util.filename_guess_date(doc, 'Factura_15_03_2024') == '20250116'


def test_an_invoice_number_does_not_beat_the_metadata(util, tmp_path):
    """An invoice number shaped like a real one: 24071988 inside it reads as a
    valid 24 July 1988. Reading the name first files such an invoice decades
    early. The metadata says when the PDF was actually made."""
    doc = make_pdf(tmp_path, b'<< /CreationDate (D:20260116042015) >>')
    assert util.dates_from_text('RG240719880042') == ['19880724']
    assert util.filename_guess_date(doc, 'RG240719880042') == '20260116'


def test_the_name_is_still_read_when_the_file_carries_no_date(util, tmp_path):
    doc = make_pdf(tmp_path, b'<< /Title (an invoice) >>')
    assert util.filename_guess_date(doc, 'Factura_15_03_2024') == '20240315'


def test_filename_guess_date_is_unknown_when_the_metadata_has_no_date(util, tmp_path):
    doc = make_pdf(tmp_path, b'<< /Title (an invoice) >>')
    os.utime(doc, (1700000000, 1700000000))
    assert util.filename_guess_date(doc, 'RG990011223344') == UNKNOWN_DATE


def make_zip_document(tmp_path, member, body: bytes, name='doc.docx'):
    path = tmp_path / name
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr(member, body)
    return str(path)


def test_ooxml_creation_date_is_read(util, tmp_path):
    doc = make_zip_document(
        tmp_path, 'docProps/core.xml',
        b'<cp:coreProperties><dcterms:created xsi:type="dcterms:W3CDTF">'
        b'2021-05-27T10:00:00Z</dcterms:created></cp:coreProperties>')
    assert util.dates_from_metadata(doc) == ['20210527']


def test_opendocument_creation_date_is_read(util, tmp_path):
    doc = make_zip_document(
        tmp_path, 'meta.xml',
        b'<office:meta><meta:creation-date>2023-03-12T09:14:00'
        b'</meta:creation-date></office:meta>', name='doc.odt')
    assert util.dates_from_metadata(doc) == ['20230312']


def test_a_zip_that_is_not_an_office_document_reads_nothing(util, tmp_path):
    archive = make_zip_document(tmp_path, 'readme.txt', b'20210527', name='files.zip')
    assert util.dates_from_metadata(archive) == []


def test_a_corrupt_zip_does_not_stop_a_rename(util, tmp_path):
    doc = tmp_path / 'broken.docx'
    doc.write_bytes(b'PK\x03\x04 and then rubbish')
    assert util.dates_from_metadata(str(doc)) == []


# ---------------------------------------------------------------------------
# The precedence itself, pinned in one place: metadata, then the name, then
# UNKNOWN_DATE, and the file mtime never at all.
# ---------------------------------------------------------------------------

WITH_DATE = b"<< /Title (invoice) /CreationDate (D:20250116042015+01'00') >>"
WITHOUT_DATE = b'<< /Title (invoice) /Producer (something) >>'
MTIME_2023 = (1700000000, 1700000000)


@pytest.mark.parametrize('label, body, concept, expected', [
    ('metadata beats the name', WITH_DATE, 'Factura_15_03_2024', '20250116'),
    ('metadata alone', WITH_DATE, 'RG990011223344', '20250116'),
    ('the name is read when the file carries no date',
     WITHOUT_DATE, 'Factura_15_03_2024', '20240315'),
    ('neither source has one', WITHOUT_DATE, 'RG990011223344', UNKNOWN_DATE),
    ('an invoice number never beats the metadata',
     WITH_DATE, 'RG240719880042', '20250116'),
])
def test_the_date_precedence_is_metadata_then_name_then_unknown(
        util, tmp_path, label, body, concept, expected):
    doc = make_pdf(tmp_path, body, name=f'{abs(hash(label))}.pdf')
    os.utime(doc, MTIME_2023)
    assert util.filename_guess_date(doc, concept) == expected, label


def test_the_file_mtime_is_never_the_answer(util, tmp_path):
    """Whatever the document and the name hold, the day the file happens to
    carry on disk is not a fact about the document and must not appear."""
    for index, (body, concept) in enumerate([
            (WITH_DATE, 'Factura_15_03_2024'),
            (WITH_DATE, 'RG990011223344'),
            (WITHOUT_DATE, 'Factura_15_03_2024'),
            (WITHOUT_DATE, 'RG990011223344')]):
        doc = make_pdf(tmp_path, body, name=f'mtime{index}.pdf')
        os.utime(doc, MTIME_2023)
        assert util.filename_guess_date(doc, concept) != '20231114'


def test_filename_get_modification_date_reads_the_mtime(util, tmp_path):
    """Renamed from filename_get_creation_date. The old name claimed something
    the code never did, and filename_guess_date ending its chain here is what
    filed every dateless document under the day it was imported."""
    doc = tmp_path / 'x.txt'
    doc.write_text('x')
    os.utime(doc, MTIME_2023)
    assert util.filename_get_modification_date(str(doc)).strftime('%Y%m%d') == '20231114'
    assert not hasattr(util, 'filename_get_creation_date')


# Archive extraction must stay inside the target directory

def make_zip(tmp_path, members, name='archive.zip'):
    path = tmp_path / name
    with zipfile.ZipFile(path, 'w') as archive:
        for member, payload in members.items():
            archive.writestr(member, payload)
    return str(path)


@pytest.mark.parametrize('member', [
    '../escaped.txt',
    '../../escaped.txt',
    'inner/../../escaped.txt',
    '/tmp/miaz-absolute-escape.txt',
])
def test_unzip_refuses_a_member_outside_the_target(util, tmp_path, member):
    """CPython's zipfile quietly rewrites such a member to sit inside the
    target, so nothing escapes, but the file still lands somewhere the archive
    did not ask for. Refusing is honest, and it is the behaviour to keep if
    extraction ever moves to tarfile, which really does escape."""
    dest = tmp_path / 'dest'
    dest.mkdir()
    archive = make_zip(tmp_path, {member: 'payload'})
    with pytest.raises(RuntimeError):
        util.unzip(archive, str(dest))


def test_unzip_extracts_an_ordinary_archive(util, tmp_path):
    dest = tmp_path / 'dest'
    dest.mkdir()
    archive = make_zip(tmp_path, {'plugin/code.py': 'x', 'plugin/meta.plugin': 'y'})
    util.unzip(archive, str(dest))
    assert (dest / 'plugin' / 'code.py').read_text() == 'x'
    assert (dest / 'plugin' / 'meta.plugin').read_text() == 'y'


def test_unzip_writes_nothing_when_it_refuses(util, tmp_path):
    """The check runs over the whole namelist before extracting, so one bad
    member rejects the archive instead of leaving it half unpacked."""
    dest = tmp_path / 'dest'
    dest.mkdir()
    archive = make_zip(tmp_path, {'good.txt': 'x', '../escaped.txt': 'y'})
    with pytest.raises(RuntimeError):
        util.unzip(archive, str(dest))
    assert list(dest.iterdir()) == []


def test_unzip_closes_the_archive_when_it_refuses(util, tmp_path):
    dest = tmp_path / 'dest'
    dest.mkdir()
    archive = make_zip(tmp_path, {'../escaped.txt': 'y'})
    opened = []
    real_zipfile = zipfile.ZipFile

    class Recording(real_zipfile):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            opened.append(self)

    zipfile.ZipFile = Recording
    try:
        with pytest.raises(RuntimeError):
            util.unzip(archive, str(dest))
    finally:
        zipfile.ZipFile = real_zipfile
    assert opened and all(z.fp is None for z in opened), 'archive left open'


def test_zip_members_are_safe_reports_the_offender(util, tmp_path):
    dest = tmp_path / 'dest'
    dest.mkdir()
    archive = make_zip(tmp_path, {'../escaped.txt': 'y'})
    with pytest.raises(RuntimeError) as excinfo:
        util.unzip(archive, str(dest))
    assert '../escaped.txt' in str(excinfo.value)


# ---------------------------------------------------------------------------
# date_is_valid: a filename date is eight digits, not "whatever strptime takes"
# ---------------------------------------------------------------------------

def test_a_full_eight_digit_date_is_valid():
    assert date_is_valid('20260301')
    assert date_is_valid('19000101')
    assert date_is_valid(UNKNOWN_DATE)


def test_a_short_date_is_not_completed_into_a_real_one():
    """strptime('%Y%m%d') takes one or two digits for month and day, so
    '202613' reads as 2026-01-03 and '2026131' as 2026-01-31. Typing a date
    passes through both, and the rename dialog used to accept them and write
    the completed date back into the field.
    """
    for text in ('2', '20', '202', '2026', '20261', '202613', '2026131'):
        assert not date_is_valid(text), f"{text} was read as a date"


def test_a_date_that_is_not_a_day_is_not_valid():
    assert not date_is_valid('20261301')   # month 13
    assert not date_is_valid('20260230')   # February 30
    assert not date_is_valid('20260000')


def test_anything_that_is_not_eight_digits_is_not_valid():
    for text in ('', '   ', '2026-03-01', '2026030a', '202603011', 'abcdefgh'):
        assert not date_is_valid(text), f"{text} was read as a date"


def test_the_human_date_refuses_what_is_not_a_date(util):
    """filename_date_human is what the workspace shows for a document's date.
    It parsed as leniently as the dialog did, so a filename carrying '202613'
    was displayed as a confident 'Saturday, January 03 2026'.
    """
    assert util.filename_date_human('20260301') == 'Sunday, March 01 2026'
    assert util.filename_date_human('202613') == ''
    assert util.filename_date_human('20261301') == ''


def test_the_simple_human_date_refuses_what_is_not_a_date(util):
    assert util.filename_date_human_simple('20260301') == '01/03/2026'
    assert util.filename_date_human_simple('202613') is None
    assert util.filename_date_human_simple('20261301') is None


# filename_copy: the caller has to be able to tell a copy from a failure

def test_a_copy_that_worked_says_so(util, tmp_path):
    source = tmp_path / 'source.pdf'
    source.write_text('x')
    target = tmp_path / 'target.pdf'
    assert util.filename_copy(str(source), str(target)) is True
    assert target.read_text() == 'x'


def test_a_copy_that_failed_says_so(util, tmp_path):
    """The export plugin counts failures to report them. It cannot, if a
    missing source is only written to the log."""
    source = tmp_path / 'missing.pdf'
    target = tmp_path / 'target.pdf'
    assert util.filename_copy(str(source), str(target)) is False
    assert not target.exists()


def test_copying_a_file_onto_itself_is_not_a_copy(util, tmp_path):
    source = tmp_path / 'source.pdf'
    source.write_text('x')
    assert util.filename_copy(str(source), str(source)) is False


def test_without_overwrite_a_missing_target_is_still_copied(util, tmp_path):
    """overwrite=False used to mean 'never copy': the branch logged a skip
    without ever looking at whether the target was there."""
    source = tmp_path / 'source.pdf'
    source.write_text('x')
    target = tmp_path / 'target.pdf'
    assert util.filename_copy(str(source), str(target), overwrite=False) is True
    assert target.read_text() == 'x'


def test_without_overwrite_an_existing_target_is_kept(util, tmp_path):
    source = tmp_path / 'source.pdf'
    source.write_text('new')
    target = tmp_path / 'target.pdf'
    target.write_text('old')
    assert util.filename_copy(str(source), str(target), overwrite=False) is False
    assert target.read_text() == 'old'


def test_the_export_passes_the_copy_result_back(util, tmp_path):
    source = tmp_path / 'source.pdf'
    source.write_text('x')
    assert util.filename_export(str(source), str(tmp_path / 'out.pdf')) is True
    assert util.filename_export(str(tmp_path / 'gone.pdf'),
                                str(tmp_path / 'out2.pdf')) is False


# ---------------------------------------------------------------------------
# zip: what a backup archives, and what it leaves out
# ---------------------------------------------------------------------------

def make_repository(tmp_path):
    """A repository shaped like a MiAZ one that MiAZHistory has tracked."""
    repo = tmp_path / 'repo'
    (repo / '.conf').mkdir(parents=True)
    (repo / '.conf' / 'repo.json').write_text('{}', encoding='utf-8')
    (repo / 'subdir').mkdir()
    (repo / 'subdir' / 'nested.pdf').write_bytes(b'nested')
    (repo / '20240315-ES-HOU-BANK-INV-rent-PERSON.pdf').write_bytes(b'document')
    git = repo / '.git'
    (git / 'objects').mkdir(parents=True)
    (git / 'objects' / 'pack.idx').write_bytes(b'a copy of every document')
    (git / 'HEAD').write_text('ref: refs/heads/main', encoding='utf-8')
    return repo


def test_zip_archives_everything_by_default(util, tmp_path):
    repo = make_repository(tmp_path)
    target = util.zip(str(tmp_path / 'backup'), str(repo))
    names = set(util.zip_list(target))
    assert '20240315-ES-HOU-BANK-INV-rent-PERSON.pdf' in names
    assert 'subdir/nested.pdf' in names
    assert '.conf/repo.json' in names
    assert '.git/HEAD' in names


def test_zip_leaves_out_what_it_is_told_to(util, tmp_path):
    """MiAZHistory keeps a full copy of every document under .git, so a
    repository backup that includes it is twice the size and twice the wait,
    for a second copy of what the archive already holds."""
    repo = make_repository(tmp_path)
    target = util.zip(str(tmp_path / 'backup'), str(repo), exclude=('.git',))
    names = set(util.zip_list(target))
    assert '20240315-ES-HOU-BANK-INV-rent-PERSON.pdf' in names
    assert 'subdir/nested.pdf' in names
    assert '.conf/repo.json' in names
    assert not [name for name in names if name.startswith('.git/')]


def test_zip_returns_a_path_ending_in_zip(util, tmp_path):
    repo = make_repository(tmp_path)
    target = util.zip(str(tmp_path / 'backup'), str(repo))
    assert target.endswith('.zip')
    assert os.path.exists(target)


def test_zip_and_unzip_make_a_round_trip(util, tmp_path):
    repo = make_repository(tmp_path)
    target = util.zip(str(tmp_path / 'backup'), str(repo), exclude=('.git',))
    restored = tmp_path / 'restored'
    restored.mkdir()
    util.unzip(target, str(restored))
    assert (restored / '20240315-ES-HOU-BANK-INV-rent-PERSON.pdf').read_bytes() == b'document'
    assert (restored / 'subdir' / 'nested.pdf').read_bytes() == b'nested'
    assert (restored / '.conf' / 'repo.json').read_text(encoding='utf-8') == '{}'
    assert not (restored / '.git').exists()


# ---------------------------------------------------------------------------
# dates_from_metadata reads the document once per version of it
# ---------------------------------------------------------------------------

def test_the_document_date_is_read_once_for_repeated_asks(util, tmp_path, monkeypatch):
    """Detect date on the same document twice used to read it twice.

    filename_guess_date is dates_from_metadata(filepath) or
    dates_from_text(concept_hint), so editing the concept and asking again
    re-read the whole file although only the hint had changed. Measured on the
    test repository, ten documents cost 13.8 MB the first time and 13.8 MB the
    second.
    """
    doc = make_pdf(tmp_path, b"<< /CreationDate (D:20250116042015+01'00') >>")
    opens = []
    real_open = open

    def counting_open(path, *args, **kwargs):
        if str(path) == doc:
            opens.append(path)
        return real_open(path, *args, **kwargs)

    monkeypatch.setattr('builtins.open', counting_open)
    assert util.dates_from_metadata(doc) == ['20250116']
    assert util.dates_from_metadata(doc) == ['20250116']
    assert util.dates_from_metadata(doc) == ['20250116']
    assert len(opens) == 1, f'the document was read {len(opens)} times'


def test_an_edited_document_is_read_again(util, tmp_path):
    """The cache is keyed by what the file is, not by its name."""
    doc = make_pdf(tmp_path, b"<< /CreationDate (D:20250116042015+01'00') >>")
    assert util.dates_from_metadata(doc) == ['20250116']

    make_pdf(tmp_path, b"<< /CreationDate (D:20240722042015+01'00') /Pad (xx) >>")
    assert util.dates_from_metadata(doc) == ['20240722'], 'the stale date was kept'


def test_a_document_with_no_date_is_not_read_again_either(util, tmp_path):
    """An empty answer is an answer. Re-reading to find nothing again is the
    same cost as re-reading to find something."""
    doc = make_pdf(tmp_path, b'<< /Title (nothing useful) >>')
    assert util.dates_from_metadata(doc) == []
    opens = []
    real_open = open

    def counting_open(path, *args, **kwargs):
        if str(path) == doc:
            opens.append(path)
        return real_open(path, *args, **kwargs)

    import builtins
    builtins.open = counting_open
    try:
        assert util.dates_from_metadata(doc) == []
    finally:
        builtins.open = real_open
    assert opens == [], 'the document was read again to find nothing again'


# filename_delete

def _deleted_signals(util):
    seen = []
    handler = util.connect('filename-deleted', lambda _u, paths: seen.append(set(paths)))
    return seen, handler


def test_filename_delete_moves_to_the_trash(util, tmp_path, fake_trash):
    doc = tmp_path / '20240101-ES-HOU-A-INV-x-B.pdf'
    doc.write_text('x')
    seen, handler = _deleted_signals(util)
    try:
        outcome = util.filename_delete({str(doc)})
    finally:
        util.disconnect(handler)
    assert not doc.exists()
    assert (fake_trash / doc.name).exists()
    assert outcome.removed == {str(doc)}
    assert outcome
    assert seen == [{str(doc)}]


def test_filename_delete_reports_a_failure_and_announces_only_what_went(util, tmp_path):
    there = tmp_path / 'there.pdf'
    there.write_text('x')
    missing = tmp_path / 'missing.pdf'
    seen, handler = _deleted_signals(util)
    try:
        outcome = util.filename_delete({str(there), str(missing)})
    finally:
        util.disconnect(handler)
    assert outcome.removed == {str(there)}
    assert set(outcome.failed) == {str(missing)}
    assert not outcome
    assert seen == [{str(there)}]


def test_filename_delete_leaves_a_file_with_no_trash_alone(util, tmp_path, monkeypatch):
    from MiAZ.backend import util as util_module

    def refuse(_path):
        raise util_module.TrashUnsupported('no trash here')

    monkeypatch.setattr(util_module, 'trash_file', refuse)
    doc = tmp_path / 'doc.pdf'
    doc.write_text('x')
    seen, handler = _deleted_signals(util)
    try:
        outcome = util.filename_delete({str(doc)})
    finally:
        util.disconnect(handler)
    assert doc.exists()
    assert outcome.no_trash == {str(doc)}
    assert seen == []


def test_filename_delete_permanent_skips_the_trash(util, tmp_path, fake_trash):
    doc = tmp_path / 'doc.pdf'
    doc.write_text('x')
    outcome = util.filename_delete({str(doc)}, permanent=True)
    assert outcome.removed == {str(doc)}
    assert not doc.exists()
    assert list(fake_trash.iterdir()) == []


def test_trash_file_turns_not_supported_into_trash_unsupported(monkeypatch):
    from gi.repository import Gio, GLib
    from MiAZ.backend import util as util_module

    class Refusing:
        def trash(self, _cancellable):
            raise GLib.Error.new_literal(Gio.io_error_quark(), 'nope',
                                         Gio.IOErrorEnum.NOT_SUPPORTED)

    monkeypatch.setattr(util_module.Gio.File, 'new_for_path', staticmethod(lambda _p: Refusing()))
    with pytest.raises(util_module.TrashUnsupported):
        REAL_TRASH_FILE('/whatever')


def test_signals_from_a_worker_reach_handlers_on_the_main_thread(util, tmp_path):
    """filename-added emitted by a worker (batched import, scan) used to run
    every handler on that worker, where they touch widgets."""
    import threading
    from gi.repository import GLib
    source = tmp_path / 'in.pdf'
    source.write_text('x')
    target = tmp_path / 'out.pdf'
    seen = []
    handler = util.connect('filename-added',
                           lambda _u, path: seen.append(threading.current_thread()))
    try:
        worker = threading.Thread(target=util.filename_import,
                                  args=(str(source), str(target)))
        worker.start()
        worker.join()
        assert seen == [], 'nothing runs on the worker'
        context = GLib.MainContext.default()
        while context.pending():
            context.iteration(False)
        assert seen == [threading.main_thread()]
    finally:
        util.disconnect(handler)
