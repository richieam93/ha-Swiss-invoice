"""Navigation, paging, filter and reporting regression tests for 2.14."""
import re
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from app.main import create_app
from app.db import transaction
from app.workspaces import REGISTERS, page_navigation
from app.version import VERSION


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app(Path(self.temp.name))
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)
        token = re.search(r'name="_csrf" value="([a-f0-9]+)"', self.client.get('/setup').text).group(1)
        res = self.client.post('/setup', data={'_csrf': token, 'company_name': 'Test AG',
            'full_name': 'Test Admin', 'email': 'owner@example.invalid', 'password': 'TestPassword123!',
            'password2': 'TestPassword123!'})
        self.assertEqual(res.status_code, 200)

    def test_all_registers_and_server_active_state(self):
        for register in REGISTERS:
            with self.subTest(register=register.key):
                result = self.client.get(register.url)
                self.assertEqual(result.status_code, 200)
                self.assertIn(f'data-current-nav="{register.key}"', result.text)
                self.assertIn(f'data-nav-key="{register.key}" aria-current="page"', result.text)
                self.assertIn(f'workspaces.css?v={VERSION}', result.text)
                self.assertIn(f'workspaces.js?v={VERSION}', result.text)
        self.assertIn('data-current-nav="items"',self.client.get('/item-catalog').text)
        self.assertIn('data-current-nav="quotes"',self.client.get('/invoices/new?kind=quote').text)
        self.assertIn('data-section-index',self.client.get('/settings').text)

    def test_role_aware_navigation_metadata(self):
        for role in ('viewer', 'editor'):
            result = page_navigation('/invoices','invoices.html',{'kind':'quote'},role)
            self.assertEqual(result['key'],'quotes')
            self.assertEqual(len(result['tabs']),4)
            self.assertFalse(any(r.role=='admin' for r in result['registers']))
            self.assertEqual(bool(result['create']),role=='editor')
        self.assertEqual(page_navigation('/settings','settings.html',{},'viewer')['key'],'')

    def test_bank_pagination_preserves_filters_and_matched_link(self):
        with transaction(self.app.state.db,True) as con:
            con.executemany('''INSERT INTO bank_transactions(company_id,fingerprint,source,account_iban,
                value_date,amount,currency,debtor,status) VALUES(1,?,'camt.053','CH','2026-01-01','10','CHF',?,'ignored')''',
                [(f'fp-{i}',f'Buchung-{i:03}') for i in range(31)])
        first=self.client.get('/bank?status=ignored&currency=CHF&q=Buchung')
        second=self.client.get('/bank?status=ignored&currency=CHF&q=Buchung&page=2')
        self.assertIn('31 Bankbuchungen',first.text)
        self.assertIn('Seite 1 von 2',first.text)
        self.assertIn('status=ignored&amp;q=Buchung&amp;currency=CHF&amp;page=2',first.text)
        self.assertIn('Buchung-030',first.text)
        self.assertNotIn('Buchung-000',first.text)
        self.assertIn('Buchung-000',second.text)
        self.assertNotIn('Buchung-030',second.text)
        self.assertIn('Seite 2 von 2',self.client.get('/bank?status=ignored&page=999').text)

    def test_bank_invoice_search_reaches_candidates_beyond_first_50(self):
        with transaction(self.app.state.db,True) as con:
            con.executemany("""INSERT INTO invoices(company_id,kind,number,invoice_date,due_date,status,currency,total,paid_total)
                VALUES(1,'invoice',?,'2026-01-01','2026-02-01','issued','CHF','100.00','0.00')""",
                [(f'INV-{i:03}',) for i in range(60)])
            con.execute("""INSERT INTO bank_transactions(company_id,fingerprint,source,account_iban,
                value_date,amount,currency,debtor,status) VALUES(1,'fp-open','camt.053','CH','2026-01-01','10','CHF','Testzahler','open')""")
        default = self.client.get('/bank').text
        self.assertIn('INV-000',default)
        self.assertNotIn('INV-059',default)
        filtered = self.client.get('/bank',params={'invoice_q':'INV-059'}).text
        self.assertIn('INV-059',filtered)
        self.assertNotIn('INV-000',filtered)
        self.assertIn('invoice_q=INV-059',filtered)
        literal = self.client.get('/bank',params={'invoice_q':'%'}).text
        self.assertNotIn('INV-000',literal)
        self.assertIn('Keine passende offene Rechnung',literal)

    def test_recurring_due_and_full_interval_range(self):
        today=date.today().isoformat(); future=(date.today()+timedelta(days=10)).isoformat()
        with transaction(self.app.state.db,True) as con:
            for i in range(53):
                rid=con.execute('''INSERT INTO invoices(company_id,kind,number,invoice_date,due_date)
                    VALUES(1,'invoice',?,?,?)''',(f'PLAN-{i:03}',today,today)).lastrowid
                con.execute('INSERT INTO recurrings(company_id,source_invoice_id,interval_months,next_date) VALUES(1,?,5,?)',
                            (rid,today if i<52 else future))
        first=self.client.get('/recurring?status=due')
        second=self.client.get('/recurring?status=due&page=2')
        self.assertIn('52 Treffer',first.text)
        self.assertIn('Seite 1 von 2',first.text)
        self.assertIn('value="5" selected',first.text)
        self.assertNotIn('PLAN-052',second.text)
        self.assertIn('PLAN-051',second.text)
        self.assertIn('Seite 2 von 2',second.text)

    def test_negative_stock_list_and_csv_agree(self):
        with transaction(self.app.state.db,True) as con:
            con.executemany('INSERT INTO items(company_id,sku,name,stock,track_stock) VALUES(1,?,?,?,1)',
                [('N-1','Negative Testware','-2'),('P-1','Positive Testware','8')])
        for url in ('/items?low=2','/items/list.csv?low=2'):
            result=self.client.get(url)
            self.assertEqual(result.status_code,200)
            self.assertIn('Negative Testware',result.text)
            self.assertNotIn('Positive Testware',result.text)

    def test_extended_search_is_literal_and_company_scoped(self):
        with transaction(self.app.state.db,True) as con:
            con.execute("INSERT INTO customers(company_id,number,name,contact,city,phone) VALUES(1,'K1','Testkunde','Kontaktperson XY','Winterthur','0521234567')")
            con.execute("INSERT INTO items(company_id,sku,name,barcode,lagerort,manufacturer) VALUES(1,'A1','Suchartikel','900123456789','Regal Z9','Hersteller XY')")
            con.execute("INSERT INTO companies(name) VALUES('Anderes Geschäft')")
            con.execute("INSERT INTO customers(company_id,number,name,contact) VALUES(2,'K1','Geheimer Kunde','Kontaktperson XY')")
        for needle in ('Kontaktperson XY','Winterthur','0521234567'):
            data=self.client.get('/api/search',params={'q':needle}).json()
            self.assertEqual([r['title'] for r in data['groups']['customers']],['Testkunde'])
        for needle in ('900123456789','Regal Z9','Hersteller XY'):
            data=self.client.get('/api/search',params={'q':needle}).json()
            self.assertEqual([r['title'] for r in data['groups']['items']],['Suchartikel'])
        self.assertFalse(self.client.get('/api/search',params={'q':'%%'}).json()['groups']['customers'])
        self.assertIn('Testkunde',self.client.get('/customers',params={'q':'Kontaktperson XY'}).text)

    def test_advanced_filters_visible_when_active(self):
        for path in ('/invoices?sort=oldest','/items?low=2','/archive?date_from=2026-01-01'):
            self.assertIn('class="advanced-filter" open',self.client.get(path).text)
        self.assertNotIn('class="advanced-filter" open',self.client.get('/invoices').text)

    def test_reports_presets_and_comparison(self):
        page=self.client.get('/reports?currency=EUR')
        self.assertIn('Diesen Monat',page.text)
        self.assertIn('Dieses Jahr',page.text)
        self.assertIn('Letztes Jahr',page.text)
        self.assertIn('currency=EUR&amp;date_from=',page.text)


if __name__=='__main__':
    unittest.main()
