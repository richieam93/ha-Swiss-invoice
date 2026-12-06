import io, re, tempfile, unittest
from pathlib import Path
from fastapi.testclient import TestClient
from pypdf import PdfReader
from app.main import create_app
from app.db import db_connect

class InvoiceWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.client=TestClient(create_app(self.root))
        self.client.post('/setup',data={'_csrf':self.token('/setup'),'company_name':'Beispielfirma AG','email':'owner@example.example','full_name':'Testkonto','password':'TestPasswort!123456','password2':'TestPasswort!123456'})
        self.client.post('/customers/save',data={'_csrf':self.token(),'name':'Beispielkunde AG','street':'Musterstrasse','building':'1','zip':'3000','city':'Bern','country':'CH'})
        self.client.post('/items/save',data={'_csrf':self.token(),'name':'Testartikel','sku':'SKU-TEST-001','kind':'product','price':'20','cost':'10','stock':'0','track_stock':'1','description':'Standardtext'})
    def tearDown(self): self.client.close();self.tmp.cleanup()
    def token(self,path='/dashboard'): return re.search(r'name="_csrf" value="([a-f0-9]+)"',self.client.get(path).text)[1]
    def query(self,sql):
        con=db_connect(self.root/'rechnung.sqlite3')
        try:return [dict(r) for r in con.execute(sql)]
        finally:con.close()
    def workflow(self,**kwargs):
        return self.client.post('/settings/invoice-workflow',data={'_csrf':self.token(),**kwargs})
    def data(self,**kwargs):
        return {'_csrf':self.token(),'kind':'invoice','customer_id':'1','invoice_date':'2026-12-03','due_date':'2027-01-02','currency':'CHF','number':'RE-TEST-1','order_number':'PO-TEST-77','description[]':'Testartikel','free_text[]':'Zusatztext nur auf Position','qty[]':'2','unit[]':'Stk.','price[]':'20','tax_rate[]':'0','discount[]':'0','item_id[]':'1',**kwargs}
    def pdftext(self,path): return '\n'.join(x.extract_text() for x in PdfReader(io.BytesIO(self.client.get(path).content)).pages)
    def test_draft_stock_confirmation_and_copy(self):
        self.client.post('/invoices/save',data=self.data())
        line=self.query('SELECT * FROM invoice_lines')[0];self.assertEqual(line['sku'],'SKU-TEST-001');self.assertEqual(line['free_text'],'Zusatztext nur auf Position')
        r=self.client.post('/invoices/1/issue',data={'_csrf':self.token()});self.assertIn('Trotzdem verrechnen',r.text)
        self.assertEqual(self.query('SELECT stock FROM items')[0]['stock'],'0');self.assertEqual(self.query('SELECT status FROM invoices')[0]['status'],'draft')
        r=self.client.post('/invoices/1/issue',data={'_csrf':self.token(),'allow_shortage':'1'});self.assertEqual(r.status_code,200)
        self.assertEqual(self.query('SELECT stock FROM items')[0]['stock'],'-2')
        text=self.pdftext('/invoices/1/pdf');
        for word in ('SKU-TEST-001','Zusatztext nur auf Position','PO-TEST-77','Kundennr.'):
            self.assertIn(word,text)
        self.client.post('/invoices/1/copy',data={'_csrf':self.token(),'action':'copy'})
        self.assertEqual(self.query('SELECT order_number FROM invoices WHERE id=2')[0]['order_number'],'PO-TEST-77')
        self.assertEqual(self.query('SELECT free_text FROM invoice_lines WHERE invoice_id=2')[0]['free_text'],'Zusatztext nur auf Position')
    def test_direct_issue_and_revision_paid_and_remove(self):
        self.workflow(invoice_direct_issue='1',invoice_allow_edit='1',invoice_allow_remove='1')
        r=self.client.post('/invoices/save',data=self.data());self.assertIn('Kein ausreichender Lagerbestand',r.text);self.assertEqual(self.query('SELECT * FROM invoices'),[])
        self.client.post('/invoices/save',data=self.data(allow_shortage='1'))
        old=self.query('SELECT * FROM invoices')[0];self.assertEqual(old['status'],'sent')
        old_pdf=(self.root/old['pdf_file']).read_bytes()
        r=self.client.post('/invoices/1/payment',data={'_csrf':self.token(),'amount':'40','paid_at':'2026-12-03','method':'Bank'});self.assertEqual(r.status_code,200)
        self.assertEqual(self.query('SELECT paid_total FROM invoices')[0]['paid_total'],'40.00')
        self.assertIn('Freitext unter dieser Position',self.client.get('/invoices/1/edit').text)
        r=self.client.post('/invoices/save',data=self.data(id='1',allow_shortage='1',**{'qty[]':'3'}));self.assertEqual(r.status_code,200)
        inv=self.query('SELECT * FROM invoices')[0];self.assertEqual(inv['total'],'60.00');self.assertEqual(inv['paid_total'],'40.00');self.assertEqual(self.query('SELECT stock FROM items')[0]['stock'],'-3')
        self.assertEqual(self.client.get('/invoices/1/revisions/1/pdf').content,old_pdf)
        self.assertNotEqual(inv['pdf_file'],old['pdf_file'])
        r=self.client.post('/invoices/1/delete',data={'_csrf':self.token()});self.assertEqual(r.status_code,200)
        self.assertTrue(self.query('SELECT removed_at FROM invoices')[0]['removed_at']);self.assertEqual(len(self.query('SELECT * FROM payments')),1)
        self.assertNotIn('RE-TEST-1',self.client.get('/invoices').text);self.assertIn('RE-TEST-1',self.client.get('/invoices?status=removed').text)
        self.client.post('/invoices/1/restore',data={'_csrf':self.token()});self.assertIn('RE-TEST-1',self.client.get('/invoices').text)
    def test_disabled_revision_and_failed_revision_rollback(self):
        self.client.post('/invoices/save',data=self.data());self.client.post('/invoices/1/issue',data={'_csrf':self.token(),'allow_shortage':'1'})
        self.client.post('/invoices/save',data=self.data(id='1',**{'qty[]':'3'}));self.assertEqual(self.query('SELECT total FROM invoices')[0]['total'],'40.00')
        self.workflow(invoice_allow_edit='1')
        self.client.post('/invoices/save',data=self.data(id='1',**{'qty[]':'3'}));self.assertEqual(self.query('SELECT total FROM invoices')[0]['total'],'40.00');self.assertEqual(self.query('SELECT stock FROM items')[0]['stock'],'-2');self.assertEqual(self.query('SELECT * FROM invoice_revisions'),[])

