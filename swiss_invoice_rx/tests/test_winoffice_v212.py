import io, re, tempfile, unittest, zipfile, sqlite3
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import db_connect


def bundle():
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w') as z:
        z.writestr('01_Kunden_2_Import.csv','number;name;contact;email;phone;street;building;zip;city;country;group_name;notes;payment_days\n001;Test AG;;;;; ;6000;Luzern;CH;Kunden;;30\n002;Test AG;;;;;;6000;Luzern;CH;Kunden;;\n')
        z.writestr('03_Artikel_2_Alle_Originalwerte.csv','sku;name;kind;category;description;cost;price;tax_rate;tax_mode;stock;track_stock;reorder_point\n0007;Teil;product;Material;Alt;1.234;10.125;0;exempt;-3;1;7\n0008;Teil 2;product;Material;Alt;2;4;6.5;;3;1;1\n')
    return stream.getvalue()

class WinOfficeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.app=create_app(self.tmp.name);self.client=TestClient(self.app)
        self.client.post('/setup',data={'_csrf':self.csrf('/setup'),'company_name':'Test Firma','email':'admin@example.example','full_name':'Admin User','password':'Passwort_Mindestens_10','password2':'Passwort_Mindestens_10'})
    def tearDown(self): self.client.close(); self.tmp.cleanup()
    def csrf(self,path='/import/winoffice'):
        return re.search(r'name="_csrf" value="([a-f0-9]+)"',self.client.get(path).text).group(1)
    def preview(self,raw=None,**kwargs):
        data={'_csrf':self.csrf(),'company_id':'1','customers':'1','items':'1','missing_days':'14','price_basis':'net','tax_exempt':'zero','tax_historical':'zero','tax_unknown':'zero'};data.update(kwargs)
        return self.client.post('/import/winoffice/preview',data=data,files={'file':('test.zip',raw or bundle(),'application/zip')})
    def apply(self,r):
        token=re.search(r'name="token" type="hidden" value="([a-f0-9]+)"',r.text).group(1)
        csrf=re.search(r'name="_csrf" value="([a-f0-9]+)"',r.text).group(1)
        return self.client.post('/import/winoffice/apply',data={'_csrf':csrf,'token':token,'confirm':'1'})
    def counts(self):
        with db_connect(self.app.state.db) as c: return tuple(c.execute('SELECT count(*) FROM '+t).fetchone()[0] for t in ('customers','items'))
    def test_preview_apply_reimport(self):
        r=self.preview(); self.assertIn('Importvorschau – noch keine Daten geschrieben',r.text); self.assertEqual(self.counts(),(0,0))
        r=self.apply(r);self.assertIn('4 neu',r.text);self.assertEqual(self.counts(),(2,2))
        with db_connect(self.app.state.db) as c:
            self.assertEqual([tuple(x) for x in c.execute('SELECT number,payment_days FROM customers ORDER BY number')],[('001',30),('002',14)])
            self.assertEqual(tuple(c.execute("SELECT stock,reorder_point,price,cost FROM items WHERE sku='0007'").fetchone()),('-3','7','10.13','1.23'))
            self.assertEqual(c.execute('SELECT count(*) FROM stock_movements').fetchone()[0],2)
            self.assertEqual(c.execute('SELECT count(*) FROM winoffice_sources').fetchone()[0],4)
        backups=list((Path(self.tmp.name)/'backups').glob('vor-winoffice-*.sqlite3')); self.assertEqual(len(backups),1)
        with sqlite3.connect(backups[0]) as c: self.assertEqual(c.execute('SELECT count(*) FROM customers').fetchone()[0],0)
        r=self.apply(self.preview()); self.assertIn('4 vorhandene Nummern',r.text); self.assertEqual(self.counts(),(2,2))
    def test_requires_mapping_and_valid_zip(self):
        self.assertIn('MWST-Zuordnung fehlt',self.preview(tax_exempt='').text)
        self.assertIn('ZIP ungueltig',self.preview(b'no ZIP').text);self.assertEqual(self.counts(),(0,0))
    def test_stale_preview(self):
        r=self.preview()
        with db_connect(self.app.state.db) as c: c.execute("INSERT INTO customers(company_id,number,name) VALUES(1,'001','Existing')")
        self.assertIn('seit Vorschau geaendert',self.apply(r).text); self.assertEqual(self.counts(),(1,0))
    def test_missing_confirm(self):
        r=self.preview();token=re.search(r'name="token" type="hidden" value="([a-f0-9]+)"',r.text).group(1)
        csrf=re.search(r'name="_csrf" value="([a-f0-9]+)"',r.text).group(1)
        self.assertIn('ausdruecklich bestaetigen',self.client.post('/import/winoffice/apply',data={'_csrf':csrf,'token':token}).text); self.assertEqual(self.counts(),(0,0))
