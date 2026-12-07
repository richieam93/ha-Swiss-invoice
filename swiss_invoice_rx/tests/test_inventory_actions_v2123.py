import tempfile, re, unittest
from contextlib import closing
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import db_connect

from app.version import VERSION

class ActionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.app=create_app(self.tmp.name); self.client=TestClient(self.app)
        self.client.post('/setup',data={'_csrf':self.token('/setup'),'company_name':'Test Firma','email':'admin@example.example','full_name':'Admin User','password':'Passwort_Mindestens_10','password2':'Passwort_Mindestens_10'})
        with closing(db_connect(self.app.state.db)) as c,c:
            c.executemany('INSERT INTO items(company_id,sku,name,category,cost,price,stock,track_stock) VALUES(1,?,?,?,?,?,?,?)',[('001','Filter','Filterartikel F','8.50','15.00','24',1),('002','Elektro','Elektroartikel E','2','4','-3',1),('003','Alt','Unterhalt U','2','5','5',0)])
    def tearDown(self): self.client.close(); self.tmp.cleanup()
    def token(self,path='/inventory'):
        return re.search(r'name="_csrf" value="([a-f0-9]+)"',self.client.get(path).text).group(1)
    def create(self):
        r=self.client.post('/inventory/create',data={'_csrf':self.token(),'company_id':'1','title':'Inventur','as_of':'2026-12-31','basis':'cost'},follow_redirects=False)
        return int(r.headers['location'].split('/')[-1])
    def delete(self,rid,**kwargs):
        data={'_csrf':self.token(),'company_id':'1','revision':'0','confirm':'1',**kwargs}
        return self.client.post(f'/inventory/{rid}/delete',data=data)
    def reset(self,iid,stock,**kwargs):
        data={'_csrf':self.token(),'company_id':'1','expected_stock':stock,'confirm':'1',**kwargs}
        return self.client.post(f'/items/{iid}/stock/reset',data=data)
    def test_delete_draft_preserves_live_and_other_snapshot(self):
        rid=self.create(); other=self.create()
        self.assertIn(f'/inventory/{rid}/delete',self.client.get('/inventory').text)
        self.assertIn('Inventurliste löschen',self.client.get(f'/inventory/{rid}').text)
        self.assertIn('nicht bestätigt',self.delete(rid,confirm='0').text)
        self.assertIn('inzwischen geändert',self.delete(rid,revision='9').text)
        self.assertIn('Hauptlager bleibt unverändert',self.delete(rid).text)
        self.assertEqual(self.client.get(f'/inventory/{rid}').status_code,404)
        self.assertEqual(self.client.get(f'/inventory/{other}').status_code,200)
        with closing(db_connect(self.app.state.db)) as c:
            self.assertEqual(c.execute('SELECT count(*) FROM inventory_lines WHERE snapshot_id=?',(rid,)).fetchone()[0],0)
            self.assertEqual([r[0] for r in c.execute('SELECT stock FROM items ORDER BY id')],['24','-3','5'])
            self.assertEqual(c.execute('SELECT count(*) FROM stock_movements').fetchone()[0],0)
    def test_finalized_admin_only(self):
        rid=self.create()
        self.client.post(f'/inventory/{rid}/finalize',data={'_csrf':self.token(),'revision':'0','confirm':'1'})
        with closing(db_connect(self.app.state.db)) as c,c: c.execute("UPDATE memberships SET role='editor'")
        self.assertEqual(self.delete(rid,revision='1').status_code,403)
        with closing(db_connect(self.app.state.db)) as c,c: c.execute("UPDATE memberships SET role='admin'")
        self.assertIn('Inventurliste gelöscht',self.delete(rid,revision='1').text)
    def test_stock_reset_all_types_with_audit_and_snapshot_unchanged(self):
        rid=self.create()
        self.assertIn('Bestand löschen',self.client.get('/items').text)
        self.assertIn('Bestand löschen',self.client.get('/items/3/stock').text)
        self.assertIn('prüfen',self.reset(1,'23').text)
        self.assertIn('bestätigen',self.reset(1,'24',confirm='0').text)
        for i,stock in enumerate(['24','-3','5'],1): self.assertIn('Bestand auf 0 gesetzt',self.reset(i,stock).text)
        self.reset(1,'0')
        with closing(db_connect(self.app.state.db)) as c:
            self.assertEqual([tuple(r) for r in c.execute('SELECT stock,cost,price,track_stock FROM items ORDER BY id')],[('0','8.50','15.00',1),('0','2','4',1),('0','2','5',0)])
            self.assertEqual([r[0] for r in c.execute('SELECT quantity FROM stock_movements ORDER BY id')],['-24','3','-5'])
            self.assertEqual([r[0] for r in c.execute('SELECT quantity FROM inventory_lines WHERE snapshot_id=? ORDER BY id',(rid,))],['24','-3','5'])
    def test_permissions_and_tenant(self):
        rid=self.create(); token=self.token()
        self.assertEqual(self.reset(1,'24',company_id='2').status_code,409)
        self.assertEqual(self.delete(rid,company_id='2').status_code,409)
        with closing(db_connect(self.app.state.db)) as c,c: c.execute("UPDATE memberships SET role='viewer'")
        self.assertEqual(self.reset(1,'24').status_code,403)
        self.assertEqual(self.delete(rid).status_code,403)
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("INSERT INTO companies(name) VALUES('Other')"); c.execute("UPDATE memberships SET role='admin',company_id=2")
        # A revoked active company cannot silently fall back on a write request.
        self.assertEqual(self.client.post(f'/inventory/{rid}/delete',data={'_csrf':token,'company_id':'2','revision':'0','confirm':'1'}).status_code,409)
        self.client.get('/dashboard')
        token=self.token()
        self.assertEqual(self.client.post(f'/inventory/{rid}/delete',data={'_csrf':token,'company_id':'2','revision':'0','confirm':'1'}).status_code,404)
        self.assertEqual(self.client.post('/items/1/stock/reset',data={'_csrf':token,'company_id':'2','expected_stock':'24','confirm':'1'}).status_code,404)
    def test_invoice_filter_present(self):
        html=self.client.get('/invoices/new').text
        for value in ['id="item-category-filter"',f'item_search.js?v={VERSION}','Elektroartikel E','Filterartikel F']:
            self.assertIn(value,html)
