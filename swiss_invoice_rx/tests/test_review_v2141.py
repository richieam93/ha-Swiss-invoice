"""Regression tests for concrete defects discovered in the second source review."""
import io
import re
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from starlette.datastructures import UploadFile

from app.bank import parse_camt
from app.db import initialize, transaction
from app.imports import read_csv
from app.main import create_app
from app.qr import build_payload
from backup_cli import make_backup
from restore_backup import restore
from tests.test_bank import camt_xml
from tests.test_qr import COMPANY, CUSTOMER


class ParserTests(unittest.TestCase):
    def test_camt_utf16_legitimate_and_dtd_rejected(self):
        plain=camt_xml().decode().replace('UTF-8','UTF-16')
        self.assertEqual(parse_camt(plain.encode('utf-16'))[0]['amount'],'100.00')
        dangerous=plain.replace('?>','?><!DOCTYPE Document [<!ENTITY value "bad">]>',1)
        with self.assertRaisesRegex(ValueError,'XML-Entities'):
            parse_camt(dangerous.encode('utf-16'))

    def test_qr_address_control_characters_and_rounding(self):
        for text in ('Bern\nZuerich','Bern\rZuerich','Bern\x00Zuerich'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError,'Steuerzeichen'):
                build_payload({**COMPANY,'city':text},CUSTOMER,'1.00')
        with self.assertRaises(ValueError):
            build_payload(COMPANY,CUSTOMER,'0.001')
        payload=build_payload(COMPANY,CUSTOMER,'1.005')['payload']
        self.assertEqual(payload.split('\r\n')[18],'1.01')

    def test_malformed_csv_controlled_error(self):
        for raw in (b'name;email\n\x81;test\n',b'name;email\n"unterminated;test\n',b'name\n'+b'x'*150000):
            with self.subTest(size=len(raw)), self.assertRaises(ValueError):
                read_csv(UploadFile(file=io.BytesIO(raw),filename='test.csv'))


class BackupReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'storage';self.root.mkdir()
        initialize(self.root/'rechnung.sqlite3')
        (self.root/'uploads').mkdir(); (self.root/'archive').mkdir()
        (self.root/'uploads'/'test.jpg').write_bytes(b'upload')
        (self.root/'archive'/'test.pdf').write_bytes(b'archive')

    def test_backup_unique_and_complete(self):
        first,second=make_backup(self.root),make_backup(self.root)
        self.assertNotEqual(first,second)
        for archive in (first,second):
            with zipfile.ZipFile(archive) as z:
                self.assertIsNone(z.testzip())
                self.assertIn('archive/test.pdf',z.namelist())
        self.assertFalse(any((self.root/'backups').glob('.snapshot-*')))

    def test_restore_rollback_keeps_untouched_originals(self):
        archive=make_backup(self.root)
        original_rename=Path.rename
        def fail_upload(path,target):
            if path==self.root/'uploads':
                raise OSError('simulated rename failure')
            return original_rename(path,target)
        with patch('restore_backup.socket.create_connection',side_effect=ConnectionRefusedError), patch.object(Path,'rename',fail_upload):
            with self.assertRaisesRegex(OSError,'simulated'):
                restore(self.root,archive)
        self.assertEqual((self.root/'uploads'/'test.jpg').read_bytes(),b'upload')
        self.assertEqual((self.root/'archive'/'test.pdf').read_bytes(),b'archive')
        self.assertTrue((self.root/'rechnung.sqlite3').is_file())

    def test_restore_rollback_during_install(self):
        archive=make_backup(self.root)
        (self.root/'uploads'/'test.jpg').write_bytes(b'new upload')
        original_rename=Path.rename
        def fail_install(path,target):
            if path.name=='uploads' and path.parent.name.startswith('helvetic_restore_'):
                raise OSError('simulated install failure')
            return original_rename(path,target)
        with patch('restore_backup.socket.create_connection',side_effect=ConnectionRefusedError), patch.object(Path,'rename',fail_install):
            with self.assertRaisesRegex(OSError,'simulated'):
                restore(self.root,archive)
        self.assertEqual((self.root/'uploads'/'test.jpg').read_bytes(),b'new upload')
        self.assertEqual((self.root/'archive'/'test.pdf').read_bytes(),b'archive')
        self.assertTrue((self.root/'rechnung.sqlite3').is_file())

    def test_restore_rejects_duplicate_normalized_paths(self):
        archive=make_backup(self.root)
        with zipfile.ZipFile(archive,'a') as z:
            z.writestr('uploads/./test.jpg',b'ambiguous')
        with patch('restore_backup.socket.create_connection',side_effect=ConnectionRefusedError):
            with self.assertRaisesRegex(ValueError,'Unzulaessige Datei'):
                restore(self.root,archive)
        self.assertEqual((self.root/'uploads'/'test.jpg').read_bytes(),b'upload')


class WebReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.app=create_app(self.temp.name)
        self.client=TestClient(self.app);self.addCleanup(self.client.close)
        token=self.token('/setup')
        res=self.client.post('/setup',data={'_csrf':token,'company_name':'Review AG',
            'full_name':'Admin','email':'review@example.invalid','password':'StrongPassword123!',
            'password2':'StrongPassword123!'})
        self.assertEqual(res.status_code,200)
        self.csrf=self.token('/dashboard')
        with transaction(self.app.state.db,True) as con:
            con.execute("INSERT INTO customers(company_id,number,name) VALUES(1,'K00001','Kundenkonto')")

    def token(self,url):
        return re.search(r'name="_csrf" value="([a-f0-9]+)"',self.client.get(url).text).group(1)

    def test_invalid_form_ids_no_server_error(self):
        for url in ('/customers/save','/items/save','/invoices/save','/invoices/preview.pdf','/api/invoices/autosave','/item-catalog/supplier'):
            for value in ('not-a-number','9223372036854775808','-1'):
                with self.subTest(url=url,value=value):
                    response=self.client.post(url,data={'_csrf':self.csrf,'id':value,'kind':'invoice'})
                    self.assertEqual(response.status_code,422)

    def test_customer_all_invoices_balance_and_history_pages(self):
        with transaction(self.app.state.db,True) as con:
            con.executemany("""INSERT INTO invoices(company_id,kind,number,customer_id,invoice_date,due_date,status,currency,total,paid_total)
                VALUES(1,'invoice',?,1,'2026-01-01','2026-02-01','sent','CHF','100.00','0.00')""",[(f'INV-{i:03}',) for i in range(205)])
            con.executemany("""INSERT INTO payments(company_id,invoice_id,paid_at,amount,reversed_at) VALUES(1,205,'2026-01-01','1.00',?)""",[('',)]*100+[('2026-01-02',)])
            con.execute("UPDATE invoices SET paid_total='100.00' WHERE id=205")
        one=self.client.get('/customers/1');last=self.client.get('/customers/1?page=9&payment_page=5')
        self.assertEqual(one.status_code,200);self.assertEqual(last.status_code,200)
        for result in (one,last):
            self.assertIn("20&#39;400.00",result.text.replace("20'400.00","20&#39;400.00"))
            self.assertIn('205 Belege',result.text); self.assertIn('101 Buchungen',result.text)
        self.assertIn('INV-204',one.text);self.assertNotIn('INV-000',one.text)
        self.assertIn('INV-000',last.text);self.assertIn('Storniert',one.text)

    def test_150_positions_multipart_autosave(self):
        fields=[('_csrf',self.csrf),('kind','invoice'),('customer_id','1'),('invoice_date','2026-01-01'),('due_date','2026-02-01'),('currency','CHF')]
        for idx in range(150):
            fields.extend((key+'[]',val) for key,val in {'description':f'Position {idx}','qty':'1','unit':'Stk.','price':'1.00','tax_rate':'0','tax_mode':'taxable','discount':'0','item_id':'','free_text':'','sku':''}.items())
        response=self.client.post('/api/invoices/autosave',files=[(key,(None,val)) for key,val in fields])
        self.assertEqual(response.status_code,200,response.text)
        with transaction(self.app.state.db) as con:
            self.assertEqual(con.execute('SELECT COUNT(*) FROM invoice_lines').fetchone()[0],150)
            self.assertEqual(con.execute('SELECT total FROM invoices').fetchone()[0],'150.00')
