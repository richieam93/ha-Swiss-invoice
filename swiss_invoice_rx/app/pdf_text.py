"""Shared text preparation for invoice PDFs.

Windows CRLF line endings must never be passed to ReportLab's drawString:
Helvetica paints the carriage return as a black square. Normalise only at
render time so existing invoices and originals in the database are preserved.
"""
from pathlib import Path
import unicodedata

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase.pdfmetrics import stringWidth


def normalize_pdf_text(value):
    """Keep meaningful paragraphs; discard invisible paste/control artefacts."""
    text = unicodedata.normalize('NFC', str(value or ''))
    text = (text.replace('\r\n', '\n').replace('\r', '\n')
                .replace('\u0085', '\n').replace('\u2028', '\n')
                .replace('\u2029', '\n').replace('\x0b', '\n').replace('\x0c', '\n')
                .replace('\t', '    ')
                .replace('\u00a0', ' ').replace('\u202f', ' ')
                .replace('\u2007', ' ').replace('\u200b', '')
                .replace('\u2060', '').replace('\ufeff', '')
                .replace('\u00ad', ''))
    # Backspace, DEL, bidi overrides, zero-width formatting marks, etc. must
    # not appear as square glyphs or affect text direction in PDFs.
    return ''.join(c for c in text if c == '\n' or unicodedata.category(c) not in ('Cc', 'Cf', 'Cs'))


_FONT_ROOT = Path('/usr/share/fonts/truetype/dejavu')
_FONT_AVAILABLE = None


def pdf_font(value, bold=False):
    """Use the standard Helvetica font unless pasted characters need Unicode."""
    global _FONT_AVAILABLE
    normal = 'Helvetica-Bold' if bold else 'Helvetica'
    text = normalize_pdf_text(value)
    try:
        text.encode('cp1252')
        return normal
    except UnicodeEncodeError:
        pass
    if _FONT_AVAILABLE is None:
        _FONT_AVAILABLE = all((_FONT_ROOT / filename).is_file()
                              for filename in ('DejaVuSans.ttf', 'DejaVuSans-Bold.ttf'))
        if _FONT_AVAILABLE:
            try:
                pdfmetrics.registerFont(TTFont('SwissRXUnicode', str(_FONT_ROOT / 'DejaVuSans.ttf')))
                pdfmetrics.registerFont(TTFont('SwissRXUnicode-Bold', str(_FONT_ROOT / 'DejaVuSans-Bold.ttf')))
            except Exception:
                _FONT_AVAILABLE = False
    return ('SwissRXUnicode-Bold' if bold else 'SwissRXUnicode') if _FONT_AVAILABLE else normal


def fit_pdf_lines(value, font, size, available):
    """Wrap by actual font width while retaining blank lines as empty rows."""
    out = []
    for paragraph in normalize_pdf_text(value).split('\n'):
        if not paragraph.strip():
            out.append('')
            continue
        part = ''
        for word in paragraph.split(' '):
            proposed = word if not part else part + ' ' + word
            if stringWidth(proposed, font, size) <= available:
                part = proposed
                continue
            if part:
                out.append(part)
                part = ''
            if stringWidth(word, font, size) <= available:
                part = word
            else:
                chunk = ''
                for character in word:
                    if chunk and stringWidth(chunk + character, font, size) > available:
                        out.append(chunk)
                        chunk = ''
                    chunk += character
                part = chunk
        out.append(part)
    return out


def position_pdf_lines(line, size, available):
    """Return formatted (text, role) lines shared by both invoice PDF layouts."""
    rows = []
    for role, value in (
        ('title', line.get('description', '')),
        ('detail', 'Art.-Nr.: ' + str(line['sku']) if line.get('sku') else ''),
        ('detail', line.get('free_text', '')),
    ):
        value = normalize_pdf_text(value)
        if not value.strip():
            continue
        font = pdf_font(value, bold=(role == 'title'))
        for part in fit_pdf_lines(value, font, size, available):
            rows.append((part, role))
    return rows or [('', 'title')]
