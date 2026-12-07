"""Regression checks for the shared application shell and private first run."""
import re
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import transaction

from app.version import VERSION

class InterfacePrivacyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app(Path(self.temp.name))
        self.client = TestClient(self.app)
        self.addCleanup(self.client.close)

    def token(self, path='/dashboard'):
        return re.search(r'name="_csrf" value="([a-f0-9]+)"', self.client.get(path).text).group(1)

    def setup_account(self):
        return self.client.post('/setup', data={'_csrf':self.token('/setup'), 'company_name':'Beispiel A',
            'full_name':'Testperson','email':'owner@example.invalid','password':'Test-only-password-123',
            'password2':'Test-only-password-123'}, follow_redirects=False)

    def test_first_install_has_no_customer_or_account_data(self):
        with transaction(self.app.state.db) as con:
            for table in ('users','companies','memberships','customers','items','invoices','payments','invoice_templates'):
                self.assertEqual(con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0],0,table)
        response = self.client.get('/')
        self.assertEqual(response.url.path,'/setup')
        self.assertNotIn('@example.invalid',response.text)
        for name in ('company_name','full_name','email','password','password2'):
            field = re.search(r'<input\b[^>]*name="'+name+r'"[^>]*>',response.text).group(0)
            self.assertNotIn('value=',field)
        self.assertEqual(self.client.get('/dashboard').url.path,'/login')

    def test_csrf_bad_unicode_rejected(self):
        self.token('/setup')
        response = self.client.post('/setup',data={'_csrf':'ä'*48}, follow_redirects=False)
        self.assertEqual(response.status_code,403)

    def test_old_company_form_never_writes_to_new_company(self):
        self.assertEqual(self.setup_account().status_code,303)
        token=self.token()
        self.client.post('/companies/new',data={'_csrf':token,'name':'Beispiel B'})
        self.client.post('/company/switch',data={'_csrf':self.token(),'company_id':'1'})
        old = self.client.get('/customers/new').text
        self.assertIn('name="_company_scope" value="1"', old)
        self.client.post('/company/switch',data={'_csrf':self.token(),'company_id':'2'})
        response=self.client.post('/customers/save',data={'_csrf':self.token(),'_company_scope':'1','name':'Nicht speichern'},follow_redirects=False)
        self.assertEqual(response.status_code,409)
        with transaction(self.app.state.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM customers').fetchone()[0],0)
        self.assertIn('name="_company_scope" value="2"',self.client.get('/customers/new').text)
        response=self.client.post('/customers/save',data={'_csrf':self.token(),'_company_scope':'2','name':'Testkunde'},follow_redirects=False)
        self.assertEqual(response.status_code,303)
        with transaction(self.app.state.db) as con:
            self.assertEqual(con.execute('SELECT company_id FROM customers').fetchone()[0],2)

    def test_private_responses_and_versioned_static_assets(self):
        self.setup_account()
        self.assertEqual(self.client.get('/dashboard').headers['cache-control'],'no-store')
        self.assertEqual(self.client.get(f'/static/interface.css?v={VERSION}').headers['cache-control'],'public, max-age=86400')
        html=self.client.get('/invoices/new').text
        self.assertIn('data-storage-scope=',html)
        self.assertNotIn('owner@example.invalid',self.client.get('/dashboard').text)
        self.assertIn(f'/static/interface.css?v={VERSION}',html)

    def test_browser_and_api_error_representations(self):
        self.setup_account()
        page=self.client.get('/nonexistent',headers={'Accept':'text/html'})
        self.assertEqual(page.status_code,404)
        self.assertIn('Nicht gefunden',page.text)
        self.assertTrue(page.headers['content-type'].startswith('text/html'))
        api=self.client.get('/api/nonexistent',headers={'Accept':'application/json'})
        self.assertEqual(api.status_code,404)
        self.assertIn('detail',api.json())

if __name__ == '__main__':
    unittest.main()
