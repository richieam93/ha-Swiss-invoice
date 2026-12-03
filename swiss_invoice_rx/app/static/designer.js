/* Swiss-invoice-RX 1.8: genuine pointer/keyboard A4 editor. No external JS. */
(() => {
  'use strict';
  const SWISS_BASE = document.querySelector('meta[name="swiss-invoice-base"]')?.getAttribute('content') || '';
  const root = document.getElementById('layout-designer');
  if (!root) return;
  const $ = id => document.getElementById(id);
  const paper = $('designer-paper'), layer = $('designer-layer'), form = $('template-studio');
  const taxEnabled = root.dataset.taxRegistered === '1';
  const ACCENT_KINDS=new Set(['title','table','totals']);
  const accent=()=>$('tpl-style').value==='modern'?$('tpl-color').value:'#14233c';
  const LABELS = {logo:'Firmenlogo',sender:'Absender',recipient:'Empfänger',title:'Rechnungstitel',number:'Rechnungsnummer',dates:'Datumsangaben',subject:'Betreff',table:'Positionstabelle',totals:taxEnabled?'Total und MWST':'Total',notes:'Bemerkungen',terms:'Zahlungsbedingungen',footer:'Fusszeile',uid:taxEnabled?'UID / MWST':'UID',text:'Eigener Text',line:'Linie',box:'Farbfläche',image:'Eigenes Bild'};
  const REQUIRED = new Set(['sender','recipient','title','number','dates','table','totals']);
  const MULTIPLE = new Set(['text','image','box','line']);
  const minimum = {sender:[39,22],recipient:[39,22],title:[32,12],number:[26,8],dates:[40,22],table:[135,23],totals:[80,25]};
  const palette = {logo:[15,15,50,20],sender:[120,15,74,32],recipient:[15,56,80,30],title:[15,99,80,16],number:[15,119,70,9],dates:[126,104,70,28],subject:[15,135,110,10],table:[15,155,180,42],totals:[112,209,83,30],notes:[15,242,125,10],terms:[15,255,135,8],footer:[15,288,180,7],uid:[15,147,80,8],text:[35,83,80,14],image:[85,24,55,29],box:[15,91,180,5],line:[15,94,180,3]};
  const initial = JSON.parse($('designer-initial').textContent);
  let blocks = structuredClone(initial.blocks), selected = null, history = [], future = [], dirty = false, dragging = null;
  const clamp=(v,min,max)=>Math.min(Math.max(v,min),max);
  const snap=v=>$('designer-snap').checked ? Math.round(v/5)*5 : Math.round(v*2)/2;
  const byId=id=>blocks.find(b=>b.id===id);
  const num=v=>Number.isFinite(Number(v))?Number(v):0;
  function checkpoint() {
    history.push(JSON.stringify(blocks));if(history.length>80)history.shift();future=[];
  }
  function markDirty() {
    dirty=true;
    $('studio-mode').value='1';
    form.dispatchEvent(new Event('layoutchange'));
    $('studio-free-help').hidden=false;
    // Ganzseitige Bilder und randlose Logos duerfen absichtlich hinter anderen Feldern liegen.
    const first=blocks.filter(b=>!['box','line'].includes(b.kind) &&
      !(['logo','image'].includes(b.kind) && (b.x<0 || b.y<0 || b.w>=180 || b.h>=200)));
    let collision=null;
    for(let i=0;i<first.length&&!collision;i++)for(let j=i+1;j<first.length;j++){
      const a=first[i],b=first[j];
      const w=Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x);
      const h=Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y);
      if(w>2&&h>2&&w*h>35){collision=[LABELS[a.kind],LABELS[b.kind]];break;}
    }
    $('designer-status').textContent=collision
      ? 'Achtung: '+collision.join(' und ')+' überlappen sich. Bitte PDF-Muster prüfen.'
      : 'Änderungen noch nicht gespeichert';
    $('designer-status').classList.add('dirty');
  }
  function setClean() {dirty=false;$('designer-status').textContent='Layout gespeichert';$('designer-status').classList.remove('dirty');}
  function bounds(b){
    const min=minimum[b.kind]||[3,2];
    if(['logo','image'].includes(b.kind)){
      b.w=clamp(Math.round(b.w*10)/10,min[0],300);
      b.h=clamp(Math.round(b.h*10)/10,min[1],330);
      b.x=clamp(Math.round(b.x*10)/10,Math.max(-30,5-b.w),205);
      b.y=clamp(Math.round(b.y*10)/10,Math.max(-30,5-b.h),292);
    }else{
      b.w=clamp(Math.round(b.w*10)/10,min[0],208);
      b.h=clamp(Math.round(b.h*10)/10,min[1],295);
      b.x=clamp(Math.round(b.x*10)/10,1,209-b.w);
      b.y=clamp(Math.round(b.y*10)/10,1,Math.min(296-b.h,b.kind==='table'?241:296));
    }
  }
  function entryText(b) {
    const senderValue=k=>{const el=form.elements['template_sender_'+k];return form.elements.template_sender_mode?.value==='custom'?(el?.value.trim()||''):(el?.placeholder||'');};
    const co=senderValue('name')||root.dataset.company||'Mein Geschäft';
    const texts={logo:'Logo – noch keines hinterlegt',sender:[co,[senderValue('street'),senderValue('building')].filter(Boolean).join(' '),[senderValue('zip'),senderValue('city')].filter(Boolean).join(' '),senderValue('email'),senderValue('phone')].filter(Boolean).join('\n'),recipient:'Musterkunde AG\nMusterstrasse 8\n8000 Zürich'+($('tpl-customer-email').checked?'\nkontakt@musterkunde.example':''),title:$('tpl-preview-kind').value==='invoice'?($('tpl-title').value||'Rechnung'):($('tpl-preview-kind').value==='quote'?'Offerte':'Gutschrift'),number:'Nr. RE-2026-00001',dates:'Datum: 08.11.2026\nFällig: 08.12.2026'+($('tpl-service').checked?'\nLeistung: 08.11.2026':''),subject:'Projekt / Betreff',uid:taxEnabled?'UID / MWST: CHE-000.000.000':'UID: CHE-000.000.000',notes:$('tpl-default-notes').value||'Besten Dank für Ihren Auftrag.',terms:(root.dataset.terms||'Zahlbar innert {days} Tagen.').replaceAll('{days}',root.dataset.dueDays||'30'),footer:$('tpl-footer').value||'Vielen Dank für Ihren Auftrag.',text:b.text||'Doppelklicken und rechts eigenen Text eingeben'};
    let val=texts[b.kind]||'';
    if(b.kind==='text')val=val.replaceAll('{kunde}','Musterkunde AG').replaceAll('{nummer}','RE-2026-00001').replaceAll('{firma}',co).replaceAll('{datum}','08.11.2026').replaceAll('{faellig}','08.12.2026').replaceAll('{betrag}','318.90').replaceAll('{waehrung}','CHF');
    return val;
  }
  let localTemplateLogo=null;
  function contentFor(b, host){
    if((b.kind==='logo'&&!$('tpl-logo').checked)||(b.kind==='terms'&&(!$('tpl-terms').checked||$('tpl-preview-kind').value!=='invoice')))return;
    if(b.kind==='logo' && $('tpl-logo').checked && (root.dataset.logoAvailable==='1'||localTemplateLogo||form.elements.template_logo_reset.checked)){
      const img=document.createElement('img');img.alt='Firmenlogo';img.src=localTemplateLogo||(form.elements.template_logo_reset.checked?SWISS_BASE+'/media/logo':root.dataset.logoUrl);img.style.objectFit=b.fit||'contain';host.append(img);
    } else if(b.kind==='image' && /^[a-f0-9]{32}\.jpg$/.test(b.asset||'')){
      const img=document.createElement('img');img.alt='Eigenes Bild';img.src=SWISS_BASE + '/templates/designer/image/'+b.asset;img.style.objectFit=b.fit||'contain';host.append(img);
    } else if(b.kind==='table'){
      // Static example: dynamic invoice lines are generated by the PDF renderer.
      host.innerHTML='<table class="designer-mini-table"><thead><tr><th>Beschreibung</th><th>Menge</th><th>Preis</th><th>Total</th></tr></thead><tbody><tr><td>Beratung</td><td>2 Std.</td><td>125.00</td><td>250.00</td></tr><tr><td>Projektpauschale</td><td>1 Stk.</td><td>45.00</td><td>45.00</td></tr></tbody></table>';
    } else if(b.kind==='totals'){
      const currency=root.dataset.currency||'CHF',rate=Number(root.dataset.taxRate)||0;
      const tax=Math.round(295*rate+1e-8)/100;
      const rows=[['Zwischensumme','295.00']];
      if(taxEnabled)rows.push([$('tpl-tax').checked?'MWST '+rate+' %':'MWST gesamt',tax.toFixed(2)]);
      rows.push(['TOTAL',(295+tax).toFixed(2)]);
      rows.forEach(([name,amount])=>{const row=document.createElement('div');row.className='designer-mini-total';const label=document.createElement('span'),value=document.createElement('b');label.textContent=name;value.textContent=amount+' '+currency;row.append(label,value);host.append(row);});
    } else if(!['line','box','image'].includes(b.kind)){host.textContent=entryText(b);}
  }
  function place(node,b){
    node.style.left=b.x/210*100+'%';node.style.top=b.y/297*100+'%';
    node.style.width=b.w/210*100+'%';node.style.height=b.h/297*100+'%';
    node.style.setProperty('--node-color',b.color);node.style.setProperty('--pageAccent',b.color);
    node.style.textAlign=b.align;
    const inner=node.querySelector('.designer-node-content');
    inner.style.fontSize=(Math.min(b.kind==='table'?12:36,b.size)*.168)+'cqw';
    inner.style.color=b.color;
    if(b.kind==='title')inner.style.fontWeight='800';
    node.classList.toggle('selected',b.id===selected);
    node.classList.toggle('locked',!!b.locked);
    node.classList.toggle('not-printed',(b.kind==='logo'&&!$('tpl-logo').checked)||(b.kind==='terms'&&(!$('tpl-terms').checked||$('tpl-preview-kind').value!=='invoice')));
    node.setAttribute('aria-label',LABELS[b.kind]+', X '+b.x+' mm, Y '+b.y+' mm');
  }
  function element(b) {
    const el=document.createElement('div');el.className='designer-node kind-'+b.kind;
    el.dataset.id=b.id;el.tabIndex=0;el.setAttribute('role','button');
    const inner=document.createElement('div');inner.className='designer-node-content';contentFor(b,inner);
    const label=document.createElement('span');label.className='designer-kind-label';label.textContent=LABELS[b.kind];
    const handle=document.createElement('span');handle.className='designer-resize';handle.title='Grösse ändern';
    el.append(inner,label,handle);place(el,b);return el;
  }
  function render() {
    paper.dataset.density=$('tpl-density').value;paper.dataset.table=$('tpl-table').value;paper.dataset.style=$('tpl-style').value;paper.style.setProperty('--pageAccent',accent());
    paper.classList.toggle('with-pages',$('tpl-pages').checked);
    layer.replaceChildren(...blocks.map(element));renderList();renderInspector();
    $('designer-count').textContent=blocks.length+'/35';
    $('designer-layout-json').value=JSON.stringify({version:1,blocks});
  }
  function renderList() {
    const list=$('designer-block-list');list.replaceChildren();
    blocks.forEach(b=>{
      const btn=document.createElement('button');btn.type='button';btn.dataset.id=b.id;
      btn.setAttribute('role','option');btn.setAttribute('aria-selected',String(selected===b.id));
      const ico=document.createElement('span');ico.className='kind-bullet';ico.textContent=b.locked?'⊠':'◇';
      const name=document.createElement('span');name.textContent=LABELS[b.kind];btn.append(ico,name);list.append(btn);
    });
  }
  function renderInspector(){
    const b=byId(selected);const panel=$('designer-property-fields');
    panel.hidden=!b;$('designer-selection-hint').hidden=!!b;
    if(!b)return;
    $('designer-selected-kind').textContent=LABELS[b.kind]+(b.locked?' · Gesperrt':'');
    for(const prop of ['x','y','w','h','size','color','align'])$('d-'+prop).value=b[prop];
    $('d-accent-wrap').hidden=!ACCENT_KINDS.has(b.kind);$('d-accent-linked').checked=!!b.accent_linked;
    $('d-size').max=b.kind==='table'?12:36;
    $('d-text-block').hidden=b.kind!=='text';$('d-image-block').hidden=b.kind!=='image';
    const picture=['logo','image'].includes(b.kind);
    $('d-image-settings').hidden=!picture;
    $('d-fit').value=b.fit||'contain';
    for(const id of ['x','y','w','h']){
      const field=$('d-'+id);
      field.min=picture?(id==='x'||id==='y'?-30:id==='w'?3:2):1;
      field.max=picture?(id==='x'?205:id==='y'?292:id==='w'?300:330):(id==='x'?209:id==='y'?296:id==='w'?208:295);
    }
    if(b.kind==='text')$('d-text').value=b.text;
    $('d-delete').disabled=REQUIRED.has(b.kind);
    $('d-lock').textContent=b.locked?'Entsperren':'Sperren';
  }
  function select(id){selected=id;renderList();renderInspector();
    layer.querySelectorAll('.designer-node').forEach(n=>{const b=byId(n.dataset.id);if(b)place(n,b);});
  }
  function add(kind){
    if(!palette[kind]||blocks.length>=35){$('designer-status').textContent='Maximal 35 Elemente erlaubt.';return;}
    if(!MULTIPLE.has(kind)){
      const existing=blocks.find(b=>b.kind===kind);
      if(existing){select(existing.id);return;}
    }
    checkpoint();
    const p=palette[kind];const b={id:'b'+Math.random().toString(36).slice(2,12),kind,x:p[0],y:p[1],w:p[2],h:p[3],size:kind==='title'?24:9,color:kind==='box'?'#dbeafe':(['title','table','totals'].includes(kind)?'#2563eb':'#14233c'),align:'left',text:kind==='text'?'Vielen Dank für Ihren Auftrag!':'',asset:'',fit:'contain',locked:false};
    if(ACCENT_KINDS.has(kind)){b.accent_linked=true;b.color=accent();}
    blocks.push(b);selected=b.id;render();markDirty();
  }
  function remove(){const b=byId(selected);if(!b||REQUIRED.has(b.kind))return;checkpoint();blocks=blocks.filter(n=>n.id!==selected);selected=null;render();markDirty();}
  function duplicate(){const b=byId(selected);if(!b||blocks.length>=35)return;
    if(!MULTIPLE.has(b.kind)){$('designer-status').textContent='Dieses Pflicht-/Standardfeld ist nur einmal erlaubt.';return;}
    checkpoint();const copy=structuredClone(b);copy.id='b'+Math.random().toString(36).slice(2,12);copy.x+=5;copy.y+=5;bounds(copy);
    blocks.push(copy);selected=copy.id;render();markDirty();
  }
  function undo(){if(!history.length)return;future.push(JSON.stringify(blocks));blocks=JSON.parse(history.pop());selected=byId(selected)?selected:null;for(const b of blocks){if(b.accent_linked)b.color=accent();if(['title','table','logo'].includes(b.kind))pullShared(b);}render();markDirty();}
  function redo(){if(!future.length)return;history.push(JSON.stringify(blocks));blocks=JSON.parse(future.pop());selected=byId(selected)?selected:null;for(const b of blocks){if(b.accent_linked)b.color=accent();if(['title','table','logo'].includes(b.kind))pullShared(b);}render();markDirty();}
  $('designer-tools').addEventListener('click',e=>{const btn=e.target.closest('[data-add]');if(btn)add(btn.dataset.add);});
  $('designer-block-list').addEventListener('click',e=>{const btn=e.target.closest('[data-id]');if(btn)select(btn.dataset.id);});
  $('designer-snap').addEventListener('change',()=>{$('designer-rulers').hidden=!$('designer-snap').checked;});
  $('designer-undo').addEventListener('click',undo);$('designer-redo').addEventListener('click',redo);
  $('d-delete').addEventListener('click',remove);$('d-duplicate').addEventListener('click',duplicate);
  $('d-lock').addEventListener('click',()=>{const b=byId(selected);if(!b)return;checkpoint();b.locked=!b.locked;render();markDirty();});
  for(const prop of ['x','y','w','h','size','color','align']){
    $('d-'+prop).addEventListener('change',e=>{
      const b=byId(selected);if(!b)return;
      checkpoint();
      b[prop]=['color','align'].includes(prop)?e.target.value:num(e.target.value);
      if(prop==='size')b.size=clamp(Math.round(b.size),7,b.kind==='table'?12:36);
      if(prop==='color'&&ACCENT_KINDS.has(b.kind))b.accent_linked=false;
      if(['x','y','w','h'].includes(prop))bounds(b);
      pullShared(b);render();markDirty();
    });
  }
  $('d-accent-linked').addEventListener('change',e=>{const b=byId(selected);if(!b||!ACCENT_KINDS.has(b.kind))return;checkpoint();b.accent_linked=e.target.checked;if(b.accent_linked)b.color=accent();render();markDirty();});
  $('d-fit').addEventListener('change',e=>{
    const b=byId(selected);if(!b||!['logo','image'].includes(b.kind))return;
    checkpoint();b.fit=e.target.value;pullShared(b);render();markDirty();
  });
  $('d-full-width').addEventListener('click',()=>{
    const b=byId(selected);if(!b||!['logo','image'].includes(b.kind))return;
    checkpoint();Object.assign(b,{x:-3,w:216,fit:'cover'});bounds(b);pullShared(b);render();markDirty();
  });
  $('d-full-page').addEventListener('click',()=>{
    const b=byId(selected);if(!b||!['logo','image'].includes(b.kind))return;
    checkpoint();Object.assign(b,{x:-3,y:-3,w:216,h:303,fit:'cover'});bounds(b);pullShared(b);render();markDirty();
  });
  $('d-text').addEventListener('change',e=>{const b=byId(selected);if(!b||b.kind!=='text')return;checkpoint();b.text=e.target.value.slice(0,600);render();markDirty();});
  function pointerStart(e){
    if(e.button!==0)return;
    const el=e.target.closest('.designer-node');if(!el)return;
    const b=byId(el.dataset.id);if(!b)return;
    select(b.id);if(b.locked)return;
    e.preventDefault();
    const sizing=!!e.target.closest('.designer-resize');
    dragging={id:b.id,px:e.clientX,py:e.clientY,original:{...b},resize:sizing,moved:false};
    el.setPointerCapture(e.pointerId);
  }
  function pointerMove(e){
    if(!dragging)return;
    const b=byId(dragging.id);if(!b)return;
    const rect=paper.getBoundingClientRect();
    const dx=(e.clientX-dragging.px)*210/rect.width;
    const dy=(e.clientY-dragging.py)*297/rect.height;
    if(Math.abs(dx)+Math.abs(dy)<.18&&!dragging.moved)return;
    dragging.moved=true;
    if(dragging.resize){b.w=snap(dragging.original.w+dx);b.h=snap(dragging.original.h+dy);}
    else{b.x=snap(dragging.original.x+dx);b.y=snap(dragging.original.y+dy);}
    bounds(b);
    const el=layer.querySelector(`[data-id="${b.id}"]`);if(el)place(el,b);
    for(const prop of ['x','y','w','h'])$('d-'+prop).value=b[prop];
  }
  function pointerEnd(e){
    if(!dragging)return;
    if(dragging.moved){history.push(JSON.stringify(blocks.map(b=>b.id===dragging.id?dragging.original:b)));if(history.length>80)history.shift();future=[];pullShared(byId(dragging.id));render();markDirty();}
    dragging=null;
  }
  layer.addEventListener('pointerdown',pointerStart);
  layer.addEventListener('pointermove',pointerMove);
  layer.addEventListener('pointerup',pointerEnd);
  layer.addEventListener('pointercancel',pointerEnd);
  layer.addEventListener('dblclick',e=>{const n=e.target.closest('.designer-node');if(n&&byId(n.dataset.id)?.kind==='text'){$('d-text').focus();}});
  document.addEventListener('keydown',e=>{
    if($('panel-free').hidden)return;
    const textField=['INPUT','TEXTAREA','SELECT'].includes(e.target.tagName);
    if((e.ctrlKey||e.metaKey)&&!textField && e.key.toLowerCase()==='z'){e.preventDefault();e.shiftKey?redo():undo();return;}
    if((e.ctrlKey||e.metaKey)&&!textField&&e.key.toLowerCase()==='y'){e.preventDefault();redo();return;}
    if(textField||!root.contains(document.activeElement))return;
    const b=byId(selected);if(!b)return;
    if(e.key==='Delete'){e.preventDefault();remove();return;}
    const moves={ArrowLeft:['x',-1],ArrowRight:['x',1],ArrowUp:['y',-1],ArrowDown:['y',1]};
    if(!moves[e.key]||b.locked)return;
    e.preventDefault();checkpoint();const [prop,sgn]=moves[e.key];b[prop]+=sgn*(e.shiftKey?5:1);bounds(b);pullShared(b);render();markDirty();
  });
  $('d-upload').addEventListener('click',async()=>{
    const b=byId(selected),file=$('d-file').files?.[0];if(!b||b.kind!=='image')return;
    const status=$('d-upload-status');if(!file){status.textContent='Bitte zuerst eine Bilddatei auswählen.';return;}
    if(file.size>4*1024*1024){status.textContent='Bild ist zu gross (max. 4 MB).';return;}
    status.textContent='Bild wird geprüft und gespeichert ...';
    const payload=new FormData();payload.append('_csrf',$('designer-csrf').value);payload.append('image',file);payload.append('company_id',form.elements.company_id.value);
    form.dataset.uploading='1';$('d-upload').disabled=true;
    try{
      const response=await fetch(SWISS_BASE + '/templates/designer/image',{method:'POST',body:payload});
      if(!response.ok)throw Error('Upload fehlgeschlagen (HTTP '+response.status+').');
      const data=await response.json();if(!/^[a-f0-9]{32}\.jpg$/.test(data.asset))throw Error('Ungültige Bildantwort.');
      checkpoint();b.asset=data.asset;render();markDirty();status.textContent='Bild hochgeladen. Bitte Vorlage speichern.';
    }catch(err){status.textContent=err.message||'Upload fehlgeschlagen.';}finally{delete form.dataset.uploading;$('d-upload').disabled=false;}
  });
  // Shared controls and one A4 canvas, without moving custom blocks on load.
  const sharedIds=['tpl-style','tpl-color','tpl-size','tpl-body','tpl-density','tpl-table','tpl-header','tpl-logo-size','tpl-logo-height','tpl-logo-x','tpl-logo-y','tpl-logo-fit'];
  const readShared=()=>Object.fromEntries(sharedIds.map(id=>[id,$(id).value]));
  let lastShared=readShared();
  const stage=root.querySelector('.designer-stage'), stageHome=document.createComment('A4 stage');
  stage.before(stageHome);
  function showSharedCanvas(){
    const activeDesign=!$('panel-design').hidden&&$('studio-mode').value==='1';
    $('studio-standard-preview').hidden=activeDesign;
    $('shared-design-preview').hidden=!activeDesign;
    if(activeDesign){if(stage.parentElement!==$('shared-design-preview'))$('shared-design-preview').append(stage);}
    else if(stage.parentElement!==root)stageHome.after(stage);
    stage.classList.toggle('shared-readonly',activeDesign);
    layer.inert=activeDesign;
  }
  function pullShared(b){
    if(!b)return;
    if(b.kind==='title')$('tpl-size').value=String(b.size);
    if(b.kind==='table')$('tpl-body').value=String(clamp(b.size,7,12));
    if(b.kind==='logo'){
      const width=Math.round(b.w*72/25.4),x=$('tpl-header').value==='mirrored'?210-b.x-b.w:b.x;
      if(width>=30&&width<=640)$('tpl-logo-size').value=String(width);
      if(b.h>=5)$('tpl-logo-height').value=String(b.h);
      if(x>=-30&&x<=205)$('tpl-logo-x').value=String(Math.round(x*10)/10);
      $('tpl-logo-y').value=String(b.y);$('tpl-logo-fit').value=b.fit||'contain';
    }
    lastShared=readShared();
  }
  function syncShared(){
    const next=readShared(),changed=id=>next[id]!==lastShared[id];
    if(sharedIds.some(changed)){
      const before=JSON.stringify(blocks);
      for(const b of blocks){
        if(ACCENT_KINDS.has(b.kind)&&(changed('tpl-color')||changed('tpl-style'))){
          if(changed('tpl-color'))b.accent_linked=true;
          if(b.accent_linked)b.color=accent();
        }
        if(b.kind==='title'&&changed('tpl-size'))b.size=num(next['tpl-size']);
        if(b.kind==='table'&&changed('tpl-body'))b.size=num(next['tpl-body']);
        if(b.kind==='logo'&&['tpl-logo-size','tpl-logo-height','tpl-logo-x','tpl-logo-y','tpl-logo-fit','tpl-header'].some(changed)){
          if(changed('tpl-logo-size'))b.w=num(next['tpl-logo-size'])*25.4/72;
          if(changed('tpl-logo-height'))b.h=num(next['tpl-logo-height']);
          if(changed('tpl-logo-y'))b.y=num(next['tpl-logo-y']);
          if(changed('tpl-logo-fit'))b.fit=next['tpl-logo-fit'];
          if(changed('tpl-header')||changed('tpl-logo-x')||(changed('tpl-logo-size')&&next['tpl-header']==='mirrored'))b.x=next['tpl-header']==='mirrored'?210-num(next['tpl-logo-x'])-b.w:num(next['tpl-logo-x']);
          bounds(b);
        }
        if(b.kind==='sender'&&changed('tpl-header')){b.x=next['tpl-header']==='mirrored'?15:195-b.w;b.align=next['tpl-header']==='mirrored'?'left':'right';bounds(b);}
      }
      if(before!==JSON.stringify(blocks)){history.push(before);if(history.length>80)history.shift();future=[];}
      lastShared=next;
    }
    showSharedCanvas();render();
  }
  if($('studio-mode').value==='1')for(const b of blocks)if(['title','table','logo'].includes(b.kind))pullShared(b);
  function commonChange(e){if(sharedIds.includes(e.target.id)||(e.target.name||'').startsWith('template_sender_')||['tpl-title','tpl-footer','tpl-default-notes','tpl-logo','tpl-customer-email','tpl-service','tpl-tax','tpl-terms','tpl-pages','tpl-preview-kind','studio-mode'].includes(e.target.id)||e.target.name==='template_logo_reset')syncShared();}
  form.addEventListener('input',commonChange);
  form.addEventListener('change',commonChange);
  form.addEventListener('layoutchange',syncShared);
  form.elements.template_logo_upload?.addEventListener('change',()=>{const file=form.elements.template_logo_upload.files?.[0];localTemplateLogo=null;if(file&&file.size<=5*1024*1024){$('tpl-logo').checked=true;const reader=new FileReader();reader.onload=()=>{if(form.elements.template_logo_upload.files?.[0]===file){localTemplateLogo=reader.result;render();}};reader.readAsDataURL(file);}render();});
  form.addEventListener('unifiedtab',syncShared);
  syncShared();
})();
