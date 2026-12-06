import csv,io,re,tempfile,unittest
from contextlib import closing
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import db_connect
from pypdf import PdfReader

class RollForwardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.app=create_app(self.tmp.name);self.client=TestClient(self.app)
        self.client.post('/setup',data={'_csrf':self.token('/setup'),'company_name':'Test AG','email':'admin@example.example','full_name':'Tester','password':'Passwort_Mindestens_10','password2':'Passwort_Mindestens_10'})
        with closing(db_connect(self.app.state.db)) as c,c:
            c.executemany('INSERT INTO items(company_id,sku,name,kind,cost,price,stock,track_stock,active) VALUES(1,?,?,\'product\',?,?,?,1,1)', [('A','Alpha','100','200','2'),('B','Beta','50','90','4'),('C','Gamma','20','30','1')])
            c.execute("UPDATE companies SET iban='CH9300762011623852957',street='Testweg',building='1',zip='3000',city='Bern',country='CH'")
            c.execute("INSERT INTO customers(company_id,number,name,zip,city,country) VALUES(1,'0099','Muster AG','8000','Zürich','CH')")
    def tearDown(self): self.client.close();self.tmp.cleanup()
    def token(self,path='/inventory'):
        return re.search(r'name="_csrf"\s+(?:type="hidden"\s+)?value="([a-f0-9]+)"',self.client.get(path).text).group(1)
    def create(self,year,previous=None):
        data={'_csrf':self.token(),'company_id':'1','title':f'Inventur {year}','as_of':f'{year}-12-31','basis':'cost','reduction':'30'}
        if previous:data['previous_id']=str(previous)
        r=self.client.post('/inventory/create',data=data,follow_redirects=False);self.assertEqual(r.status_code,303);return int(r.headers['location'].split('/')[-1])
    def rows(self,rid):
        with closing(db_connect(self.app.state.db)) as c:return {r['sku']:dict(r) for r in c.execute('SELECT * FROM inventory_lines WHERE snapshot_id=?',(rid,))}
    def test_rollover_selection_and_reduction(self):
        old=self.create(2026);a=self.rows(old)['A'];b=self.rows(old)['B']
        self.client.post(f'/inventory/{old}/save',data={'_csrf':self.token(),'revision':'0','selection_fields':'1','line_id':[str(a['id']),str(b['id'])],f'qty_{a["id"]}':'2',f'price_{a["id"]}':'90',f'reduction_{a["id"]}':'30',f'include_{a["id"]}':'1',f'qty_{b["id"]}':'4',f'price_{b["id"]}':'50',f'reduction_{b["id"]}':'30'})
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("UPDATE items SET stock='3',cost='110' WHERE sku='A'");c.execute("DELETE FROM items WHERE sku='C'");c.execute("INSERT INTO items(company_id,sku,name,cost,price,stock,track_stock) VALUES(1,'D','Delta','70','100','1',1)")
        new=self.create(2027,old);rows=self.rows(new)
        self.assertEqual((rows['A']['quantity'],rows['A']['valuation_price'],rows['A']['reduction'],rows['A']['included']),('3','90.00','30.00',1));self.assertIn('Bestand',rows['A']['review']);self.assertEqual(rows['B']['included'],0);self.assertEqual(rows['C']['included'],0);self.assertEqual(rows['D']['included'],0);self.assertIn('Neu',rows['D']['review']);self.assertFalse(rows['B']['review'])
        csvrows=list(csv.reader(io.StringIO(self.client.get(f'/inventory/{new}/export/csv').content.decode('utf-8-sig')),delimiter=';'));self.assertEqual(len(csvrows),3);self.assertEqual(csvrows[1][-2:],['63.00','189.00']);self.assertEqual(csvrows[-1][-1],'189.00')
        pdf=self.client.get(f'/inventory/{new}/export/pdf');text=' '.join(p.extract_text() for p in PdfReader(io.BytesIO(pdf.content)).pages);self.assertIn('Alpha',text);self.assertNotIn('Beta',text);self.assertNotIn('Delta',text)
        self.assertEqual(self.rows(old)['A']['quantity'],'2');self.assertIn('Neu / geändert',self.client.get(f'/inventory/{new}?filter=review').text)
        self.client.post(f'/inventory/{new}/adjust',data={'_csrf':self.token(),'revision':'0','action':'add','sku':'MAN','name':'Manueller Artikel','quantity':'2','price':'100'});self.assertIn('MAN',self.rows(new));self.client.post(f'/inventory/{new}/adjust',data={'_csrf':self.token(),'revision':'1','action':'reduction','reduction':'40'});self.assertEqual(self.rows(new)['A']['reduction'],'40.00')
        with closing(db_connect(self.app.state.db)) as c:self.assertEqual(c.execute("SELECT count(*) FROM items WHERE sku='MAN'").fetchone()[0],0);self.assertEqual(c.execute("SELECT cost FROM items WHERE sku='A'").fetchone()[0],'110')
    def test_full_invoice_qr_preview(self):
        data={'_csrf':self.token('/invoices/new'),'_full_preview':'1','kind':'invoice','customer_id':'1','invoice_date':'2026-12-01','due_date':'2026-12-31','currency':'CHF','description[]':['Testposition'],'qty[]':['2'],'unit[]':['Stk.'],'price[]':['100'],'discount[]':['0'],'tax_rate[]':['0'],'tax_mode[]':['taxable'],'item_id[]':['']}
        r=self.client.post('/invoices/preview.pdf',data=data);self.assertEqual(r.status_code,200);self.assertEqual(r.headers['x-frame-options'],'SAMEORIGIN');pdf=PdfReader(io.BytesIO(r.content));self.assertEqual(len(pdf.pages),2);self.assertIn('NICHT ZAHLBAR',pdf.pages[1].extract_text());self.assertIn('Testposition',pdf.pages[0].extract_text());self.assertTrue(pdf.pages[1].images)
        with closing(db_connect(self.app.state.db)) as c,c:
            self.assertEqual(c.execute('SELECT count(*) FROM invoices').fetchone()[0],0);c.execute("UPDATE customers SET zip='' WHERE id=1")
        r=self.client.post('/invoices/preview.pdf',data=data);self.assertEqual(r.status_code,200);self.assertIn('QR-Zahlteil nicht verfügbar',PdfReader(io.BytesIO(r.content)).pages[1].extract_text())
        html=self.client.get('/invoices/new').text;self.assertIn('customer-search-results',html);self.assertIn('invoice-preview-frame',html)
