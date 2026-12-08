"""Regression tests for central administration, role revocation and password recovery."""
import re
import tempfile
import unittest
from fastapi.testclient import TestClient
from app.main import create_app
from app.db import transaction, initialize
from app.billing import check_password

ROOT='RootPassword12345!'
OWNER='OwnBusinessPassword6789!'
RESET='ResetPassword12345!'
STAFF='StaffPassword12345!'

class CentralAdministrationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.app=create_app(tmp.name);self.db=self.app.state.db
        self.root=self.client();self.owner=self.client();self.staff=self.client()
        self.assertEqual(self.post(self.root,'/setup','/setup',company_name='Erstes Geschäft',email='root@example.invalid',full_name='Hauptadmin',password=ROOT,password2=ROOT).headers['location'],'/settings')
        self.assertEqual(self.post(self.root,'/team','/team',email='owner@example.invalid',full_name='Eigener Inhaber',password=STAFF,create_own_company='1').status_code,303)
        self.assertEqual(self.login(self.owner,'owner@example.invalid',STAFF).headers['location'],'/onboarding')
        self.assertEqual(self.post(self.owner,'/onboarding','/onboarding',business_type='sole',name='Unabhängiges Geschäft',street='Teststrasse',building='1',zip='8000',city='Zürich',country='CH',email='owner@example.invalid',currency='CHF',default_due_days='30',password_new=OWNER,password_confirm=OWNER).headers['location'],'/dashboard')
        self.assertEqual(self.post(self.root,'/team','/team',company_id='1',role='viewer',email='staff@example.invalid',full_name='Mitarbeiter',password=STAFF).status_code,303)
        self.assertEqual(self.login(self.staff,'staff@example.invalid',STAFF).headers['location'],'/dashboard')
        with transaction(self.db,True) as con:
            con.execute("INSERT INTO customers(company_id,number,name) VALUES(1,'K1','Kunde Stammgeschäft')")
            con.execute("INSERT INTO customers(company_id,number,name) VALUES(2,'K2','Kunde Privatgeschäft')")

    def client(self):
        c=TestClient(self.app,follow_redirects=False);self.addCleanup(c.close);return c
    def csrf(self,c,path):
        r=c.get(path);self.assertEqual(r.status_code,200,(path,r.status_code))
        return re.search(r'name="_csrf"[^>]*value="([a-f0-9]+)"',r.text).group(1)
    def post(self,c,path,source,**data):
        return c.post(path,data={'_csrf':self.csrf(c,source),**data})
    def login(self,c,email,password):
        return self.post(c,'/login','/login',email=email,password=password)
    def set_global(self,uid,role,reset=False):
        return self.post(self.root,f'/admin-center/users/{uid}/global','/admin-center',global_company_role=role,can_reset_passwords='1' if reset else '0',admin_password=ROOT)
    def set_access(self,uid,cid,role):
        return self.post(self.root,f'/admin-center/users/{uid}/access','/admin-center',company_id=str(cid),role=role)
    def switch(self,c,cid):
        return self.post(c,'/company/switch','/dashboard',company_id=str(cid))
    def reset(self,c,uid,admin_password,new=RESET):
        return self.post(c,f'/admin-center/users/{uid}/password','/dashboard',admin_password=admin_password,password_new=new,password_confirm=new)

    def test_independent_company_can_be_opened_without_owner_login(self):
        self.assertIn('Unabhängiges Geschäft',self.root.get('/admin-center').text)
        self.assertNotIn('Unabhängiges Geschäft',self.root.get('/dashboard').text)
        self.assertEqual(self.switch(self.root,2).status_code,403)
        self.assertEqual(self.post(self.root,'/admin-center/businesses/2/open','/admin-center',grant_admin='1').headers['location'],'/dashboard')
        self.assertIn('Kunde Privatgeschäft',self.root.get('/customers').text)
        self.assertNotIn('Kunde Stammgeschäft',self.root.get('/customers').text)
        self.assertEqual(self.post(self.root,'/customers/save','/customers',name='Adminänderung').status_code,303)
        self.assertIn('Adminänderung',self.owner.get('/customers').text)
        with transaction(self.db) as con:
            self.assertEqual(con.execute('SELECT company_id FROM customers WHERE name=?',('Adminänderung',)).fetchone()[0],2)
            self.assertEqual(con.execute('SELECT restricted_company_id FROM users WHERE id=2').fetchone()[0],2)
        self.assertIn('Geschäft zentral geöffnet',self.root.get('/admin-center?tab=log').text)
        self.assertEqual(self.set_access(1,2,'').status_code,303)
        self.assertEqual(self.switch(self.root,2).status_code,403)
        self.assertIn('Kunde Privatgeschäft',self.owner.get('/customers').text)

    def test_global_access_future_companies_and_revocation(self):
        self.assertEqual(self.set_global(1,'admin').status_code,303)
        self.assertEqual(self.switch(self.root,2).status_code,303)
        self.assertEqual(self.set_global(3,'viewer').status_code,303)
        self.assertEqual(self.switch(self.staff,2).status_code,303)
        self.assertIn('Kunde Privatgeschäft',self.staff.get('/customers').text)
        self.assertEqual(self.post(self.staff,'/customers/save','/customers',name='Verboten').status_code,403)
        self.assertEqual(self.staff.get('/admin-center').status_code,403)
        self.assertEqual(self.post(self.root,'/companies/new','/admin-center',name='Neues Geschäft').status_code,303)
        self.assertEqual(self.switch(self.staff,3).status_code,303)
        old_token=self.csrf(self.staff,'/dashboard')
        self.assertEqual(self.set_global(3,'').status_code,303)
        stale=self.staff.post('/customers/save',data={'_csrf':old_token,'_company_scope':'3','name':'Verboten'})
        self.assertIn(stale.status_code,(403,409))
        self.assertEqual(self.switch(self.staff,2).status_code,403)
        self.assertIn('Kunde Stammgeschäft',self.staff.get('/customers').text)
        with transaction(self.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM memberships WHERE user_id=3').fetchone()[0],1)

    def test_individual_roles(self):
        self.assertEqual(self.set_access(3,2,'editor').status_code,303)
        self.assertEqual(self.switch(self.staff,2).status_code,303)
        self.assertEqual(self.post(self.staff,'/customers/save','/customers',name='Zugewiesener Kunde').status_code,303)
        self.assertEqual(self.staff.get('/settings').status_code,403)
        self.assertEqual(self.set_access(3,2,'admin').status_code,303)
        self.assertEqual(self.staff.get('/settings').status_code,200)
        self.assertEqual(self.staff.get('/admin-center').status_code,403)
        self.assertEqual(self.set_access(3,2,'').status_code,303)
        self.assertEqual(self.switch(self.staff,2).status_code,403)

    def test_password_recovery_preserves_business_and_invalidates_sessions(self):
        with transaction(self.db,True) as con:
            con.execute("UPDATE users SET failed_logins=8,locked_until='2099-01-01' WHERE id=2")
            old_nonce=con.execute('SELECT session_nonce FROM users WHERE id=2').fetchone()[0]
        page=self.root.get('/admin-center?tab=users&uid=2').text
        self.assertIn('Passwort zurücksetzen',page);self.assertNotIn(OWNER,page)
        self.assertEqual(self.reset(self.root,2,'falsch').status_code,403)
        self.assertEqual(self.reset(self.root,2,ROOT).status_code,303)
        self.assertEqual(self.owner.get('/dashboard').headers['location'],'/login')
        self.assertEqual(self.login(self.owner,'owner@example.invalid',OWNER).headers['location'],'/login')
        self.assertEqual(self.login(self.owner,'owner@example.invalid',RESET).headers['location'],'/dashboard')
        self.assertIn('Kunde Privatgeschäft',self.owner.get('/customers').text)
        self.assertNotIn('Kunde Stammgeschäft',self.owner.get('/customers').text)
        with transaction(self.db) as con:
            row=con.execute('SELECT * FROM users WHERE id=2').fetchone()
            self.assertTrue(check_password(RESET,row['password_hash']))
            self.assertNotEqual(old_nonce,row['session_nonce']);self.assertEqual(row['locked_until'],'')
            self.assertEqual(row['restricted_company_id'],2)
        logs=self.root.get('/admin-center?tab=log').text
        self.assertIn('Benutzerpasswort zurückgesetzt',logs);self.assertNotIn(RESET,logs)

    def test_delegated_reset_and_no_privilege_escalation(self):
        self.assertEqual(self.set_global(3,'admin').status_code,303)
        self.assertEqual(self.staff.get('/admin-center').status_code,200)
        self.assertNotIn('<h2>Benutzerkonten</h2>',self.staff.get('/admin-center?tab=users').text)
        self.assertEqual(self.reset(self.staff,2,STAFF).status_code,403)
        self.assertEqual(self.set_global(3,'admin',True).status_code,303)
        self.assertIn('Eigener Inhaber',self.staff.get('/admin-center?tab=users').text)
        self.assertNotIn('root@example.invalid',self.staff.get('/admin-center?tab=users').text)
        self.assertEqual(self.reset(self.staff,1,STAFF).status_code,403)
        self.assertEqual(self.reset(self.staff,3,STAFF).status_code,403)
        self.assertEqual(self.post(self.staff,'/admin-center/users/2/global','/admin-center',global_company_role='admin',admin_password=STAFF).status_code,403)
        self.assertEqual(self.post(self.staff,'/admin-center/users/2/access','/admin-center',company_id='1',role='admin').status_code,403)
        self.assertEqual(self.post(self.staff,'/team','/team',company_id='2',email='staff@example.invalid',role='admin').status_code,403)
        self.assertEqual(self.reset(self.staff,2,STAFF).status_code,303)
        self.assertEqual(self.set_global(2,'editor').status_code,303)
        self.assertEqual(self.reset(self.staff,2,STAFF).status_code,403)

    def test_local_admin_protection_and_csrf(self):
        self.assertEqual(self.owner.get('/admin-center').status_code,403)
        self.assertEqual(self.post(self.owner,'/admin-center/businesses/1/open','/dashboard',grant_admin='1').status_code,403)
        self.assertEqual(self.reset(self.owner,3,OWNER).status_code,403)
        self.assertEqual(self.set_access(3,2,'viewer').status_code,303)
        self.assertEqual(self.set_global(3,'admin').status_code,303)
        for endpoint,data in [('/team/3/role',{'role':'editor'}),('/team/3/remove',{}),('/team/3/own-business',{})]:
            self.assertEqual(self.post(self.owner,endpoint,'/team',**data).status_code,403)
        self.assertEqual(self.post(self.owner,'/team','/team',company_id='2',role='editor',email='staff@example.invalid').status_code,403)
        self.assertEqual(self.post(self.root,'/admin-center/users/3/global','/admin-center',global_company_role='viewer',can_reset_passwords='1',admin_password=ROOT).status_code,400)
        self.assertEqual(self.root.post('/admin-center/users/3/global',data={'global_company_role':'admin','admin_password':ROOT}).status_code,403)

    def test_last_admin_archived_business_and_migration(self):
        self.assertEqual(self.set_access(2,2,'viewer').status_code,409)
        self.assertEqual(self.set_global(1,'admin').status_code,303)
        self.assertEqual(self.post(self.root,'/companies/2/manage','/companies/manage',action='archive',confirm_name='Unabhängiges Geschäft').status_code,303)
        self.assertEqual(self.switch(self.root,2).status_code,403)
        self.assertIn('Archiviert',self.root.get('/admin-center').text)
        self.assertEqual(self.set_access(3,2,'admin').status_code,409)
        self.assertEqual(self.post(self.root,'/companies/2/manage','/companies/manage',action='restore').status_code,303)
        self.assertEqual(self.switch(self.root,2).status_code,303)
        initialize(self.db)
        with transaction(self.db) as con:
            self.assertEqual(con.execute('PRAGMA user_version').fetchone()[0],18)
            self.assertEqual(con.execute('SELECT global_company_role FROM users WHERE id=1').fetchone()[0],'admin')
            self.assertEqual(con.execute('SELECT COUNT(*) FROM customers').fetchone()[0],2)

    def test_pending_reset_and_no_access_before_onboarding(self):
        self.assertEqual(self.post(self.root,'/team','/team',email='pending@example.invalid',full_name='Offene Einladung',password=STAFF,create_own_company='1').status_code,303)
        self.assertEqual(self.set_global(4,'admin').status_code,409)
        self.assertEqual(self.reset(self.root,4,ROOT).status_code,303)
        pending=self.client()
        self.assertEqual(self.login(pending,'pending@example.invalid',RESET).headers['location'],'/onboarding')
        self.assertEqual(pending.get('/admin-center').headers['location'],'/onboarding')
