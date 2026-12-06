import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfReader
from app.db import db_connect
from app.main import create_app
from app.designer import dumps_layout, default_layout

class LayoutSelectionTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.client=TestClient(create_app(self.root),follow_redirects=True)
        self.client.get('/setup')
        self.client.post('/setup',data={'_csrf':self.token('/setup'),'company_name':'Rechtliche Firma AG','email':'admin@example.example','full_name':'Admin','password':'TestPasswort2026!','password2':'TestPasswort2026!'})
        self.client.post('/settings',data={'_csrf':self.token('/settings'),'name':'Rechtliche Firma AG','street':'Talstrasse','building':'11','zip':'3011','city':'Bern','country':'CH','iban':'CH9300762011623852957','currency':'CHF','default_due_days':'30'})
        self.client.post('/customers/save',data={'_csrf':self.token('/customers'),'name':'Kunde AG','street':'Hauptstrasse','building':'1','zip':'8000','city':'Zuerich','country':'CH'})
    def tearDown(self):
        self.client.close();self.tmp.cleanup()
    def token(self,path='/templates'):
        return re.search(r'name="_csrf"[^>]*value="([a-f0-9]+)"',self.client.get(path).text).group(1)
    def sql(self,q,args=()):
        con=db_connect(self.root/'rechnung.sqlite3')
        try:return [dict(r) for r in con.execute(q,args)]
        finally:con.close()
    def image(self,color):
        b=io.BytesIO();Image.new('RGB',(72,38),color).save(b,'PNG');return b.getvalue()
    def save_template(self,name,free=False,color='red'):
        data={'_csrf':self.token('/templates/designer' if free else '/templates'),'template_name':name,'save_as':'1','template_show_logo':'1','template_sender_mode':'custom','template_sender_name':name,'template_sender_street':'Musterweg','template_sender_building':'','template_sender_zip':'3000','template_sender_city':'Bern','template_sender_country':'CH','template_sender_email':'','template_sender_phone':''}
        if free:
            data.update(designer_layout=dumps_layout(default_layout()),designer_enabled='1')
        else:data.update(template_title='Rechnung',template_style='modern')
        r=self.client.post('/templates/designer/save' if free else '/templates/save-as',data=data,files={'template_logo_upload':('logo.png',self.image(color),'image/png')})
        self.assertEqual(r.status_code,200)
        rows=self.sql('SELECT * FROM invoice_templates WHERE name=?',(name,));self.assertEqual(len(rows),1,r.text[:500]);return rows[0]
    def invoice(self,selection,**kw):
        data={'_csrf':self.token('/invoices/new'),'kind':'invoice','customer_id':'1','invoice_date':'2026-12-03','service_date':'2026-12-03','due_date':'2027-01-03','currency':'CHF','discount':'0','description[]':'Arbeit','qty[]':'1','unit[]':'Std.','price[]':'100','tax_rate[]':'0','item_id[]':'','discount[]':'0','layout_selection':str(selection),'company_id':'1'}
        data.update(kw);return data
    def pdf(self,r):
        self.assertEqual(r.status_code,200,r.text[:200] if r.status_code!=200 else '')
        return PdfReader(io.BytesIO(r.content))
    def test_two_layouts_logo_sender_preview_snapshot_and_qr(self):
        a=self.save_template('Werkstatt Nord',color='red');b=self.save_template('Werkstatt Sued',True,'blue')
        ap=json.loads(a['payload']);bp=json.loads(b['payload']);self.assertNotEqual(ap['template_logo_path'],bp['template_logo_path'])
        self.assertIn('Werkstatt Nord',self.client.get('/invoices/new').text)
        preview=self.pdf(self.client.post('/invoices/preview.pdf',data=self.invoice(a['id'],_full_preview='1')))
        self.assertIn('Werkstatt Nord',preview.pages[0].extract_text());self.assertGreaterEqual(len(preview.pages[0].images),1)
        self.assertNotIn('Talstrasse 11',preview.pages[0].extract_text());self.assertNotIn('Werkstatt Sued',preview.pages[0].extract_text())
        self.client.post('/invoices/save',data=self.invoice(a['id']))
        self.client.post('/invoices/save',data=self.invoice(b['id']))
        self.assertEqual(self.sql('SELECT layout_name FROM invoices ORDER BY id'),[{'layout_name':'Werkstatt Nord'},{'layout_name':'Werkstatt Sued'}])
        p1=self.pdf(self.client.get('/invoices/1/pdf'));p2=self.pdf(self.client.get('/invoices/2/pdf'))
        self.assertIn('Werkstatt Nord',p1.pages[0].extract_text());self.assertIn('Werkstatt Sued',p2.pages[0].extract_text())
        self.assertGreaterEqual(len(p2.pages[0].images),1)
        self.assertIn('Rechtliche Firma AG',p1.pages[-1].extract_text())
        self.assertEqual(self.sql('SELECT name FROM invoice_templates WHERE active=1')[0]['name'],'Werkstatt Sued')
        # Delete an inactive library entry: the already selected invoice still renders correctly.
        self.client.post('/templates/delete',data={'_csrf':self.token(),'template_id':a['id']})
        self.assertIn('Gespeichertes Layout: Werkstatt Nord',self.client.get('/invoices/1/edit').text)
        self.client.post('/invoices/1/issue',data={'_csrf':self.token()})
        self.assertEqual(self.sql('SELECT status FROM invoices WHERE id=1')[0]['status'],'sent')
        self.assertIn('Werkstatt Nord',self.pdf(self.client.get('/invoices/1/pdf')).pages[0].extract_text())
    def test_presets_no_duplicates_and_no_default_change(self):
        for _ in range(2):self.client.post('/templates/presets',data={'_csrf':self.token()})
        self.assertEqual(len(self.sql('SELECT * FROM invoice_templates')),4)
        self.assertEqual(self.sql('SELECT name FROM invoice_templates WHERE active=1')[0]['name'],'Standard')
    def test_company_archive_restore_delete_and_isolation(self):
        a=self.save_template('Nord')
        self.client.post('/companies/new',data={'_csrf':self.token(),'name':'Testfirma'})
        self.assertNotIn('Nord',self.client.get('/invoices/new').text)
        r=self.client.post('/invoices/preview.pdf',data=self.invoice(a['id'],company_id='2'))
        self.assertEqual(r.status_code,422)
        self.client.post('/companies/2/manage',data={'_csrf':self.token('/companies/manage'),'action':'delete','confirm_name':'Testfirma'})
        self.assertEqual(self.sql('SELECT id FROM companies'),[{'id':1}]);self.assertTrue(list((self.root/'backups').glob('vor-geschaeft-loeschen-*.sqlite3')))
        self.client.post('/companies/new',data={'_csrf':self.token(),'name':'Mit Daten'})
        self.assertEqual(self.sql('SELECT MAX(id) n FROM companies')[0]['n'],3)
        self.client.post('/customers/save',data={'_csrf':self.token('/customers'),'name':'Kunde Test'})
        self.client.post('/companies/3/manage',data={'_csrf':self.token('/companies/manage'),'action':'delete','confirm_name':'Mit Daten'})
        self.assertEqual(len(self.sql('SELECT id FROM companies')),2)
        self.client.post('/companies/3/manage',data={'_csrf':self.token('/companies/manage'),'action':'archive','confirm_name':'Mit Daten'})
        self.assertTrue(self.sql('SELECT archived_at FROM companies WHERE id=3')[0]['archived_at'])
        self.assertEqual(self.client.post('/company/switch',data={'_csrf':self.token(),'company_id':3}).status_code,403)
        self.client.post('/companies/3/manage',data={'_csrf':self.token('/companies/manage'),'action':'restore'})
        self.assertEqual(self.sql('SELECT archived_at FROM companies WHERE id=3')[0]['archived_at'],'')
        self.assertEqual(len(self.sql('SELECT * FROM customers WHERE company_id=3')),1)

if __name__=='__main__':unittest.main()
