"""Company-local article metadata and supplier relationships."""
from decimal import Decimal

ITEM_META=('unit','lagerort','product_group','barcode','manufacturer','internal_note')

def text(value):
    if value is None: return ''
    if isinstance(value,float) and value.is_integer(): return str(int(value))
    return str(value).strip()

def remember(con,cid,kind,name):
    if name:
        con.execute('INSERT OR IGNORE INTO item_catalog(company_id,kind,name) VALUES(?,?,?)',(cid,kind,name))

def choices(con,cid):
    return {kind:[r[0] for r in con.execute('SELECT name FROM item_catalog WHERE company_id=? AND kind=? ORDER BY name COLLATE NOCASE',(cid,kind))] for kind in ('unit','lagerort')}

def supplier_rows(con,cid):
    return [dict(r) for r in con.execute('SELECT * FROM suppliers WHERE company_id=? ORDER BY name COLLATE NOCASE,id',(cid,))]

def links(con,cid,iid):
    return [dict(r) for r in con.execute('SELECT l.*,s.name,s.number FROM item_suppliers l JOIN suppliers s ON s.id=l.supplier_id AND s.company_id=l.company_id WHERE l.company_id=? AND l.item_id=? ORDER BY l.is_primary DESC,s.name',(cid,iid))]

def upsert_import_supplier(con,cid,info):
    number=info['number']; name=info['name']
    if not number or not name: return None
    con.execute('INSERT OR IGNORE INTO suppliers(company_id,number,name,contact,email,phone,street,building,zip,city,country) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,number,name,*(info.get(k,'') for k in ('contact','email','phone','street','building','zip','city','country'))))
    return con.execute('SELECT id FROM suppliers WHERE company_id=? AND number=?',(cid,number)).fetchone()[0]

def add_import_links(con,cid,iid,entries):
    for entry in entries:
        sid=upsert_import_supplier(con,cid,entry['supplier'])
        if sid is not None:
            con.execute('INSERT OR IGNORE INTO item_suppliers(company_id,item_id,supplier_id,supplier_sku,is_primary,cost) VALUES(?,?,?,?,?,?)',(cid,iid,sid,entry['supplier_sku'],entry['is_primary'],entry['cost']))

def import_metadata(z, rows):
    import json
    def load(name):
        if name not in z.namelist(): return []
        if z.namelist().count(name)!=1 or z.getinfo(name).file_size>4_000_000: raise ValueError('Originaltabelle ungueltig oder zu gross')
        with z.open(name) as f: raw=f.read(4_000_001)
        data=json.loads(raw)
        if not isinstance(data,list) or len(data)>10000 or any(not isinstance(x,dict) for x in data): raise ValueError('Originaltabelle ungueltig')
        return data
    originals={text(r.get('ARTIKELNR')):r for r in load('Original_Lager_LAGE0000.json')}
    units={text(r.get('NR')):text(r.get('EINHEIT')) for r in load('Original_Lager_EINH0000.json')}
    locs={text(r.get('NR')):text(r.get('LAGEORT')) for r in load('Original_Lager_LAGERORT.json')}
    addresses={text(r.get('KUNUMMER')):r for r in load('Original_Data_DADR0000.json')}
    all_links={}
    for r in load('Original_Lager_LIEF0000.json'): all_links.setdefault(text(r.get('ARTIKELNR')),[]).append(r)
    for _,v in rows:
        src=originals.get(v['sku'])
        if src is None:
            # Legacy CSV-only bundles: do not expose known internal labels on documents.
            labels={'Einheit':'unit','Lagerort':'lagerort','Barcode':'barcode','Produktgruppe':'product_group'}
            internal={'Lieferant','Lieferanten-Nr.','Bestellnummer','Rabattstaffel','Alter MWST-Code'}
            meta={}; public=[]
            for line in v.get('description','').splitlines():
                label,sep,val=line.partition(':')
                if sep and label in labels: meta[labels[label]]=val.strip()[:20 if label=='Einheit' else 120]
                elif sep and label in internal: continue
                else: public.append(line)
            if meta or len(public)!=len(v.get('description','').splitlines()):
                v['_meta']=meta; v['_description']='\n'.join(public)
            continue
        v['_meta']={'unit':(text(src.get('EINHEIT')) or units.get(text(src.get('EINH_NR')),''))[:20],
                    'lagerort':(text(src.get('LAGERORT')) or locs.get(text(src.get('LAGORT_NR')),''))[:120],
                    'product_group':text(src.get('PRODGRUPPE'))[:120], 'barcode':text(src.get('BARCODE'))[:120], 'manufacturer':'', 'internal_note':text(src.get('MEMO'))[:2000]}
        # Never put internal metadata or historical taxes into customer-facing text.
        v['_description']='\n'.join(text(src.get(k)) for k in ('BEZ2','BEZ3') if text(src.get(k)))[:2000]
        v['_catalog']={'unit':list(filter(None,units.values())),'lagerort':list(filter(None,locs.values()))}
        entries={}
        for r in [*all_links.get(v['sku'],[]),src]:
            number=text(r.get('LIEFERANT_NR'))
            if not number or number=='0': continue
            a=addresses.get(number,{})
            name=text(a.get('NAME')) or text(r.get('LIEFERANT'))
            if not name: continue
            info={'number':number,'name':name,'contact':' '.join(filter(None,[text(a.get('KVORNAME')),text(a.get('KNAME'))])), 'email':text(a.get('EMAIL')),'phone':text(a.get('TEL')),'street':text(a.get('STRASSE')),'building':'','zip':text(a.get('PLZ')),'city':text(a.get('ORT')),'country':{'D':'DE','F':'FR','FL':'LI'}.get(text(a.get('LAND')),text(a.get('LAND'))) or 'CH'}
            if number not in entries:
                entries[number]={'supplier':info,'supplier_sku':text(r.get('BESTNRLIEF'))[:120], 'is_primary':int(bool(r.get('HAUPTLIEFERANT')) or number==text(src.get('LIEFERANT_NR'))),'cost':text(r.get('EINKAUF'))}
        # Only one preferred supplier; prefer the number on the article master.
        preferred=text(src.get('LIEFERANT_NR'))
        primary=preferred if preferred in entries else next((k for k,x in entries.items() if x['is_primary']),None)
        for k,x in entries.items(): x['is_primary']=int(k==primary)
        v['_suppliers']=list(entries.values())


BUILTIN_TYPES={'product':'Produkt','service':'Dienstleistung'}

def type_label(kind):
    return BUILTIN_TYPES.get(kind,kind)

def types(con,cid):
    # Include any legacy type already assigned in this company.
    names=[r[0] for r in con.execute("SELECT name FROM item_types WHERE company_id=? UNION SELECT kind FROM items WHERE company_id=? ORDER BY 1 COLLATE NOCASE",(cid,cid))]
    return {**BUILTIN_TYPES,**{n:n for n in names if n and n not in BUILTIN_TYPES}}

def add_type(con,cid,name):
    name=str(name).strip()
    reserved={'__default__','__all__','produkte','dienstleistungen'}
    if not name or len(name)>80 or any(ord(c)<32 or ord(c)==127 for c in name) or name.casefold() in reserved:
        raise ValueError('Artikeltyp: 1 bis 80 Zeichen, keine reservierten Namen.')
    if any(name.casefold() in (k.casefold(),v.casefold()) for k,v in types(con,cid).items()):
        raise ValueError('Dieser Artikeltyp ist bereits vorhanden.')
    con.execute('INSERT INTO item_types(company_id,name) VALUES(?,?)',(cid,name))
    return name

def validate_type(con,cid,kind):
    if kind not in types(con,cid): raise ValueError('Unbekannter Artikeltyp. Bitte zuerst in den Stammdaten erstellen.')
    return kind


def delete_type(con,cid,name,replacement='',expected_count=None):
    available=types(con,cid)
    if name in BUILTIN_TYPES or name not in available:
        raise ValueError('Feste oder unbekannte Artikeltypen können nicht gelöscht werden.')
    count=con.execute('SELECT COUNT(*) FROM items WHERE company_id=? AND kind=?',(cid,name)).fetchone()[0]
    if expected_count is not None and count!=expected_count:
        raise ValueError('Artikelzuordnungen wurden verändert. Bitte Seite neu laden.')
    if count:
        if replacement==name or replacement not in available:
            raise ValueError('Bitte zuerst einen Ersatztyp für die zugeordneten Artikel auswählen.')
        con.execute('UPDATE items SET kind=? WHERE company_id=? AND kind=?',(replacement,cid,name))
    con.execute('DELETE FROM item_types WHERE company_id=? AND name=?',(cid,name))
    return count
