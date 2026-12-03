"""Import the converted WinOffice migration bundle, never execute or extract ZIP members."""
import io
import json
import re
import zipfile
from decimal import Decimal
from starlette.datastructures import UploadFile
from .imports import read_csv, CUSTOMER_FIELDS, ITEM_FIELDS, MAX_CSV_BYTES
from .billing import dec, num
from . import catalog

MAX_ZIP = 10_000_000
TAX_GROUPS = {'exempt': 'Alter Code 85 / steuerfrei', 'historical': 'Alter Satz 6.5 %', 'unknown': 'Unbekannter alter Code'}
TAX_CHOICES = {'8.1': ('taxable','8.1'), '2.6': ('taxable','2.6'), '3.8': ('taxable','3.8'),
               'zero': ('taxable','0'), 'exempt': ('exempt','0'), 'excluded': ('excluded','0')}


def read_bundle(raw, customers=True, items=True):
    if not raw or len(raw)>MAX_ZIP:
        raise ValueError('Migrations-ZIP fehlt oder ist groesser als 10 MB.')
    result={}
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for kind, prefix, enabled in [('customers','01_Kunden_',customers),('items','03_Artikel_',items)]:
                if not enabled: continue
                matches=[i for i in z.infolist() if re.fullmatch(prefix+r'\d+_'+('Import' if kind=='customers' else 'Alle_Originalwerte')+r'\.csv',i.filename)]
                if len(matches)!=1:
                    raise ValueError('Erwartete konvertierte CSV fehlt oder ist mehrfach vorhanden. Bitte WinOffice_Datenmigration.zip verwenden (nicht die rohe MDB-ZIP).')
                info=matches[0]
                if info.file_size>MAX_CSV_BYTES or info.flag_bits&1:
                    raise ValueError('CSV zu gross oder verschluesselt.')
                with z.open(info) as f:
                    data=f.read(MAX_CSV_BYTES+1)
                rows=read_csv(UploadFile(file=io.BytesIO(data),filename=info.filename))
                required=set(CUSTOMER_FIELDS)|{'number'} if kind=='customers' else set(ITEM_FIELDS)|{'reorder_point'}
                if not required.issubset(rows[0][1]): raise ValueError('Spalten im Migrationspaket fehlen.')
                if kind=='items': catalog.import_metadata(z,rows)
                result[kind]=rows
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, OSError) as exc:
        raise ValueError('ZIP ungueltig oder nicht lesbar.') from exc
    if not result: raise ValueError('Mindestens einen Datenbereich waehlen.')
    return result


def tax_group(v):
    if v['tax_mode']=='exempt' and v['tax_rate']=='0': return 'exempt'
    if v['tax_rate']=='6.5': return 'historical'
    return 'unknown'


