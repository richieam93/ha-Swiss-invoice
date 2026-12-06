"""Regression tests for black-square glyphs after Windows line endings."""
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.billing import summarize
from app.designer import dumps_layout, editor_layout, _fit_text
from app.main import create_app
from app.pdf import make_pdf, wrap_words
from app.pdf_text import normalize_pdf_text, position_pdf_lines, pdf_font
from app.template_library import DEFAULTS


EXAMPLE = ('Fernwartung über AnyDesk\r\n\r\n'
           'Analyse von Computer- und Laptop-Problemen\r\n'
           'Fehleranalyse in Zusammenhang mit Microsoft Defender')


class PdfLinebreakTests(unittest.TestCase):
    def test_normalize_control_characters_and_keep_paragraph_breaks(self):
        self.assertEqual(normalize_pdf_text('A\r\n\r\nB\rC\u2028D'), 'A\n\nB\nC\nD')
        self.assertEqual(normalize_pdf_text('Wort\u00a0mit\u202fAbstand\u200b\ufeff'), 'Wort mit Abstand')
        self.assertEqual(normalize_pdf_text('Eine\tEinrückung\x07'), 'Eine    Einrückung')
        self.assertEqual(_fit_text('A\r\n\r\nB', 'Helvetica', 9, 250), ['A', '', 'B'])
        self.assertEqual(wrap_words('A\r\n\r\nB', 80), ['A', '', 'B'])
        roles = position_pdf_lines({'description': 'Arbeit', 'free_text': EXAMPLE}, 9, 320)
        self.assertIn(('', 'detail'), roles)
        self.assertEqual(roles[0], ('Arbeit', 'title'))
        self.assertNotIn('\r', str(roles))

    def test_pdf_standard_and_designer_no_square_glyphs(self):
        source = [{'description': '06.05.2026 – IT-Support und Fernwartung',
                   'free_text': EXAMPLE + '\r\n\r\n' + 'Noch ein Absatz mit Ω-Zeichen',
                   'qty': '2.5', 'unit': 'Std.', 'price': '80', 'tax_rate': '0'}]
        calc = summarize(source)
        inv = {'kind':'invoice','number':'RE-2026-00002', 'invoice_date':'2026-05-06',
               'due_date':'2026-06-05', 'currency':'CHF','notes':'Hinweis\r\n\r\nNeue Zeile',
               **{k:v for k,v in calc.items() if k != 'lines'}}
        inv['tax_breakdown'] = json.dumps(inv['tax_breakdown'])
        basic = {**DEFAULTS, 'name':'Beispielfirma AG','street':'Weg','zip':'8000',
                 'city':'Zürich','country':'CH','tax_registered':0}
        for mode in (0, 1):
            with self.subTest(mode=mode):
                company = {**basic, 'designer_enabled':mode,
                           'designer_layout':dumps_layout(editor_layout(basic))}
                data, _ = make_pdf(inv, company, {'name':'Kunde'}, calc['lines'])
                self.assertTrue(data.startswith(b'%PDF'))
                text = '\n'.join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)
                for token in ('AnyDesk', 'Analyse von Computer-', 'Fehleranalyse',
                              'Noch ein Absatz', 'Hinweis', 'Neue Zeile', '200.00'):
                    self.assertIn(token, text)
                self.assertNotIn('■', text)
                self.assertNotIn('�', text)
                self.assertNotIn('\r', text)
                self.assertIn('Ω', text)

    def test_existing_database_records_show_clean_pdf(self):
        with tempfile.TemporaryDirectory() as directory:
            client = TestClient(create_app(Path(directory)))
            def token(path):
                response = client.get(path)
                return re.search(r'name="_csrf" value="([a-z0-9]+)"', response.text).group(1)
            client.post('/setup', data={
                '_csrf':token('/setup'), 'company_name':'Beispiel AG',
                'email':'besitzer@example.ch', 'full_name':'Verwaltung',
                'password':'SicheresPasswort!2026','password2':'SicheresPasswort!2026',
            })
            client.post('/customers/save', data={
                '_csrf':token('/dashboard'), 'name':'Musterkunde AG',
                'street':'Strasse', 'building':'7', 'zip':'3000', 'city':'Bern', 'country':'CH',
            })
            saved = client.post('/invoices/save', data={
                '_csrf':token('/invoices/new'), 'kind':'invoice', 'customer_id':'1',
                'invoice_date':'2026-05-06','due_date':'2026-06-05', 'currency':'CHF',
                'description[]':'IT-Support','free_text[]':EXAMPLE,'qty[]':'2.5',
                'unit[]':'Std.', 'price[]':'80', 'tax_rate[]':'0',
                'tax_mode[]':'taxable', 'discount[]':'0', 'item_id[]':'',
            })
            self.assertEqual(saved.status_code, 200)
            page = client.get('/invoices/1/pdf')
            self.assertEqual(page.status_code, 200)
            self.assertEqual(page.headers['content-type'], 'application/pdf')
            content = '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(page.content)).pages)
            self.assertIn('Fernwartung über AnyDesk', content)
            self.assertNotIn('■', content)
            client.close()

    def test_editor_help_describes_paragraphs(self):
        html = Path(__file__).resolve().parents[1] / 'app/templates/invoice_form.html'
        source = html.read_text(encoding='utf-8')
        self.assertIn('Zeilenumbrüche und Leerzeilen werden im PDF', source)


if __name__ == '__main__':
    unittest.main()
