import unittest
from contextlib import closing
from app.db import db_connect
from tests import test_inventory_rollover_v2125 as base

class ArticleDeleteTests(unittest.TestCase):
    setUp=base.RollForwardTests.setUp
    tearDown=base.RollForwardTests.tearDown
    token=base.RollForwardTests.token
    rows=base.RollForwardTests.rows
    def add_type(self,name):
        return self.client.post('/item-catalog/type',data={'_csrf':self.token('/item-catalog'),'company_id':'1','name':name})
    def remove_type(self,name,n,replacement='',**overrides):
        data={'_csrf':self.token('/item-catalog'),'company_id':'1','name':name,'expected_count':str(n),'confirm':'1','replacement':replacement}
        data.update(overrides)
        return self.client.post('/item-catalog/type/delete',data=data)
    def remove_item(self,i,**overrides):
        with closing(db_connect(self.app.state.db)) as c:
            r=c.execute('SELECT * FROM items WHERE id=?',(i,)).fetchone()
        data={'_csrf':self.token('/items'),'company_id':'1','expected_sku':r['sku'],'expected_created_at':r['created_at'],'confirm':'1'};data.update(overrides)
        return self.client.post(f'/items/{i}/delete',data=data)
    def snapshot(self,year,**extra):
        data={'_csrf':self.token(),'company_id':'1','title':f'Inventur {year}','as_of':f'{year}-12-31','basis':'cost'};data.update(extra)
        return self.client.post('/inventory/create',data=data,follow_redirects=False)
    def test_unused_type_and_builtins(self):
        self.add_type('Testtyp')
        self.assertIn('/item-catalog/type/delete',self.client.get('/item-catalog').text)
        self.assertIn('Artikeltyp gelöscht',self.remove_type('Testtyp',0).text)
        self.assertNotIn('Testtyp',self.client.get('/items').text)
        self.assertIn('können nicht gelöscht',self.remove_type('product',3,'service').text)
        self.assertIn('können nicht gelöscht',self.remove_type('service',0).text)
        self.assertIn('Artikeltyp erstellt',self.add_type('Testtyp').text)
    def test_used_type_reassignment_and_history(self):
        self.add_type('Werkzeug')
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("UPDATE items SET kind='Werkzeug' WHERE sku='A'")
        snap=self.snapshot(2026,kind='Werkzeug');rid=int(snap.headers['location'].split('/')[-1])
        self.assertIn('Ersatztyp',self.remove_type('Werkzeug',1).text)
        self.assertIn('Bitte Seite neu laden',self.remove_type('Werkzeug',0,'product').text)
        self.assertIn('Artikeltyp gelöscht',self.remove_type('Werkzeug',1,'product').text)
        with closing(db_connect(self.app.state.db)) as c:
            self.assertEqual(tuple(c.execute("SELECT kind,stock,cost,price FROM items WHERE sku='A'").fetchone()),('product','2','100','200'))
            self.assertEqual(c.execute("SELECT count(*) FROM item_types WHERE name='Werkzeug'").fetchone()[0],0)
        self.assertEqual(self.rows(rid)['A']['kind'],'Werkzeug')
        self.assertEqual(self.snapshot(2027,previous_id=str(rid)).headers['location'],'/inventory')
        new=self.snapshot(2027,previous_id=str(rid),kind='product');self.assertEqual(self.rows(int(new.headers['location'].split('/')[-1]))['A']['kind'],'product')
    def test_new_item_delete_and_stock_guard(self):
        r=self.client.post('/api/items/quick-create',data={'_csrf':self.token('/invoices/new'),'sku':'TEST','name':'Testartikel','kind':'product','price':'5'})
        i=r.json()['item']['id'];self.assertIn(f'/items/{i}/delete',self.client.get('/items').text);self.assertIn('Artikel löschen',self.client.get(f'/items/{i}/edit').text)
        self.assertIn('Löschen muss bestätigt',self.remove_item(i,confirm='0').text)
        self.assertIn('Artikel endgültig gelöscht',self.remove_item(i).text)
        self.assertEqual(self.client.get(f'/items/{i}/edit').status_code,404)
        self.assertIn('mit Lagerbestand',self.remove_item(1).text)
        self.assertEqual(self.client.get('/items/1/edit').status_code,200)
    def test_history_guard_and_company(self):
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("UPDATE items SET stock='0' WHERE id=1")
            c.execute("INSERT INTO stock_movements(company_id,item_id,quantity,note) VALUES(1,1,'1','Test')")
        self.assertIn('nur archiviert',self.remove_item(1).text)
        self.assertEqual(self.remove_item(1,company_id='2').status_code,409)
        self.add_type('Nur lokal');self.assertEqual(self.remove_type('Nur lokal',0,company_id='2').status_code,409)
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("UPDATE memberships SET role='viewer' WHERE company_id=1")
        self.assertEqual(self.remove_type('Nur lokal',0).status_code,403)
        self.assertEqual(self.remove_item(1).status_code,403)
        self.assertNotIn('/item-catalog/type/delete',self.client.get('/item-catalog').text)
