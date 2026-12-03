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


def live_rows(con, cid, basis):
    if basis not in ('cost', 'price'):
        raise ValueError('Ungültige Preisbasis.')
    # Include untracked products and nonzero archived products for review; exclude services.
    return [dict(r) for r in con.execute('''SELECT sku,name,category,unit,lagerort,stock AS original_stock,
        cost AS original_cost,price AS original_price,stock AS quantity,
        CASE WHEN ?='cost' THEN cost ELSE price END AS valuation_price,track_stock,active
        FROM items WHERE company_id=? AND kind='product' AND (active=1 OR CAST(stock AS REAL)<>0)
        ORDER BY sku COLLATE NOCASE,id''', (basis, cid))]


def calculate(rows):
    total = Decimal('0')
    for r in rows:
        r['value'] = cents(dec(r['quantity'])*dec(r['valuation_price']))
        total += r['value']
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
    if record['title']=='Aktuelle Inventarliste' and 'id' not in record: status='Aktueller Lagerstand'
    story=[para(record['title'],title), Spacer(1,5),para(record['company_name'],small),
           para(f"Stichtag: {record['as_of']}  |  Lagerkopie: {record['created_at']} UTC  |  {status}",small),
           para(f"Währung: {record['currency']}  |  Ausgangsbasis: {price_label(record['price_basis'])}  |  Positionen: {len(rows)}",small),Spacer(1,10)]
    data=[[para(v,head) for v in ('Artikel-Nr.','Bezeichnung','Kategorie','Lagerort','Einheit','Bestand','Bewertung/Stk.','Wert')]]
    for r in rows:
        data.append([para(r[k]) for k in ('sku','name','category','lagerort','unit')]+[str(r['quantity']),money(r['valuation_price']),money(r['value'])])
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


def register(app,db_path,current,view,form,redirect,notify,csv_download):
    def export(record,rows,fmt):
        if fmt not in ('csv','pdf'): raise HTTPException(404)
        total=calculate(rows)
        name='inventar-'+record['as_of']+('-'+str(record['id']) if 'id' in record else '')
        if fmt=='pdf':
            return Response(pdf_bytes(record,rows),media_type='application/pdf',headers={'Content-Disposition':f'inline; filename="{name}.pdf"'})
        headers=['Stichtag','Liste','Währung','Artikelnummer','Bezeichnung','Kategorie','Lagerort','Einheit','Bestand','Bewertungspreis','Inventarwert']
        data=[[record['as_of'],record['title'],record['currency'],r['sku'],r['name'],r['category'],r['lagerort'],r['unit'],r['quantity'],num(r['valuation_price']),num(r['value'])] for r in rows]
        data.append([record['as_of'],record['title'],record['currency'],'','Gesamter Inventarwert','','','','','',num(total)])
        return csv_download(name+'.csv',headers,data,numeric=(8,9,10))

    @app.get('/inventory')
    async def inventory_index(request: Request):
        _,co=current(request)
        with transaction(db_path) as con:
            records=[dict(r) for r in con.execute('SELECT * FROM inventory_snapshots WHERE company_id=? ORDER BY as_of DESC,id DESC',(co['id'],))]
            for r in records:
                _,rows=read_snapshot(con,co['id'],r['id']); r['count']=len(rows); r['total']=calculate(rows)
            live=live_rows(con,co['id'],'cost'); total=calculate(live)
        return view(request,'inventory.html',records=records,live_count=len(live),live_total=total)

    @app.get('/inventory/live/{fmt}')
    async def inventory_live(request: Request,fmt:str,basis:str='cost'):
        _,co=current(request)
        try:
            with transaction(db_path) as con: rows=live_rows(con,co['id'],basis)
        except ValueError as exc: raise HTTPException(400,str(exc)) from exc
        return export(header_for_live(co,basis),rows,fmt)

    @app.post('/inventory/create')
    async def inventory_create(request: Request):
        user,co=current(request,'editor'); data=await form(request)
        if str(data.get('company_id'))!=str(co['id']): raise HTTPException(409,'Unternehmen gewechselt. Seite neu laden.')
        try:
            title=str(data.get('title','')).strip(); as_of=valid_date(data.get('as_of')); basis=str(data.get('basis',''))
            if not title or len(title)>120: raise ValueError('Bitte einen Listennamen mit maximal 120 Zeichen eingeben.')
            with transaction(db_path,True) as con:
                rows=live_rows(con,co['id'],basis)
                rid=con.execute('INSERT INTO inventory_snapshots(company_id,title,as_of,company_name,currency,price_basis) VALUES(?,?,?,?,?,?)',(co['id'],title,as_of,co['name'],co['currency'],basis)).lastrowid
                keys=('sku','name','category','unit','lagerort','original_stock','original_cost','original_price','quantity','valuation_price','track_stock','active')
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
        return export(record,rows,fmt)

    @app.get('/inventory/{rid}')
    async def inventory_detail(request: Request,rid:int,page:int=1,q:str=''):
        _,co=current(request)
        with transaction(db_path) as con:
            con.execute('BEGIN'); record,rows=read_snapshot(con,co['id'],rid)
        total=calculate(rows); q=q.strip()[:100]; query=q.casefold()
        filtered=[r for r in rows if not query or any(query in str(r[k]).casefold() for k in ('sku','name','category','lagerort'))]
        size=75; pages=max(1,(len(filtered)+size-1)//size); page=min(max(page,1),pages)
        return view(request,'inventory_detail.html',record=record,rows=filtered[(page-1)*size:page*size],total=total,count=len(rows),filtered_count=len(filtered),page=page,pages=pages,q=q,negative=sum(dec(r['quantity'])<0 for r in rows),untracked=sum(not r['track_stock'] for r in rows))

    @app.post('/inventory/{rid}/save')
    async def inventory_save(request: Request,rid:int):
        user,co=current(request,'editor'); data=await form(request)
        from urllib.parse import urlencode
        url=f'/inventory/{rid}?'+urlencode({'page':str(data.get('page','1'))[:10],'q':str(data.get('q',''))[:100]})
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
                    con.execute('UPDATE inventory_lines SET quantity=?,valuation_price=? WHERE snapshot_id=? AND id=?',(quantity,valuation,rid,int(iid)))
                con.execute('UPDATE inventory_snapshots SET revision=revision+1 WHERE id=? AND company_id=?',(rid,co['id']))
                audit(con,co['id'],user['id'],'Inventurwerte gespeichert',str(rid))
            notify(request,'Inventurwerte gespeichert.')
        except (ValueError,ArithmeticError) as exc: notify(request,str(exc),'error')
        return redirect(url)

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