class InvoiceMetadataPDFTests(unittest.TestCase):
    def test_reference_fields_and_multiline_text_both_layouts(self):
        import json
        from app.pdf import make_pdf
        from app.billing import summarize
        from app.designer import dumps_layout,editor_layout
        from app.template_library import DEFAULTS
        calc=summarize([{'description':'Testposition','free_text':'Untere Textzeile\nWeiterer Freitext','sku':'SKU-MUSTER-1','qty':'2','price':'12','unit':'Stk.','tax_rate':'0'}])
        inv={'kind':'invoice','number':'RE-MUSTER','order_number':'BEST-123','invoice_date':'2026-12-03','due_date':'2027-01-02','currency':'CHF','notes':'',**{k:v for k,v in calc.items() if k!='lines'}}
        inv['tax_breakdown']=json.dumps(inv['tax_breakdown'])
        co={**DEFAULTS,'name':'Beispielfirma AG','street':'Musterweg','zip':'3000','city':'Bern','country':'CH','tax_registered':0}
        for free in (0,1):
            with self.subTest(free=free):
                company={**co,'designer_enabled':free,'designer_layout':dumps_layout(editor_layout(co))}
                pdf,_=make_pdf(inv,company,{'name':'Beispielkunde','number':'K-123'},calc['lines'])
                text='\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(pdf)).pages)
                for token in ['K-123','BEST-123','SKU-MUSTER-1','Untere Textzeile','Weiterer Freitext']:self.assertIn(token,text)
