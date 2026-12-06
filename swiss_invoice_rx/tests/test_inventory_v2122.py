import csv, io, re, tempfile, unittest
from contextlib import closing
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import db_connect

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.app=create_app(self.tmp.name); self.client=TestClient(self.app)
        self.client.post('/setup',data={'_csrf':self.csrf('/setup'),'company_name':'Test Firma','email':'admin@example.example','full_name':'Admin User','password':'Passwort_Mindestens_10','password2':'Passwort_Mindestens_10'})
        with closing(db_connect(self.app.state.db)) as c, c:
            c.executemany('INSERT INTO items(company_id,sku,name,kind,cost,price,stock,track_stock,active,unit,lagerort) VALUES(1,?,?,?,?,?,?,?,?,?,?)',[
              ('0007','Kugellager','product','8.50','15.00','24',1,1,'Stk.','A'),('0008','=TEST','product','2.00','4.00','-3',1,1,'m','B'),('0009','Service','service','100','150','0',0,1,'h',''),('0010','Archiv','product','3','5','2',1,0,'Stk.','B'),('0011','Archiv leer','product','2','5','0',1,0,'Stk.','B')])
    def tearDown(self): self.client.close(); self.tmp.cleanup()
    def csrf(self,path='/inventory'):
        return re.search(r'name="_csrf" value="([a-f0-9]+)"',self.client.get(path).text).group(1)
    def create(self,basis='cost'):
        r=self.client.post('/inventory/create',data={'_csrf':self.csrf(),'company_id':'1','title':'Jahresinventur 2026','as_of':'2026-12-31','basis':basis},follow_redirects=False)
        self.assertEqual(r.status_code,303); return int(r.headers['location'].split('/')[-1])
    def rows(self,rid):
        with closing(db_connect(self.app.state.db)) as c: return [dict(r) for r in c.execute('SELECT * FROM inventory_lines WHERE snapshot_id=? ORDER BY id',(rid,))]
    def save(self,rid,iid,revision='0',qty='20',price='7,25'):
        return self.client.post(f'/inventory/{rid}/save',data={'_csrf':self.csrf(f'/inventory/{rid}'),'revision':revision,'line_id':str(iid),'qty_'+str(iid):qty,'price_'+str(iid):price})
    def test_snapshot_independence_and_exports(self):
        rid=self.create(); rows=self.rows(rid); self.assertEqual([r['sku'] for r in rows],['0007','0008','0010'])
        self.assertEqual(rows[0]['valuation_price'],'8.50'); self.assertEqual(rows[1]['quantity'],'-3')
        self.assertIn('Inventurwerte gespeichert',self.save(rid,rows[0]['id']).text)
        self.assertEqual(self.rows(rid)[0]['valuation_price'],'7.25')
        with closing(db_connect(self.app.state.db)) as c, c:
            self.assertEqual(tuple(c.execute("SELECT stock,cost,price FROM items WHERE sku='0007'").fetchone()),('24','8.50','15.00'))
            self.assertEqual(c.execute('SELECT count(*) FROM stock_movements').fetchone()[0],0)
            c.execute("UPDATE items SET cost='90',stock='10' WHERE sku='0007'")
        self.assertEqual(self.rows(rid)[0]['quantity'],'20')
        r=self.client.get(f'/inventory/{rid}/export/csv'); self.assertEqual(r.status_code,200)
        lines=list(csv.reader(io.StringIO(r.content.decode('utf-8-sig')),delimiter=';')); self.assertEqual(lines[-1][-1],'145.00'); self.assertEqual(lines[2][4],"'=TEST")
        r=self.client.get(f'/inventory/{rid}/export/pdf'); self.assertEqual(r.status_code,200); self.assertTrue(r.content.startswith(b'%PDF'))
        self.assertIn('90.00',self.client.get('/inventory/live/csv?basis=cost').text)
        self.assertIn('15.00',self.client.get('/inventory/live/csv?basis=price').text)
        self.assertEqual(self.rows(self.create('price'))[0]['valuation_price'],'15.00')
    def test_finalize_and_conflicts(self):
        rid=self.create(); iid=self.rows(rid)[0]['id']; self.save(rid,iid)
        self.assertIn('zwischenzeitlich',self.save(rid,iid,price='99').text)
        self.assertIn('ausserhalb',self.save(rid,iid,revision='1',price='-1').text)
        self.assertEqual(self.rows(rid)[0]['valuation_price'],'7.25')
        r=self.client.post(f'/inventory/{rid}/finalize',data={'_csrf':self.csrf(f'/inventory/{rid}'),'revision':'1','confirm':'1'}); self.assertIn('gegen Änderungen geschützt',r.text)
        self.assertIn('abgeschlossen',self.save(rid,iid,revision='2',price='99').text)
        self.assertEqual(self.rows(rid)[0]['valuation_price'],'7.25')
    def test_tenant_and_role(self):
        rid=self.create(); iid=self.rows(rid)[0]['id']; token=self.csrf(f'/inventory/{rid}')
        with closing(db_connect(self.app.state.db)) as c, c: c.execute("UPDATE memberships SET role='viewer' WHERE company_id=1")
        self.assertEqual(self.client.get(f'/inventory/{rid}/export/csv').status_code,200)
        self.assertEqual(self.client.post(f'/inventory/{rid}/save',data={'_csrf':token,'revision':'0','line_id':str(iid),'qty_'+str(iid):'10','price_'+str(iid):'3'}).status_code,403)
        with closing(db_connect(self.app.state.db)) as c, c:
            c.execute("INSERT INTO companies(name) VALUES('Andere Firma')"); c.execute('UPDATE memberships SET company_id=2 WHERE company_id=1')
        self.assertEqual(self.client.get(f'/inventory/{rid}').status_code,404)
        self.assertEqual(self.client.get(f'/inventory/{rid}/export/pdf').status_code,404)
    def test_empty_snapshot(self):
        with closing(db_connect(self.app.state.db)) as c,c: c.execute('DELETE FROM items')
        rid=self.create(); self.assertEqual(self.rows(rid),[])
        self.assertTrue(self.client.get(f'/inventory/{rid}/export/pdf').content.startswith(b'%PDF'))
