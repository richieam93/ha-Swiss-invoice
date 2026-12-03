"""Independent inventory snapshots; never write to the live item or stock tables."""
from datetime import date, datetime, timezone
from decimal import Decimal
from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import HTTPException, Request
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, LongTable, TableStyle, Paragraph, Spacer

from .billing import dec, cents, num, money, valid_date
from .db import transaction, audit
from . import catalog
import json


def number(value, *, price=False):
    if value is None or not str(value).strip() or len(str(value)) > 40:
        raise ValueError('Bitte einen gültigen Zahlenwert eingeben.')
    d = dec(value)
    if (price and not 0 <= d <= 999999999) or (not price and abs(d) > 1000000):
        raise ValueError('Bewertungspreis oder Bestand ausserhalb des zulässigen Bereichs.')
    if price:
        return num(d)
    if d and d.normalize().as_tuple().exponent < -6:
        raise ValueError('Bestände dürfen höchstens sechs Nachkommastellen haben.')
    return format(d, 'f') if d else '0'


def type_scope(values, available, default=None):
    if not values or values==['__default__']:
        if default and any(k not in available for k in default):
            raise ValueError('Ein Artikeltyp der Vorjahresliste wurde gelöscht. Bitte die aktuellen Artikeltypen ausdrücklich auswählen.')
        return list(default or ['product'])
    if '__all__' in values: return list(available)
    if '__default__' in values: raise ValueError('Bitte Vorjahresauswahl oder konkrete Artikeltypen wählen.')
    if any(k not in available for k in values): raise ValueError('Unbekannter Artikeltyp.')
    return list(dict.fromkeys(values))


def live_rows(con, cid, basis, kinds=None):
    if basis not in ('cost', 'price'):
        raise ValueError('Ungültige Preisbasis.')
    kinds=kinds if kinds is not None else ['product']
    if not kinds: return []
    # Keep untracked and nonzero archived items of the selected types.
    return [dict(r) for r in con.execute('''SELECT sku,name,kind,category,unit,lagerort,stock AS original_stock,
        cost AS original_cost,price AS original_price,stock AS quantity,
        CASE WHEN ?='cost' THEN cost ELSE price END AS valuation_price,track_stock,active
        FROM items WHERE company_id=? AND kind IN ('''+','.join('?' for _ in kinds)+''') AND (active=1 OR CAST(stock AS REAL)<>0)
        ORDER BY sku COLLATE NOCASE,id''', (basis, cid,*kinds))]


def percentage(value):
    v = dec(value)
    if not 0 <= v <= 100 or v != cents(v):
        raise ValueError('Wertabschlag muss zwischen 0 und 100 Prozent liegen (max. 2 Dezimalstellen).')
    return num(v)


def selected(rows):
    return [r for r in rows if r.get('included', 1)]


def calculate(rows):
    total = Decimal('0')
    for r in rows:
        r['effective_price'] = cents(dec(r['valuation_price'])*(1-dec(r.get('reduction','0'))/100))
        r['value'] = cents(dec(r['quantity'])*r['effective_price'])
        if r.get('included',1): total += r['value']
    return total


def read_snapshot(con, cid, rid):
    record = con.execute('SELECT * FROM inventory_snapshots WHERE company_id=? AND id=?', (cid,rid)).fetchone()
    if not record:
        raise HTTPException(404, 'Inventurliste nicht gefunden')
    rows = [dict(r) for r in con.execute('SELECT * FROM inventory_lines WHERE snapshot_id=? ORDER BY id', (rid,))]
    return dict(record), rows


def header_for_live(co,basis):
    return {'title':'Aktuelle Inventarliste', 'as_of':date.today().isoformat(),
            'created_at':datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),
            'company_name':co['name'], 'currency':co['currency'], 'price_basis':basis, 'finalized_at':''}


def price_label(basis):
    return 'Einkaufspreis' if basis=='cost' else 'Verkaufspreis'