def prepare(con, company, bundle, options):
    """Validate the entire batch and generate a deterministic, insert-only plan."""
    cid=company['id']; plan=[]; stats={}; tax_counts={k:0 for k in TAX_GROUPS}; negatives=0; rounding=0; missing_days=0; untracked=0
    for kind, rows in bundle.items():
        ident='number' if kind=='customers' else 'sku'
        existing={r[0].casefold() for r in con.execute(f'SELECT {ident} FROM {kind} WHERE company_id=?',(cid,))}
        seen=set(); stats[kind]={'new':0,'skip':0,'enrich':0,'total':len(rows)}
        for line,v in rows:
            try:
                key=v[ident]; name=v['name']
                if not key or len(key)>100 or not name or len(name)>200: raise ValueError('Nummer oder Name fehlt / ist zu lang')
                if key.casefold() in seen: raise ValueError('Doppelte Originalnummer im Paket')
                seen.add(key.casefold()); skip=key.casefold() in existing
                if kind=='customers':
                    if not re.fullmatch('[A-Z]{2}',v['country']): raise ValueError('Laendercode ungueltig')
                    days=v['payment_days']
                    if not days: missing_days+=1; days=options.get('missing_days','')
                    if not re.fullmatch(r'[0-9]{1,3}',days) or int(days)>365: raise ValueError('Zahlungsziel fehlt oder ungueltig (0–365 Tage)')
                    fields=('number','name','contact','email','phone','street','building','zip','city','country','group_name','notes')
                    values={f:v[f] for f in fields}; values['payment_days']=int(days)
                else:
                    grp=tax_group(v); tax_counts[grp]+=1
                    choice=options.get('tax_'+grp,'')
                    if choice not in TAX_CHOICES: raise ValueError('MWST-Zuordnung fehlt: '+TAX_GROUPS[grp])
                    mode,rate=TAX_CHOICES[choice]
                    if not company['tax_registered'] and dec(rate)!=0: raise ValueError('Firma ohne MWST-Registrierung: nur 0 % erlaubt')
                    basis=options.get('price_basis','')
                    if basis not in ('net','gross'): raise ValueError('Preisbasis bestaetigen (netto oder brutto)')
                    if v['kind'] not in ('product','service') or v['track_stock'] not in ('0','1'): raise ValueError('Artikeltyp oder Lagerfuehrung ungueltig')
                    if any(not v[k] for k in ('cost','price','stock','reorder_point')): raise ValueError('Preis oder Bestandswert fehlt')
                    cost,price,stock,minimum=(dec(v[k]) for k in ('cost','price','stock','reorder_point'))
                    if not (0<=cost<=999999999 and 0<=price<=999999999 and abs(stock)<=1000000 and 0<=minimum<=1000000): raise ValueError('Preis oder Bestand ausserhalb des Wertebereichs')
                    if stock<0: negatives+=1
                    if stock and v['track_stock']=='0': untracked+=1
                    net=price/(1+dec(rate)/100) if basis=='gross' and mode=='taxable' else price
                    if dec(num(net))!=net or dec(num(cost))!=cost: rounding+=1
                    values={f:v[f] for f in ('sku','name','kind','category','description')}
                    values.update(v.get('_meta',{}))
                    if '_description' in v: values['description']=v['_description']
                    values.update(cost=num(cost),price=num(net),tax_rate=rate,tax_mode=mode,stock=str(stock),track_stock=int(v['track_stock']),reorder_point=str(minimum))
                enrich_id=None
                if skip and kind=='items' and '_meta' in v:
                    old=con.execute("SELECT i.*,w.source_json FROM items i JOIN winoffice_sources w ON w.record_id=i.id AND w.company_id=i.company_id AND w.kind='items' WHERE i.company_id=? AND i.sku=? COLLATE NOCASE",(cid,key)).fetchone()
                    if old:
                        saved=json.loads(old['source_json'])
                        if ('_meta' not in saved and saved=={k:x for k,x in v.items() if not k.startswith('_')} and old['description']==v['description'] and all(not old[k] for k in catalog.ITEM_META) and not catalog.links(con,cid,old['id'])):
                            enrich_id=old['id']
                stats[kind]['enrich' if enrich_id else 'skip' if skip else 'new']+=1
                plan.append({'kind':kind,'key':key,'name':name,'skip':skip and not enrich_id,'enrich_id':enrich_id,'values':values,'original':v})
            except (ValueError,ArithmeticError) as exc:
                raise ValueError(f'{kind}, CSV-Zeile {line}: {exc}') from exc
    return plan, {'counts':stats,'tax_counts':tax_counts,'negative':negatives,'rounded':rounding,'missing_days':missing_days,'untracked':untracked}


def apply(con,cid,plan):
    for r in plan:
        if r['skip']: continue
        kind=r['kind']; values=r['values']; columns=tuple(values)
        if r.get('enrich_id'):
            rid=r['enrich_id']; meta={k:values[k] for k in ('description',*catalog.ITEM_META) if k in values}
            con.execute('UPDATE items SET '+','.join(k+'=?' for k in meta)+' WHERE company_id=? AND id=?',(*meta.values(),cid,rid))
            con.execute("UPDATE winoffice_sources SET source_json=? WHERE company_id=? AND kind='items' AND record_id=?",(json.dumps(r['original'],ensure_ascii=False),cid,rid))
        else:
            cur=con.execute(f'INSERT INTO {kind}(company_id,{",".join(columns)}) VALUES(?,'+','.join('?' for _ in columns)+')',(cid,*values.values()))
            rid=cur.lastrowid
        if kind=='items':
            original=r['original']
            for key,names in original.get('_catalog',{}).items():
                for name in names: catalog.remember(con,cid,key,name)
            for key in ('unit','lagerort'): catalog.remember(con,cid,key,values.get(key,''))
            catalog.add_import_links(con,cid,rid,original.get('_suppliers',[]))
        if r.get('enrich_id'): continue
        if kind=='items' and dec(values['stock']):
            con.execute('INSERT INTO stock_movements(company_id,item_id,quantity,note) VALUES(?,?,?,?)',(cid,rid,values['stock'],'WinOffice: Anfangsbestand'))
        # Preserve full original CSV fields, even if an original price has >2 decimals.
        con.execute('INSERT INTO winoffice_sources(company_id,kind,record_id,original_number,source_json) VALUES(?,?,?,?,?)',(cid,kind,rid,r['key'],json.dumps(r['original'],ensure_ascii=False)))
