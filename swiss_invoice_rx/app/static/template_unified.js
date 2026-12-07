(() => {
  'use strict';
  const $=id=>document.getElementById(id), form=$('template-studio');
  if(!form)return;
  const base=document.querySelector('meta[name="swiss-invoice-base"]')?.content||'';
  const state=$('studio-state'), error=$('unified-error'), status=$('unified-preview-status');
  let dirty=false, busy=false, tab=form.dataset.tab||'identity', pdfUrl=null, previewSeq=0;
  const mark=()=>{dirty=true;state.textContent='Nicht gespeichert';state.classList.add('is-dirty');if(tab==='preview'){previewSeq++;status.textContent='Eingaben geändert – Vorschau aktualisieren.';}};
  const fail=message=>{error.hidden=false;error.textContent=message;};
  const clear=()=>{error.hidden=true;error.textContent='';};
  function activate(key,refresh=true){
    tab=key;
    document.querySelectorAll('[data-unified-tab]').forEach(b=>{const on=b.dataset.unifiedTab===key;b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;$('panel-'+b.dataset.unifiedTab).hidden=!on;});
    form.dispatchEvent(new Event('unifiedtab'));
    if(key==='preview'&&refresh)preview();
  }
  function target(id,part=tab){return base+'/templates?template_id='+encodeURIComponent(id)+'&tab='+encodeURIComponent(part);}
  const abandon=()=>{if(busy||form.dataset.uploading){fail('Bitte laufenden Vorgang abschliessen.');return false;}return !dirty||window.confirm('Ungespeicherte Änderungen verwerfen?');};
  function navigate(url){dirty=false;window.location.assign(url);}
  const tabs=[...document.querySelectorAll('[data-unified-tab]')];
  tabs.forEach((button,index)=>{
    button.addEventListener('click',()=>activate(button.dataset.unifiedTab));
    button.addEventListener('keydown',event=>{
      let next=index;
      if(event.key==='ArrowRight')next=(index+1)%tabs.length;
      else if(event.key==='ArrowLeft')next=(index+tabs.length-1)%tabs.length;
      else if(event.key==='Home')next=0;
      else if(event.key==='End')next=tabs.length-1;
      else return;
      event.preventDefault();activate(tabs[next].dataset.unifiedTab);tabs[next].focus();
    });
  });
  form.addEventListener('input',e=>{if(e.target.id!=='tpl-preview-kind'&&e.target.id!=='designer-snap'&&!e.target.id.startsWith('d-'))mark();});
  form.addEventListener('change',e=>{if(e.target.id!=='tpl-preview-kind'&&e.target.id!=='designer-snap'&&!e.target.id.startsWith('d-'))mark();});
  form.addEventListener('layoutchange',mark);
  $('studio-mode').addEventListener('change',()=>{$('studio-free-help').hidden=$('studio-mode').value!=='1';});
  $('unified-template-select').addEventListener('change',e=>{if(abandon())navigate(target(e.target.value));else e.target.value=form.dataset.templateId;});
  $('unified-copy').addEventListener('click',()=>{
    $('unified-save-as').value='1';$('unified-default').disabled=false;$('unified-default').checked=false;
    $('tpl-name').value=($('tpl-name').value.slice(0,52)+' – Kopie');$('tpl-name').focus();$('tpl-name').select();
    $('unified-copy').disabled=true;mark();state.textContent='Neue Vorlage – nicht gespeichert';
  });
  $('studio-undo').addEventListener('click',()=>{if(abandon())navigate(target(form.dataset.templateId));});
  $('studio-pdf').addEventListener('click',()=>activate('preview'));
  $('studio-refresh-pdf').addEventListener('click',preview);
  $('tpl-preview-kind').addEventListener('change',()=>{if(tab==='preview')preview();});
  // Disabled checked default checkbox must still submit if current template is default (backend also enforces this).
  if($('unified-default').checked)$('unified-default').disabled=true;
  form.addEventListener('invalid',e=>{const panel=e.target.closest('.unified-panel');if(panel)activate(panel.id.slice(6),false);},true);
  async function message(response){try{const j=await response.json();return typeof j.detail==='string'?j.detail:'Anfrage fehlgeschlagen ('+response.status+').';}catch{return 'Anfrage fehlgeschlagen ('+response.status+').';}}
  async function preview(){
    if(form.dataset.uploading){status.textContent='Bitte laufenden Bild-Upload abschliessen.';return;}
    const seq=++previewSeq;status.textContent='PDF wird erstellt …';
    try{
      const r=await fetch(base+'/templates/unified/preview.pdf',{method:'POST',body:new FormData(form)});
      if(!r.ok)throw Error(await message(r));
      if(!r.headers.get('content-type')?.includes('application/pdf'))throw Error('Keine PDF-Antwort. Bitte Anmeldung prüfen.');
      const blob=await r.blob();if(seq!==previewSeq)return;
      if(pdfUrl)URL.revokeObjectURL(pdfUrl);pdfUrl=URL.createObjectURL(blob);
      $('studio-pdf-frame').src=pdfUrl;$('unified-open-pdf').href=pdfUrl;$('unified-open-pdf').hidden=false;status.textContent='Aktuelles Muster-PDF';
    }catch(e){if(seq===previewSeq)status.textContent=e.message||'Vorschau fehlgeschlagen.';}
  }
  form.addEventListener('submit',async e=>{
    e.preventDefault();if(busy)return;if(form.dataset.uploading){fail('Bitte laufenden Bild-Upload abschliessen.');return;}
    busy=true;clear();const save=$('studio-save'), payload=new FormData(form);save.disabled=true;save.textContent='Speichert …';
    form.inert=true;
    try{const r=await fetch(form.action,{method:'POST',body:payload});if(!r.ok)throw Error(await message(r));const data=await r.json();if(!data.template_id)throw Error('Speicherbestätigung fehlt.');navigate(target(data.template_id));}
    catch(e){fail(e.message||'Speichern fehlgeschlagen.');}finally{busy=false;form.inert=false;save.disabled=false;save.textContent='Vorlage speichern';}
  });
  document.querySelectorAll('.unified-library form').forEach(f=>f.addEventListener('submit',e=>{if(!abandon()||(f.hasAttribute('data-unified-delete')&&!confirm('Diese Vorlage wirklich löschen? Bestehende Rechnungen bleiben erhalten.'))){e.preventDefault();return;}dirty=false;}));
  window.addEventListener('beforeunload',e=>{if(dirty||form.dataset.uploading){e.preventDefault();e.returnValue='';}});
  activate(tab);
})();
