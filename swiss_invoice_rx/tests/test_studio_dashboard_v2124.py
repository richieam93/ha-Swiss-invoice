import io, json, re, tempfile, unittest
from datetime import date
from fastapi.testclient import TestClient
from pypdf import PdfReader
from app.db import transaction
from app.designer import default_layout, dumps_layout
from app.main import create_app

class StudioDashboardTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.app=create_app(self.tmp.name)
        self.c=TestClient(self.app,follow_redirects=True)
        self.c.post('/setup',data={'_csrf':self.csrf('/setup'),'company_name':'Testwerk AG','email':'test@example.example','full_name':'Test','password':'SuperGeheim2026!','password2':'SuperGeheim2026!'})
    def tearDown(self):
        self.c.close(); self.tmp.cleanup()
    def csrf(self,path='/templates'):
        return re.search(r'name="_csrf"[^>]*value="([a-f0-9]+)"',self.c.get(path).text).group(1)
    def text(self,res):
        self.assertEqual(res.status_code,200)
        return '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(res.content)).pages)
    def test_save_to_studio_and_real_preview(self):
        layout=default_layout(); layout['blocks'].append({'id':'custom','kind':'text','x':15,'y':85,'w':90,'h':8,'text':'FREIES TESTLAYOUT'})
        data={'_csrf':self.csrf('/templates/designer'),'designer_layout':dumps_layout(layout),'designer_enabled':'1','return_to':'studio','company_id':'1','active_template_id':'1'}
        res=self.c.post('/templates/designer/save',data=data)
        self.assertEqual(res.url.path,'/templates');self.assertIn('Freies A4-Layout',res.text)
        self.assertIn('id="studio-pdf-frame"',res.text)
        self.assertIn('data-tab="free"',res.text)
        self.assertIn('id="panel-design" role="tabpanel"',res.text)
        pdf=self.c.get('/templates/preview.pdf?kind=quote');self.assertIn('FREIES TESTLAYOUT',self.text(pdf))
        self.assertEqual(pdf.headers['x-frame-options'],'SAMEORIGIN');self.assertIn("frame-ancestors 'self'",pdf.headers['content-security-policy'])
        self.assertEqual(self.c.get('/templates').headers['x-frame-options'],'DENY')
        with transaction(self.app.state.db) as con:
            live=con.execute('SELECT designer_layout FROM companies WHERE id=1').fetchone()[0]
            saved=json.loads(con.execute('SELECT payload FROM invoice_templates WHERE active=1').fetchone()[0]);self.assertEqual(saved['designer_layout'],live)
        data={'_csrf':self.csrf(),'designer_layout':dumps_layout(layout),'designer_enabled':'0','company_id':'1','active_template_id':'1'}
        res=self.c.post('/templates',data=data);self.assertIn('data-tab="identity"',res.text)
        self.assertNotIn('FREIES TESTLAYOUT',self.text(self.c.get('/templates/preview.pdf')))
        data['designer_enabled']='1';self.c.post('/templates',data=data)
        self.assertIn('FREIES TESTLAYOUT',self.text(self.c.get('/templates/preview.pdf')))
    def test_stale_template_guard(self):
        csrf=self.csrf();self.c.post('/templates/save-as',data={'_csrf':csrf,'template_name':'Zweite Vorlage'})
        res=self.c.post('/templates/designer/save',data={'_csrf':csrf,'designer_enabled':'1','designer_layout':dumps_layout(default_layout()),'company_id':'1','active_template_id':'1'})
        self.assertEqual(res.status_code,409)
    def test_dashboard_inventory_and_links(self):
        with transaction(self.app.state.db,True) as con:
            con.execute("INSERT INTO items(company_id,sku,name,stock,cost,track_stock,reorder_point) VALUES(1,'A','Testartikel','8','3.25',1,'10')")
            con.execute("INSERT INTO items(company_id,sku,name,stock,cost,track_stock,reorder_point) VALUES(1,'B','Fehlbestand','-2','2.00',1,'0')")
            con.execute("INSERT INTO inventory_snapshots(company_id,title,as_of,company_name,currency,price_basis) VALUES(1,'Testinventur',?,'Testwerk AG','CHF','cost')",(date.today().isoformat(),))
            con.execute("INSERT INTO suppliers(company_id,number,name) VALUES(1,'L1','Testlieferant')")
        res=self.c.get('/dashboard?currency=EUR');self.assertEqual(res.status_code,200)
        self.assertIn('22.00',res.text);self.assertIn('Vorläufiger Lagerwert · CHF',res.text);self.assertIn('Testinventur',res.text)
        self.assertIn('/inventory/live/pdf?basis=cost',res.text);self.assertEqual(res.text.count('class="dashboard-bar-col"'),6)
        self.assertIn('Fakturierte Beträge',res.text);self.assertIn('Negative Bestände',res.text)
