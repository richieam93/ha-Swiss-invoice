(() => {
  'use strict';
  // Local menu search: no server requests and no persisted search terms.
  const sidebar = document.querySelector('#main-sidebar');
  const filter = document.querySelector('#nav-filter');
  if (sidebar && filter) {
    filter.closest('.sidebar-filter').hidden = false;
    const groups = [...sidebar.querySelectorAll('details.nav-group')];
    const links = [...sidebar.querySelectorAll('.sidebar-nav .nav-link')];
    let original = null;
    const normalize = value => value.toLocaleLowerCase('de-CH').normalize('NFD').replace(/[\u0300-\u036f]/g, '');
    function apply() {
      const q = normalize(filter.value.trim());
      if (q && !original) original = new Map(groups.map(group => [group, group.open]));
      let count = 0;
      links.forEach(link => {
        const group = link.closest('details.nav-group');
        const text = link.textContent + ' ' + (group?.querySelector('summary')?.textContent || '');
        link.hidden = Boolean(q && !normalize(text).includes(q));
        if (!link.hidden) count++;
      });
      groups.forEach(group => {
        group.hidden = Boolean(q && !group.querySelector('.nav-link:not([hidden])'));
        if (q && !group.hidden) group.open = true;
        else if (!q && original) group.open = original.get(group);
      });
      sidebar.dataset.filtering = q ? 'true' : 'false';
      if (!q) original = null;
      document.querySelector('#nav-filter-count').textContent = q ? `${count} Register gefunden` : '';
    }
    // Set the filtering flag before changing native details to avoid persisting search state.
    filter.addEventListener('input', () => {sidebar.dataset.filtering = 'true'; apply();});
    filter.addEventListener('keydown', event => {
      if (event.key === 'Escape' && filter.value) {event.preventDefault();event.stopPropagation();filter.value = '';apply();}
      if (event.key === 'Enter') {
        const first = links.find(link => !link.hidden);
        if (first) {event.preventDefault(); first.focus();}
      }
    });
  }
  // Quick-create menu remains native, even if JS is unavailable.
  const create = document.querySelector('.create-menu');
  if (create) {
    document.addEventListener('click', event => {if (!create.contains(event.target)) create.open = false;});
    create.addEventListener('keydown', event => {
      if (event.key === 'Escape' && create.open) {event.preventDefault();create.open = false;create.querySelector('summary').focus();}
    });
  }
  // Generate links to the existing page sections without moving or hiding form fields.
  const main = document.querySelector('main[data-section-index]');
  if (main && !main.querySelector('.section-index')) {
    const headings = [...main.querySelectorAll('section.card h2, .card.form-section h2, .dashboard-v24 .card h2')]
      .filter(h => !h.closest('dialog, .invoice-preview, .preview-container, [hidden], .bank-entry') && h.textContent.trim());
    if (headings.length >= 3) {
      const details = document.createElement('details');
      details.className = 'section-index';
      details.open = !window.matchMedia('(max-width:640px)').matches;
      const summary = document.createElement('summary');
      summary.textContent = 'Auf dieser Seite · ' + headings.length + ' Bereiche';
      const nav = document.createElement('nav');
      nav.setAttribute('aria-label', 'Abschnitte dieser Seite');
      headings.forEach((heading, index) => {
        let id = heading.id;
        if (!id) {
          id = 'workspace-section-' + (index + 1);
          while (document.getElementById(id)) id += '-a';
          heading.id = id;
        }
        heading.dataset.workspaceAnchor = '';
        const link = document.createElement('a');
        link.href = '#' + id;
        link.textContent = heading.textContent.trim().replace(/^\d+\s*\/\s*/, '');
        nav.append(link);
      });
      details.append(summary, nav);
      const header = main.querySelector('.page-head, .dashboard-hero');
      if (header) header.after(details); else main.prepend(details);
    }
  }
  // Table keyboard scrolling and column semantics, without changing values or sorting.
  document.querySelectorAll('.table-scroll').forEach((wrap, index) => {
    if (!wrap.querySelector('table')) return;
    const table = wrap.querySelector('table');
    table.querySelectorAll('thead th').forEach(th => {if (!th.hasAttribute('scope')) th.scope = 'col';});
    const refresh = () => {
      if (wrap.scrollWidth > wrap.clientWidth + 2 || wrap.scrollHeight > wrap.clientHeight + 2) {
        wrap.tabIndex = 0;
        wrap.setAttribute('role','region');
        wrap.setAttribute('aria-label', 'Tabelle ' + (index + 1) + ' – scrollbarer Bereich');
      } else if (wrap.getAttribute('role') === 'region') {
        wrap.removeAttribute('tabindex');wrap.removeAttribute('role');wrap.removeAttribute('aria-label');
      }
    };
    refresh();
    if ('ResizeObserver' in window) new ResizeObserver(refresh).observe(wrap);
  });
})();
