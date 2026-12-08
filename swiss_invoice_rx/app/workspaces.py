"""Role-aware navigation and page context, independent of request handling.

Only navigation hints live here; authorization remains in the route handlers.
All destinations are application-relative so HA Ingress can prefix them safely.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Register:
    key: str
    label: str
    url: str
    group: str = ''
    role: str = 'viewer'


GROUPS = {
    'sales': 'Verkauf', 'contacts': 'Kunden & Artikel',
    'finance': 'Finanzen', 'documents': 'Dokumente & Berichte',
    'design': 'Gestaltung & QR', 'admin': 'Einstellungen & System',
}
ROLES = {'viewer': 0, 'editor': 1, 'admin': 2}
REGISTERS = (
    Register('dashboard', 'Dashboard', '/dashboard'),
    Register('search', 'Globale Suche', '/search'),
    Register('invoices', 'Rechnungen', '/invoices?kind=invoice', 'sales'),
    Register('quotes', 'Offerten', '/invoices?kind=quote', 'sales'),
    Register('credits', 'Gutschriften', '/invoices?kind=credit', 'sales'),
    Register('recurring', 'Wiederkehrend', '/recurring', 'sales'),
    Register('customers', 'Kunden', '/customers', 'contacts'),
    Register('items', 'Artikel & Dienstleistungen', '/items', 'contacts'),
    Register('inventory', 'Inventur', '/inventory', 'contacts'),
    Register('receivables', 'Offene Posten', '/receivables', 'finance'),
    Register('bank', 'Bankabgleich', '/bank', 'finance'),
    Register('archive', 'PDF-Archiv', '/archive', 'documents'),
    Register('reports', 'Auswertungen', '/reports', 'documents'),
    Register('templates', 'Vorlagen', '/templates', 'design', 'admin'),
    Register('qr-test', 'QR-Testzentrum', '/qr-test', 'design', 'admin'),
    Register('settings', 'Firmendaten', '/settings', 'admin', 'admin'),
    Register('team', 'Benutzer', '/team', 'admin', 'admin'),
    Register('admin-center', 'Zentrale Verwaltung', '/admin-center', 'admin', 'admin'),
    Register('activity', 'Aktivitäten', '/activity', 'admin', 'admin'),
    Register('backup', 'Sicherung', '/backup', 'admin', 'admin'),
    Register('systemcheck', 'Systemcheck', '/systemcheck', 'admin', 'admin'),
    Register('help', 'Hilfe & Einstieg', '/help'),
)
BY_KEY = {r.key: r for r in REGISTERS}
CREATE = (
    ('Rechnung', '/invoices/new?kind=invoice'),
    ('Offerte', '/invoices/new?kind=quote'),
    ('Gutschrift', '/invoices/new?kind=credit'),
    ('Kunde', '/customers/new'),
    ('Artikel / Dienstleistung', '/items/new'),
)
SECTION_PAGES = frozenset({
    'settings.html', 'invoice_form.html', 'invoice_detail.html',
    'customer_detail.html', 'customer_form.html', 'item_form.html', 'item_catalog.html',
    'inventory.html', 'inventory_detail.html', 'team.html', 'help.html', 'systemcheck.html',
    'admin_center.html', 'backup.html', 'qr_test.html', 'stock.html', 'import_csv.html', 'import_winoffice.html',
    'account.html', 'reports.html', 'company_manage.html',
})
DETAIL_LABELS = {
    'invoice_form.html': 'Beleg bearbeiten', 'invoice_detail.html': 'Belegdetails',
    'customer_form.html': 'Kundendaten', 'customer_detail.html': 'Kundenkonto',
    'item_form.html': 'Artikeldaten', 'item_delete.html': 'Artikel löschen',
    'stock.html': 'Lagerbewegungen', 'inventory_detail.html': 'Inventurliste',
    'item_catalog.html': 'Artikelstammdaten', 'import_csv.html': 'CSV-Import',
    'import_winoffice.html': 'WinOffice-Import', 'stock_issue_warning.html': 'Lagerbestand prüfen',
}


def page_navigation(path, template, context, role, *, central=False):
    """Return the current register, breadcrumbs, and relevant permitted tabs."""
    first = path.strip('/').split('/', 1)[0]
    key = first
    if first == 'invoices':
        kind = (context.get('invoice') or {}).get('kind') or context.get('kind') or 'invoice'
        key = {'quote': 'quotes', 'credit': 'credits'}.get(kind, 'invoices')
    elif first in ('item-catalog', 'stock'):
        key = 'items'
    elif first == 'import':
        key = 'items' if context.get('kind') == 'items' else 'customers'
    elif first == 'companies':
        key = ''
    allowed = tuple(r for r in REGISTERS if (central if r.key=='admin-center' else ROLES.get(role,-1)>=ROLES[r.role]))
    register = BY_KEY.get(key)
    if register not in allowed:
        register = None
    group = register.group if register else ''
    detail = DETAIL_LABELS.get(template, '')
    if template == 'invoice_form.html':
        detail = 'Beleg bearbeiten' if context.get('editing') else 'Neuer Beleg'
    if template == 'error.html':
        detail = 'Fehler'
    if template == 'account.html':
        detail = 'Mein Konto'
    if template in ('company_manage.html', 'company_new.html'):
        detail = 'Geschäfte verwalten' if template == 'company_manage.html' else 'Neues Geschäft'
    return {
        'key': register.key if register else '', 'register': register,
        'group': group, 'group_label': GROUPS.get(group, ''), 'detail': detail,
        'tabs': tuple(r for r in allowed if group and r.group == group),
        'registers': allowed, 'create': CREATE if ROLES.get(role, -1) >= 1 else (),
        'section_index': template in SECTION_PAGES,
    }
