import io,json,re,unittest
from html.parser import HTMLParser
from pypdf import PdfReader
from app.designer import default_layout,dumps_layout
from app.template_library import DEFAULTS
from tests.test_layout_selection_v2127 import LayoutSelectionTests

class FormFields(HTMLParser):
    def __init__(self):super().__init__();self.forms=[];self.ids=[];self.inputs={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='form':self.forms.append(a)
        if 'id' in a:self.ids.append(a['id'])
        if tag=='input' and 'name' in a:self.inputs[a['name']]=a.get('value','')

class UnifiedTests(LayoutSelectionTests):
    # inherited cases also exercise backward compatible endpoints.
    def fields(self,tid=None):
        html=self.client.get('/templates'+(f'?template_id={tid}' if tid else '')).text
        p=FormFields();p.feed(html)
        data={k:v for k,v in DEFAULTS.items() if not k.startswith('template_sender_') and k!='template_logo_path' and v!=0}
        data.update({k:p.inputs[k] for k in ('_csrf','company_id','template_id','source_revision','template_name')})
        data.update(template_sender_mode='inherit',designer_enabled='0',designer_layout='',save_as='0')
        return data
    def test_single_editor_and_old_link(self):
        for path in ('/templates','/templates/designer'):
            r=self.client.get(path);self.assertEqual(r.status_code,200);p=FormFields();p.feed(r.text)
            self.assertEqual(len(p.ids),len(set(p.ids)))
            self.assertEqual(len([f for f in p.forms if f.get('action')=='/templates/unified/save']),1)
            self.assertEqual(r.text.count('id="studio-save"'),1)
            self.assertEqual(r.text.count('name="template_logo_upload"'),1)
            for part in ('identity','design','free','texts','preview'):self.assertIn('panel-'+part,p.ids)
            self.assertIn("frame-src 'self' blob:",r.headers['content-security-policy'])
    def test_copy_edit_preview_and_default(self):
        base=self.fields(); orig=self.sql('SELECT * FROM invoice_templates WHERE active=1')[0]
        layout=default_layout();layout['blocks'].append({'id':'extra','kind':'text','x':15,'y':80,'w':75,'h':8,'text':'Gemeinsamer Editor'})
        data={**base,'template_name':'Kopie Nord','save_as':'1','template_title':'Werkstattrechnung','designer_enabled':'1','designer_layout':dumps_layout(layout),'template_sender_mode':'custom','template_sender_name':'Nord Werkstatt','template_sender_street':'Testweg','template_sender_zip':'6353','template_sender_city':'Weggis','template_sender_country':'CH','template_accent':'#0f766e','default_invoice_notes':'Gemeinsamer Text'}
        image={'template_logo_upload':('logo.png',self.image('blue'),'image/png')}
        r=self.client.post('/templates/unified/preview.pdf',data=data,files=image);pdf=self.pdf(r)
        self.assertIn('Gemeinsamer Editor',pdf.pages[0].extract_text());self.assertIn('Nord Werkstatt',pdf.pages[0].extract_text())
        self.assertEqual(self.sql('SELECT * FROM invoice_templates'),[orig]);self.assertFalse(list((self.root/'uploads').rglob('*.png')))
        r=self.client.post('/templates/unified/save',data=data,files=image);self.assertEqual(r.status_code,200,r.text);tid=r.json()['template_id']
        row=self.sql('SELECT * FROM invoice_templates WHERE id=?',(tid,))[0];payload=json.loads(row['payload']);self.assertEqual(row['active'],0);self.assertEqual(payload['template_accent'],'#0f766e');self.assertEqual(payload['default_invoice_notes'],'Gemeinsamer Text');self.assertIn('Gemeinsamer Editor',payload['designer_layout']);self.assertEqual(self.sql('SELECT * FROM invoice_templates WHERE active=1'),[orig]);self.assertEqual(self.client.get(f'/media/template-logo?template_id={tid}').status_code,200)
        # Editing an inactive template does not change the legal company or default.
        data.update(self.fields(tid));data.update(template_name='Nord neu',designer_enabled='1',designer_layout=dumps_layout(layout),template_sender_mode='custom',template_sender_name='Nord Werkstatt',template_sender_street='Testweg',template_sender_zip='6353',template_sender_city='Weggis',template_sender_country='CH',save_as='0')
        r=self.client.post('/templates/unified/save',data=data);self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(self.sql('SELECT name FROM invoice_templates WHERE active=1')[0]['name'],'Standard');self.assertEqual(self.sql('SELECT name FROM companies')[0]['name'],'Rechtliche Firma AG')
        # stale edit cannot overwrite the new revision
        self.assertEqual(self.client.post('/templates/unified/save',data=data).status_code,409)
        data.update(self.fields(tid));data.update(template_name='Nord neu',make_default='1',designer_enabled='1',designer_layout=dumps_layout(layout))
        self.assertEqual(self.client.post('/templates/unified/save',data=data).status_code,200)
        self.assertEqual(self.sql('SELECT id FROM invoice_templates WHERE active=1')[0]['id'],tid)
        self.assertIn('Nord neu',self.client.get('/invoices/new').text)
    def test_error_preserves_existing(self):
        data=self.fields();before=self.sql('SELECT * FROM invoice_templates')
        for override,status in [({'company_id':'999'},409),({'template_id':'999'},404),({'source_revision':'bad'},409),({'template_name':''},422),({'designer_layout':'{}'},422),({'_csrf':'bad'},403)]:
            r=self.client.post('/templates/unified/save',data={**data,**override});self.assertEqual(r.status_code,status,r.text);self.assertEqual(self.sql('SELECT * FROM invoice_templates'),before)

if __name__=='__main__':unittest.main()
