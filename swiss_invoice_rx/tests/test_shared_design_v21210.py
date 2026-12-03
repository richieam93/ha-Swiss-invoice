import io,json,unittest
from pypdf import PdfReader
from app.designer import default_layout,editor_layout,dumps_layout,parse_layout,_row_metrics,_row_height
from app.template_library import DEFAULTS
from app.billing import summarize,discount_details,cents
from app.pdf import make_pdf

class SharedDesignTests(unittest.TestCase):
    def test_old_blue_defaults_follow_shared_accent_custom_preserved(self):
        raw=default_layout(); raw['blocks'][9]['color']='#7c3aed'
        opts={**DEFAULTS,'template_accent':'#0f766e','template_title_size':30,'template_body_size':10,'designer_layout':dumps_layout(raw)}
        layout=editor_layout(opts);b={v['kind']:v for v in layout['blocks']}
        self.assertEqual(b['title']['color'],'#0f766e');self.assertEqual(b['title']['size'],30)
        self.assertEqual(b['table']['color'],'#0f766e');self.assertEqual(b['table']['size'],10)
        self.assertEqual(b['totals']['color'],'#7c3aed');self.assertFalse(b['totals']['accent_linked'])
        self.assertEqual(editor_layout({**opts,'template_accent':'#b45309','designer_layout':dumps_layout(layout)})['blocks'][3]['color'],'#b45309')
        self.assertEqual(raw['blocks'][3]['color'],'#2563eb')
    def test_explicit_colour_override_and_validation(self):
        raw=default_layout();raw['blocks'][3].update(color='#2563eb',accent_linked=False)
        layout=editor_layout({**DEFAULTS,'template_accent':'#0f766e'},raw)
        self.assertEqual(layout['blocks'][3]['color'],'#2563eb');self.assertFalse(layout['blocks'][3]['accent_linked'])
        raw['blocks'][3]['accent_linked']='no'
        with self.assertRaises(ValueError):parse_layout(raw)
        raw=default_layout();raw['blocks'][3]['size']=float('inf')
        with self.assertRaises(ValueError):parse_layout(raw)
    def test_density_affects_pdf_row_height(self):
        table=next(b for b in default_layout()['blocks'] if b['kind']=='table')
        line={'description':'Neutrale Position','discount':'0','tax_mode':'exempt'}
        compact=_row_metrics(table,line,{'template_density':'compact','tax_registered':1})
        spacious=_row_metrics(table,line,{'template_density':'spacious','tax_registered':1})
        self.assertLess(_row_height(*compact),_row_height(*spacious));self.assertIn('MWST befreit',spacious[-1])
    def test_long_descriptions_and_notes_in_both_pdf_modes(self):
        description='\n'.join('Position Abschnitt %02d'%i for i in range(43))+'\nENDE DER POSITION'
        notes='\n'.join('Hinweis %02d'%i for i in range(45))+'\nENDE DER NOTIZ'
        calc=summarize([{'description':description,'qty':'1','unit':'Stk.','price':'123.45','tax_rate':'0','tax_mode':'exempt'}])
        inv={'kind':'invoice','number':'TEST-01','invoice_date':'2026-01-01','due_date':'2026-01-31','currency':'CHF','notes':notes,**{k:v for k,v in calc.items() if k!='lines'}};inv['tax_breakdown']=json.dumps(inv['tax_breakdown'])
        base={**DEFAULTS,'name':'Musterfirma AG','street':'Testweg','zip':'3000','city':'Bern','country':'CH','tax_registered':1,'template_accent':'#0f766e'}
        for free in (0,1):
            co={**base,'designer_enabled':free,'designer_layout':dumps_layout(editor_layout(base))}
            pdf,_=make_pdf(inv,co,{'name':'Musterkunde AG'},calc['lines'],preview=True)
            reader=PdfReader(io.BytesIO(pdf));text='\n'.join(page.extract_text() for page in reader.pages)
            for token in ('ENDE DER POSITION','ENDE DER NOTIZ','MWST befreit','TOTAL'):self.assertIn(token,text)
            self.assertGreater(len(reader.pages),1)
            # PDF content commands contain the shared petrol RGB values.
            self.assertIn(b'.058824 .462745 .431373',reader.pages[0].get_contents().get_data())
    def test_calculation_uses_displayed_unit_price(self):
        result=summarize([{'description':'Test','qty':'3','price':'1.005','tax_rate':'0'}])
        self.assertEqual(result['lines'][0]['price'],'1.01');self.assertEqual(result['total'],'3.03')
        self.assertEqual(discount_details(result['lines'])['after_positions'],'3.03')
        with self.assertRaises(ValueError):cents('1e100')

if __name__=='__main__':unittest.main()
