import csv,io
from contextlib import closing
import unittest
from tests import test_inventory_rollover_v2125 as base
from app.db import db_connect
from pypdf import PdfReader

class ArticleTypeTests(unittest.TestCase):
    setUp=base.RollForwardTests.setUp
    tearDown=base.RollForwardTests.tearDown
    token=base.RollForwardTests.token
    rows=base.RollForwardTests.rows
    def add_type(self,name):
        return self.client.post('/item-catalog/type',data={'_csrf':self.token('/item-catalog'),'company_id':'1','name':name})
    def snapshot(self,year,kinds=None,previous=None):
        data={'_csrf':self.token(),'company_id':'1','title':f'Inventur {year}','as_of':f'{year}-12-31','basis':'cost'}
        if kinds is not None:data['kind']=kinds
        if previous:data['previous_id']=str(previous)
        response=self.client.post('/inventory/create',data=data,follow_redirects=False)
        self.assertEqual(response.status_code,303)
        return int(response.headers['location'].split('/')[-1])
    def csv_rows(self,url):
        r=self.client.get(url);self.assertEqual(r.status_code,200)
        return list(csv.DictReader(io.StringIO(r.content.decode('utf-8-sig')),delimiter=';'))
    def test_custom_type_workflow(self):
        self.assertIn('Artikeltyp erstellt',self.add_type('Werkstattmaterial').text)
        self.assertIn('bereits vorhanden',self.add_type('werkstattmaterial').text)
        self.assertIn('bereits vorhanden',self.add_type('Produkt').text)
        self.assertIn('Werkstattmaterial',self.client.get('/items/1/edit').text)
        data={'_csrf':self.token('/items/1/edit'),'id':'1','sku':'A','name':'Alpha','kind':'Werkstattmaterial','category':'E','cost':'100','price':'200','stock':'2','track_stock':'1'}
        self.assertIn('Artikel gespeichert',self.client.post('/items/save',data=data).text)
        quick=self.client.post('/api/items/quick-create',data={'_csrf':self.token('/invoices/new'),'sku':'W','name':'Werkzeug','kind':'Werkstattmaterial','category':'B','stock':'1','cost':'15','price':'20','track_stock':'1'})
        self.assertEqual(quick.status_code,200); self.assertEqual(quick.json()['item']['kind'],'Werkstattmaterial')
        quick=self.client.post('/api/items/quick-create',data={'_csrf':self.token('/invoices/new'),'sku':'S','name':'Service','kind':'service','price':'90'})
        self.assertEqual(quick.status_code,200)
        html=self.client.get('/items?kind=Werkstattmaterial').text
        self.assertIn('Werkzeug',html);self.assertNotIn('Gamma',html)
        self.assertIn('Werkstattmaterial',self.client.get('/invoices/new').text)
        self.assertEqual({r['Artikelnummer'] for r in self.csv_rows('/inventory/live/csv?kind=Werkstattmaterial&kind=service')[:-1]},{'A','W','S'})
        self.assertEqual([r['Artikelnummer'] for r in self.csv_rows('/inventory/live/csv?kind=Werkstattmaterial&sort1=category&sort2=sku')[:-1]],['W','A'])
        rid=self.snapshot(2026,['Werkstattmaterial','service']);rows=self.rows(rid)
        self.assertEqual(set(rows),{'A','W','S'});self.assertEqual(rows['A']['kind'],'Werkstattmaterial')
        self.assertIn('Werkstattmaterial',self.client.get(f'/inventory/{rid}').text)
        export=self.csv_rows(f'/inventory/{rid}/export/csv?kind=Werkstattmaterial&category=E');self.assertEqual(len(export),2);self.assertEqual(export[0]['Artikeltyp'],'Werkstattmaterial');self.assertEqual(export[-1]['Inventarwert'],'200.00')
        pdf=self.client.get(f'/inventory/{rid}/export/pdf?kind=Werkstattmaterial&category=E');txt=' '.join(x.extract_text() for x in PdfReader(io.BytesIO(pdf.content)).pages);self.assertIn('Alpha',txt);self.assertIn('Werkstattmaterial',txt);self.assertNotIn('Werkzeug',txt)
        new=self.snapshot(2027,previous=rid);self.assertEqual(set(self.rows(new)),{'A','W','S'})
        self.assertEqual(set(self.rows(self.snapshot(2028,['product'],previous=new))),{'B','C'})
        with closing(db_connect(self.app.state.db)) as c:
            self.assertEqual(tuple(c.execute("SELECT kind,stock,cost FROM items WHERE sku='A'").fetchone()),('Werkstattmaterial','2','100.00'))
    def test_inline_type_and_old_snapshot(self):
        old=self.snapshot(2026)
        data={'_csrf':self.token('/items/1/edit'),'id':'1','sku':'A','name':'Alpha','kind':'product','new_kind':'Werkzeuge','cost':'100','price':'200','stock':'2','track_stock':'1'}
        self.assertIn('Artikel gespeichert',self.client.post('/items/save',data=data).text)
        with closing(db_connect(self.app.state.db)) as c:
            self.assertEqual(c.execute("SELECT kind FROM items WHERE sku='A'").fetchone()[0],'Werkzeuge')
        self.assertEqual(self.rows(old)['A']['kind'],'product')
        self.assertIn('Werkzeuge',self.client.get('/inventory').text)
        self.assertEqual(set(self.rows(self.snapshot(2027,['__all__'],old))),{'A','B','C'})
    def test_type_isolation(self):
        self.add_type('Nur Firma Eins')
        with closing(db_connect(self.app.state.db)) as c,c:
            c.execute("INSERT INTO companies(name) VALUES('Firma zwei')");c.execute('UPDATE memberships SET company_id=2 WHERE company_id=1')
        self.assertNotIn('Nur Firma Eins',self.client.get('/item-catalog').text)
        self.assertEqual(self.client.get('/items?kind=Nur%20Firma%20Eins').status_code,400)
        r=self.client.post('/api/items/quick-create',data={'_csrf':self.token('/invoices/new'),'name':'Test','kind':'Nur Firma Eins'});self.assertEqual(r.status_code,422)
        self.assertEqual(self.client.get('/inventory/live/csv?kind=Nur%20Firma%20Eins').status_code,400)