def pdf_bytes(record, rows):
    total = calculate(rows)
    stream=BytesIO(); page=landscape(A4)
    doc=SimpleDocTemplate(stream,pagesize=page,leftMargin=30,rightMargin=30,topMargin=36,bottomMargin=38,
                          title=record['title'], author=record['company_name'])
    normal=ParagraphStyle('invnormal',fontName='Helvetica',fontSize=8,leading=10,splitLongWords=True)
    head=ParagraphStyle('invhead',parent=normal,fontName='Helvetica-Bold',textColor=colors.white)
    title=ParagraphStyle('invtitle',fontName='Helvetica-Bold',fontSize=17,leading=21,textColor=colors.HexColor('#1e344d'))
    small=ParagraphStyle('invsmall',parent=normal,fontSize=9,leading=12)
    def para(v,style=normal): return Paragraph(escape(str(v or '')).replace('\n','<br/>'),style)
    status='Abgeschlossen' if record['finalized_at'] else 'Nicht abgeschlossen'
    if 'id' not in record: status='Aktueller Lagerstand'
    story=[para(record['title'],title), Spacer(1,5),para(record['company_name'],small),
           para(f"Stichtag: {record['as_of']}  |  Lagerkopie: {record['created_at']} UTC  |  {status}",small),
           para(f"Währung: {record['currency']}  |  Ausgangsbasis: {price_label(record['price_basis'])}  |  Positionen: {len(rows)}",small),Spacer(1,10)]
    data=[[para(v,head) for v in ('Artikel-Nr.','Bezeichnung','Kategorie / Typ','Lagerort','Einheit','Bestand','Bewertung/Stk.','Wert')]]
    for r in rows:
        data.append([para(r['sku']),para(r['name']),para(' / '.join(filter(None,[r['category'],catalog.type_label(r.get('kind','product'))]))),para(r['lagerort']),para(r['unit'])]+[str(r['quantity']),money(r['effective_price']),money(r['value'])])
    if not rows: data.append(['',para('Keine Artikel vorhanden.'),'','','','','',''])
    data.append(['',para('Gesamter Inventarwert',ParagraphStyle('invtotal',parent=normal,fontName='Helvetica-Bold')),'','','','',record['currency'],money(total)])
    t=LongTable(data,colWidths=[83,196,95,87,57,62,87,92],repeatRows=1,hAlign='LEFT')
    t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#284663')),('TEXTCOLOR',(0,0),(-1,0),colors.white),
        ('VALIGN',(0,0),(-1,-1),'TOP'),('FONTNAME',(0,1),(-1,-1),'Helvetica'),('FONTSIZE',(0,1),(-1,-1),8),
        ('ALIGN',(5,1),(-1,-1),'RIGHT'),('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),
        ('ROWBACKGROUNDS',(0,1),(-1,-2),[colors.white,colors.HexColor('#f2f5f8')]),
        ('LINEABOVE',(0,-1),(-1,-1),1,colors.HexColor('#284663')),('FONTNAME',(5,-1),(-1,-1),'Helvetica-Bold')]))
    story.append(t)
    def footer(c,d):
        c.setFont('Helvetica',8); c.setFillColor(colors.HexColor('#4b5563'))
        c.drawString(30,20,f"Inventarliste | {record['as_of']}")
        c.drawRightString(page[0]-30,20,f'Seite {d.page}')
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return stream.getvalue()


def export_rows(rows, params):
    kinds=params.getlist('kind')
    if kinds and '__all__' not in kinds:
        rows=[r for r in rows if r['kind'] in kinds]
    category=params.get('category','')
    if category: rows=[r for r in rows if r['category']==category]
    sort1=params.get('sort1',''); sort2=params.get('sort2','')
    keys={'sku':'sku','name':'name','category':'category','kind':'kind','lagerort':'lagerort','quantity':'quantity'}
    for key in (sort1,sort2):
        if key and key not in keys: raise HTTPException(400,'Ungültige Sortierung.')
    if sort1 or sort2:
        def value(r,k):
            return dec(r[k]) if k=='quantity' else str(r.get(k,'')).casefold()
        rows=sorted(rows,key=lambda r:tuple(value(r,k) for k in (sort1,sort2,'sku') if k))
    return rows


