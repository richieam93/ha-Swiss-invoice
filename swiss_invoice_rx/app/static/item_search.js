// Search the existing category labels without changing article master data.
const InvoiceItemSearch = (() => {
  const clean = value => String(value || '').trim().replace(/\s+/g, ' ');
  const lower = value => clean(value).toLocaleLowerCase('de-CH');
  function code(value) {
    const label=clean(value);
    if (/^murena\s*,?\s*matra\s*,?\s*talbot/i.test(label)) return 'MUR';
    const match=label.match(/(?:^|[\s/])([A-ZÄÖÜ]{1,4}|ö)\.?$/u);
    return match ? match[1].toLocaleUpperCase('de-CH') : '';
  }
  function groups(items) {
    const result=new Map();
    for (const item of items) for (const field of ['category','product_group']) {
      const label=clean(item[field]); if (!label) continue;
      const key=field+':'+label;
      if (!result.has(key)) result.set(key,{key,field,label,code:code(label)});
    }
    return [...result.values()].sort((a,b)=>a.field.localeCompare(b.field)|| (a.code||a.label).localeCompare(b.code||b.label,'de-CH'));
  }
  function find(items, query, groupKey='') {
    const all=groups(items), selected=all.find(g=>g.key===groupKey), q=lower(query);
    const groupMatches=all.filter(g=>lower(g.code)===q && q);
    const candidates=selected ? items.filter(i=>clean(i[selected.field])===selected.label) : items;
    if (!q) return selected ? candidates : [];
    return candidates.filter(item=>groupMatches.length ? groupMatches.some(g=>clean(item[g.field])===g.label) :
      [item.name,item.sku,item.category,item.product_group,item.description,item.kind,item.kind==='product'?'Produkt':item.kind==='service'?'Dienstleistung':''].some(v=>lower(v).includes(q)));
  }
  return {groups,find};
})();