def register(app,db_path,current,view,form,redirect,notify,csv_download):
    def export(record,rows,fmt):
        if fmt not in ('csv','pdf'): raise HTTPException(404)
        rows=selected(rows)
        total=calculate(rows)
        name='inventar-'+record['as_of']+('-'+str(record['id']) if 'id' in record else '')
        if fmt=='pdf':
            return Response(pdf_bytes(record,rows),media_type='application/pdf',headers={'Content-Disposition':f'inline; filename="{name}.pdf"'})
        headers=['Stichtag','Liste','Währung','Artikelnummer','Bezeichnung','Kategorie','Lagerort','Einheit','Artikeltyp','Bestand','Bewertungspreis','Inventarwert']
        data=[[record['as_of'],record['title'],record['currency'],r['sku'],r['name'],r['category'],r['lagerort'],r['unit'],catalog.type_label(r['kind']),r['quantity'],num(r['effective_price']),num(r['value'])] for r in rows]
        data.append([record['as_of'],record['title'],record['currency'],'','Gesamter Inventarwert','','','','','','',num(total)])
        return csv_download(name+'.csv',headers,data,numeric=(9,10,11))

    @app.get('/inventory')
    async def inventory_index(request: Request):
        _,co=current(request)
        with transaction(db_path) as con:
            records=[dict(r) for r in con.execute('SELECT * FROM inventory_snapshots WHERE company_id=? ORDER BY as_of DESC,id DESC',(co['id'],))]
            for r in records:
                _,rows=read_snapshot(con,co['id'],r['id']); r['count']=len(selected(rows)); r['total']=calculate(rows)
            types=catalog.types(con,co['id']); live=live_rows(con,co['id'],'cost'); total=calculate(live)
            categories=[r[0] for r in con.execute("SELECT DISTINCT category FROM items WHERE company_id=? AND category!='' ORDER BY category COLLATE NOCASE",(co['id'],))]
        return view(request,'inventory.html',records=records,live_count=len(live),live_total=total,item_types=types,categories=categories)

    @app.get('/inventory/live/{fmt}')
    async def inventory_live(request: Request,fmt:str,basis:str='cost'):
        _,co=current(request)
        try:
            with transaction(db_path) as con:
                kinds=type_scope(request.query_params.getlist('kind'),catalog.types(con,co['id']))
                rows=live_rows(con,co['id'],basis,kinds)
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
        filtered=export_rows(rows,request.query_params)
        record=header_for_live(co,basis)
        if request.query_params.getlist('kind') or request.query_params.get('category'):
            record['title']+=' – Auswahl'
        return export(record,filtered,fmt)

    @app.post('/inventory/create')
    async def inventory_create(request: Request):
        user,co=current(request,'editor'); data=await form(request)
        if str(data.get('company_id'))!=str(co['id']): raise HTTPException(409,'Unternehmen gewechselt. Seite neu laden.')
        try:
            title=str(data.get('title','')).strip(); as_of=valid_date(data.get('as_of')); basis=str(data.get('basis',''))
            if not title or len(title)>120: raise ValueError('Bitte einen Listennamen mit maximal 120 Zeichen eingeben.')
            with transaction(db_path,True) as con:
                previous_id=int(data.get('previous_id') or 0)
                previous=None; oldrows=[]
                if previous_id:
                    previous,oldrows=read_snapshot(con,co['id'],previous_id)
                    if previous['as_of']>=as_of: raise ValueError('Vorjahresliste muss vor dem neuen Stichtag liegen.')
                    if previous['currency']!=co['currency']: raise ValueError('Währung der Vorjahresliste stimmt nicht überein.')
                    basis=previous['price_basis']
                kinds=type_scope(data.getlist('kind'),catalog.types(con,co['id']),json.loads(previous['type_scope']) if previous else None)
                rows=live_rows(con,co['id'],basis,kinds)
                default=previous['default_reduction'] if previous else percentage(data.get('reduction') or '0')
                old={r['sku']:r for r in oldrows}
                for r in rows:
                    prior=old.pop(r['sku'],None)
                    r.update(included=1,reduction=default,review='',reviewed=0)
                    if previous:
                        if prior:
                            r.update(included=prior['included'],reduction=prior['reduction'],valuation_price=prior['valuation_price'])
                            differences=[]
                            if prior['review'] and not prior['reviewed']: differences.append('Offene Prüfung aus Vorjahr')
                            for key,label in [('original_stock','Bestand'),('original_cost','Einkaufspreis'),('original_price','Verkaufspreis')]:
                                if dec(r[key])!=dec(prior[key]): differences.append(f'{label}: {prior[key]} → {r[key]}')
                            for key,label in [('name','Name'),('kind','Artikeltyp'),('category','Kategorie'),('unit','Einheit'),('lagerort','Lagerort'),('active','Aktivstatus'),('track_stock','Lagerführung')]:
                                if r[key]!=prior[key]: differences.append(label)
                            if dec(prior['quantity'])!=dec(prior['original_stock']): differences.append(f'Vorjahresmenge: {prior["quantity"]} (korrigiert)')
                            r['review']=', '.join(differences)
                        else: r.update(included=0,review='Neu im Hauptlager')
                for prior in old.values():
                    if prior['kind'] not in kinds: continue
                    current_item=con.execute('SELECT kind FROM items WHERE company_id=? AND sku=?',(co['id'],prior['sku'])).fetchone()
                    if current_item and current_item['kind'] not in kinds: continue
                    r=dict(prior); r.update(included=0,quantity='0',original_stock='0',active=0,review='Nicht im aktuellen Hauptlager – Bestand prüfen',reviewed=0); rows.append(r)
                rid=con.execute('INSERT INTO inventory_snapshots(company_id,title,as_of,company_name,currency,price_basis) VALUES(?,?,?,?,?,?)',(co['id'],title,as_of,co['name'],co['currency'],basis)).lastrowid
                con.execute('UPDATE inventory_snapshots SET previous_id=?,default_reduction=?,type_scope=? WHERE id=?',(previous_id or None,default,json.dumps(kinds,ensure_ascii=False),rid))
                keys=('sku','name','kind','category','unit','lagerort','original_stock','original_cost','original_price','quantity','valuation_price','track_stock','active','included','reduction','review','reviewed')
                con.executemany('INSERT INTO inventory_lines(snapshot_id,'+','.join(keys)+') VALUES('+','.join('?' for _ in range(len(keys)+1))+')',[(rid,*(r[k] for k in keys)) for r in rows])
                audit(con,co['id'],user['id'],'Inventurliste erstellt',str(rid))
            notify(request,'Inventurliste erstellt. Hauptlager bleibt unverändert.')
            return redirect(f'/inventory/{rid}')
        except (ValueError,ArithmeticError) as exc:
            notify(request,str(exc),'error'); return redirect('/inventory')

    @app.get('/inventory/{rid}/export/{fmt}')
    async def inventory_export(request: Request,rid:int,fmt:str):
        _,co=current(request)
        with transaction(db_path) as con:
            con.execute('BEGIN'); record,rows=read_snapshot(con,co['id'],rid)
        filtered=export_rows(rows,request.query_params)
        if len(selected(filtered))!=len(selected(rows)):
            record={**record,'title':record['title']+' – Teilauszug'}
        return export(record,filtered,fmt)

    @app.get('/inventory/{rid}')
    async def inventory_detail(request: Request,rid:int,page:int=1,q:str='',filter:str='all'):
        _,co=current(request)
        with transaction(db_path) as con:
            con.execute('BEGIN'); record,rows=read_snapshot(con,co['id'],rid)
            types=catalog.types(con,co['id'])
        total=calculate(rows); q=q.strip()[:100]; query=q.casefold()
        filtered=[r for r in rows if not query or any(query in str(r[k]).casefold() for k in ('sku','name','category','lagerort'))]
        if filter=='review': filtered=[r for r in filtered if r['review'] and not r['reviewed']]
        elif filter=='included': filtered=selected(filtered)
        elif filter=='excluded': filtered=[r for r in filtered if not r['included']]
        size=75; pages=max(1,(len(filtered)+size-1)//size); page=min(max(page,1),pages)
        return view(request,'inventory_detail.html',record=record,rows=filtered[(page-1)*size:page*size],total=total,count=len(rows),filtered_count=len(filtered),page=page,pages=pages,q=q,filter=filter,included_count=len(selected(rows)),review_count=sum(bool(r['review']) and not r['reviewed'] for r in rows),negative=sum(dec(r['quantity'])<0 for r in rows),untracked=sum(not r['track_stock'] for r in rows),item_types={k:catalog.type_label(k) for k in dict.fromkeys(r['kind'] for r in rows)},catalog_types=types,categories=sorted({r['category'] for r in rows if r['category']}))

    @app.post('/inventory/{rid}/save')
    async def inventory_save(request: Request,rid:int):
        user,co=current(request,'editor'); data=await form(request)
        from urllib.parse import urlencode
        url=f'/inventory/{rid}?'+urlencode({'page':str(data.get('page','1'))[:10],'q':str(data.get('q',''))[:100],'filter':str(data.get('filter','all'))[:20]})
        try:
            with transaction(db_path,True) as con:
                record,rows=read_snapshot(con,co['id'],rid)
                if record['finalized_at']: raise ValueError('Diese Inventurliste ist abgeschlossen.')
                if str(data.get('revision'))!=str(record['revision']): raise ValueError('Liste wurde zwischenzeitlich geändert. Bitte erneut bearbeiten.')
                by_id={str(r['id']):r for r in rows}; ids=data.getlist('line_id')
                if not ids or len(ids)>75 or len(ids)!=len(set(ids)): raise ValueError('Ungültige Artikel-Auswahl.')
                for iid in ids:
                    if iid not in by_id: raise ValueError('Artikel gehört nicht zu dieser Liste.')
                    quantity=number(data.get('qty_'+iid)); valuation=number(data.get('price_'+iid),price=True)
                    r=by_id[iid]
                    reduction=percentage(data.get('reduction_'+iid)) if 'reduction_'+iid in data else r['reduction']
                    included=int(data.get('include_'+iid)=='1') if data.get('selection_fields')=='1' else r['included']
                    reviewed=int(data.get('reviewed_'+iid)=='1') if data.get('selection_fields')=='1' else r['reviewed']
                    con.execute('UPDATE inventory_lines SET quantity=?,valuation_price=?,reduction=?,included=?,reviewed=? WHERE snapshot_id=? AND id=?',(quantity,valuation,reduction,included,reviewed,rid,int(iid)))
                con.execute('UPDATE inventory_snapshots SET revision=revision+1 WHERE id=? AND company_id=?',(rid,co['id']))
                audit(con,co['id'],user['id'],'Inventurwerte gespeichert',str(rid))
            notify(request,'Inventurwerte gespeichert.')
        except (ValueError,ArithmeticError) as exc: notify(request,str(exc),'error')
        return redirect(url)

    @app.post('/inventory/{rid}/adjust')
    async def inventory_adjust(request: Request,rid:int):
        user,co=current(request,'editor'); data=await form(request)
        try:
            with transaction(db_path,True) as con:
                record,rows=read_snapshot(con,co['id'],rid)
                if record['finalized_at'] or str(data.get('revision'))!=str(record['revision']):
                    raise ValueError('Liste abgeschlossen oder zwischenzeitlich geändert.')
                action=data.get('action')
                if action=='reduction':
                    rate=percentage(data.get('reduction'))
                    con.execute('UPDATE inventory_lines SET reduction=? WHERE snapshot_id=? AND included=1',(rate,rid))
                    con.execute('UPDATE inventory_snapshots SET default_reduction=? WHERE id=?',(rate,rid))
                elif action=='add':
                    sku=str(data.get('sku','')).strip(); name=str(data.get('name','')).strip()
                    if not sku or len(sku)>100 or not name or len(name)>200: raise ValueError('Artikelnummer und Bezeichnung erforderlich (max. 100/200 Zeichen).')
                    if any(r['sku'].casefold()==sku.casefold() for r in rows): raise ValueError('Artikelnummer bereits vorhanden. Bitte vorhandene Position verwenden.')
                    quantity=number(data.get('quantity')); valuation=number(data.get('price'),price=True)
                    unit=str(data.get('unit','')).strip()[:40]; category=str(data.get('category','')).strip()[:100]
                    kind=catalog.validate_type(con,co['id'],str(data.get('kind','product')))
                    scope=json.loads(record['type_scope'])
                    if kind not in scope:
                        scope.append(kind)
                        con.execute('UPDATE inventory_snapshots SET type_scope=? WHERE id=?',(json.dumps(scope,ensure_ascii=False),rid))
                    con.execute('''INSERT INTO inventory_lines(snapshot_id,sku,name,kind,category,unit,lagerort,original_stock,original_cost,original_price,quantity,valuation_price,track_stock,active,included,reduction,review,reviewed) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)''',(rid,sku,name,kind,category,unit,'','0','0','0',quantity,valuation,0,1,1,record['default_reduction'],'Manuell hinzugefügt (nur Inventur)',0))
                elif action in ('include_all','exclude_all'):
                    con.execute('UPDATE inventory_lines SET included=? WHERE snapshot_id=?',(int(action=='include_all'),rid))
                else: raise ValueError('Ungültige Aktion.')
                con.execute('UPDATE inventory_snapshots SET revision=revision+1 WHERE id=?',(rid,))
                audit(con,co['id'],user['id'],'Inventurauswahl / Bewertung geändert',str(rid))
            notify(request,'Inventurliste aktualisiert. Hauptlager unverändert.')
        except (ValueError,ArithmeticError) as exc: notify(request,str(exc),'error')
        return redirect(f'/inventory/{rid}')

    @app.post('/inventory/{rid}/delete')
    async def inventory_delete(request: Request,rid:int):
        user,co=current(request,'editor'); data=await form(request)
        if str(data.get('company_id'))!=str(co['id']):
            raise HTTPException(409,'Unternehmen gewechselt. Seite neu laden.')
        with transaction(db_path,True) as con:
            record,_=read_snapshot(con,co['id'],rid)
            if record['finalized_at'] and co['role']!='admin':
                raise HTTPException(403,'Abgeschlossene Inventuren dürfen nur Administratoren löschen.')
            if data.get('confirm')!='1' or str(data.get('revision'))!=str(record['revision']):
                notify(request,'Löschung nicht bestätigt oder Liste inzwischen geändert.','error')
                return redirect('/inventory')
            con.execute('DELETE FROM inventory_snapshots WHERE company_id=? AND id=?',(co['id'],rid))
            audit(con,co['id'],user['id'],'Inventurliste gelöscht',f"{rid}: {record['title']} / {record['as_of']}")
        notify(request,'Inventurliste gelöscht. Das Hauptlager bleibt unverändert.')
        return redirect('/inventory')

    @app.post('/inventory/{rid}/finalize')
    async def inventory_finalize(request: Request,rid:int):
        user,co=current(request,'editor'); data=await form(request)
        with transaction(db_path,True) as con:
            record,rows=read_snapshot(con,co['id'],rid)
            if not record['finalized_at']:
                if str(data.get('revision'))!=str(record['revision']) or data.get('confirm')!='1':
                    notify(request,'Bitte aktuelle Liste prüfen und Abschluss bestätigen.','error'); return redirect(f'/inventory/{rid}')
                con.execute('UPDATE inventory_snapshots SET finalized_at=CURRENT_TIMESTAMP,revision=revision+1 WHERE company_id=? AND id=?',(co['id'],rid))
                audit(con,co['id'],user['id'],'Inventurliste abgeschlossen',str(rid))
        notify(request,'Inventurliste abgeschlossen und gegen Änderungen geschützt.')
        return redirect(f'/inventory/{rid}')
