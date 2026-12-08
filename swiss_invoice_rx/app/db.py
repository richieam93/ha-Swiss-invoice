"""SQLite-Storage. Jede Mandantentabelle hat company_id; alle Abfragen filtern darauf."""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

SCHEMA = r"""
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE COLLATE NOCASE,
 password_hash TEXT NOT NULL, full_name TEXT NOT NULL,
 session_nonce TEXT NOT NULL DEFAULT '',
 restricted_company_id INTEGER DEFAULT NULL,
 can_create_company INTEGER NOT NULL DEFAULT 0,
 invited_from_company_id INTEGER DEFAULT NULL,
 global_company_role TEXT NOT NULL DEFAULT '' CHECK(global_company_role IN ('','viewer','editor','admin')),
 can_reset_passwords INTEGER NOT NULL DEFAULT 0 CHECK(can_reset_passwords IN (0,1)),
 is_superadmin INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1,
 failed_logins INTEGER NOT NULL DEFAULT 0, locked_until TEXT DEFAULT '',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
-- Keep historical user IDs from being reassigned after account deletion.
CREATE TABLE IF NOT EXISTS user_id_counter (
 id INTEGER PRIMARY KEY CHECK(id=1), last_id INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO user_id_counter(id,last_id) VALUES(1,0);
CREATE TABLE IF NOT EXISTS companies (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, street TEXT NOT NULL DEFAULT '',
 building TEXT NOT NULL DEFAULT '', zip TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '',
 country TEXT NOT NULL DEFAULT 'CH', email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
 uid TEXT NOT NULL DEFAULT '', iban TEXT NOT NULL DEFAULT '', currency TEXT NOT NULL DEFAULT 'CHF',
 business_type TEXT NOT NULL DEFAULT 'company',
 tax_registered INTEGER NOT NULL DEFAULT 0, default_tax TEXT NOT NULL DEFAULT '0',
 color TEXT NOT NULL DEFAULT '#2563eb', logo_path TEXT NOT NULL DEFAULT '',
 app_logo_path TEXT NOT NULL DEFAULT '',
 pdf_show_draft_mark INTEGER NOT NULL DEFAULT 1,
 footer_text TEXT NOT NULL DEFAULT 'Vielen Dank fuer Ihren Auftrag.',
 payment_terms TEXT NOT NULL DEFAULT 'Zahlbar innert {days} Tagen.',
 default_due_days INTEGER NOT NULL DEFAULT 30, number_prefix TEXT NOT NULL DEFAULT 'RE',
 quote_prefix TEXT NOT NULL DEFAULT 'OF', credit_prefix TEXT NOT NULL DEFAULT 'GS',
 number_padding INTEGER NOT NULL DEFAULT 5,
 qr_reference_type TEXT NOT NULL DEFAULT 'AUTO', qr_message TEXT NOT NULL DEFAULT '{number}',
 next_invoice INTEGER NOT NULL DEFAULT 1, next_quote INTEGER NOT NULL DEFAULT 1,
 next_credit INTEGER NOT NULL DEFAULT 1, template_style TEXT NOT NULL DEFAULT 'modern',
 template_title TEXT NOT NULL DEFAULT 'Rechnung', template_accent TEXT NOT NULL DEFAULT '#2563eb',
 template_show_logo INTEGER NOT NULL DEFAULT 1, template_footer TEXT NOT NULL DEFAULT '',
 template_header_layout TEXT NOT NULL DEFAULT 'standard',
 template_title_size INTEGER NOT NULL DEFAULT 26,
 template_density TEXT NOT NULL DEFAULT 'normal',
 template_show_service_date INTEGER NOT NULL DEFAULT 1,
 template_show_tax_breakdown INTEGER NOT NULL DEFAULT 1,
 template_show_payment_terms INTEGER NOT NULL DEFAULT 1,
 template_show_customer_email INTEGER NOT NULL DEFAULT 0,
 template_table_style TEXT NOT NULL DEFAULT 'lines',
 template_logo_size INTEGER NOT NULL DEFAULT 110,
 template_logo_x_mm TEXT NOT NULL DEFAULT '15',
 template_logo_y_mm TEXT NOT NULL DEFAULT '16',
 template_logo_height_mm TEXT NOT NULL DEFAULT '19',
 template_logo_fit TEXT NOT NULL DEFAULT 'contain',
 template_body_size INTEGER NOT NULL DEFAULT 9,
 template_show_page_numbers INTEGER NOT NULL DEFAULT 1,
 designer_enabled INTEGER NOT NULL DEFAULT 0,
 designer_layout TEXT NOT NULL DEFAULT '',
 default_invoice_notes TEXT NOT NULL DEFAULT '',
 created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS invoice_templates (
 id INTEGER PRIMARY KEY,
 company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 name TEXT NOT NULL COLLATE NOCASE,
 payload TEXT NOT NULL,
 active INTEGER NOT NULL DEFAULT 0 CHECK(active IN (0,1)),
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id,name)
);
CREATE INDEX IF NOT EXISTS ix_template_company ON invoice_templates(company_id, active);
CREATE TABLE IF NOT EXISTS memberships (
 company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 role TEXT NOT NULL CHECK(role IN ('admin','editor','viewer')),
 PRIMARY KEY(company_id, user_id)
);
CREATE TABLE IF NOT EXISTS customers (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 number TEXT NOT NULL DEFAULT '', name TEXT NOT NULL,
 contact TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '',
 street TEXT NOT NULL DEFAULT '', building TEXT NOT NULL DEFAULT '', zip TEXT NOT NULL DEFAULT '',
 city TEXT NOT NULL DEFAULT '', country TEXT NOT NULL DEFAULT 'CH',
 group_name TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
 payment_days INTEGER NOT NULL DEFAULT 0,
 active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id, number)
);
CREATE TABLE IF NOT EXISTS items (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 sku TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'product',
 category TEXT NOT NULL DEFAULT '', description TEXT NOT NULL DEFAULT '',
 cost TEXT NOT NULL DEFAULT '0.00', price TEXT NOT NULL DEFAULT '0.00',
 tax_rate TEXT NOT NULL DEFAULT '0', tax_mode TEXT NOT NULL DEFAULT 'taxable', stock TEXT NOT NULL DEFAULT '0',
 track_stock INTEGER NOT NULL DEFAULT 0, reorder_point TEXT NOT NULL DEFAULT '5', image_path TEXT NOT NULL DEFAULT '',
 active INTEGER NOT NULL DEFAULT 1, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id, sku)
);
CREATE TABLE IF NOT EXISTS item_catalog (
 company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 kind TEXT NOT NULL CHECK(kind IN ('unit','lagerort')), name TEXT NOT NULL,
 PRIMARY KEY(company_id,kind,name)
);
CREATE TABLE IF NOT EXISTS item_types (
 company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 name TEXT NOT NULL, PRIMARY KEY(company_id,name)
);
CREATE TABLE IF NOT EXISTS suppliers (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 number TEXT NOT NULL, name TEXT NOT NULL, contact TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
 phone TEXT NOT NULL DEFAULT '', street TEXT NOT NULL DEFAULT '', building TEXT NOT NULL DEFAULT '',
 zip TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', country TEXT NOT NULL DEFAULT 'CH',
 UNIQUE(company_id,number)
);
CREATE TABLE IF NOT EXISTS item_suppliers (
 company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 supplier_id INTEGER NOT NULL REFERENCES suppliers(id) ON DELETE CASCADE,
 supplier_sku TEXT NOT NULL DEFAULT '', is_primary INTEGER NOT NULL DEFAULT 0, cost TEXT NOT NULL DEFAULT '',
 PRIMARY KEY(company_id,item_id,supplier_id)
);
CREATE TABLE IF NOT EXISTS inventory_snapshots (
 id INTEGER PRIMARY KEY AUTOINCREMENT, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 title TEXT NOT NULL, as_of TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 company_name TEXT NOT NULL, currency TEXT NOT NULL, price_basis TEXT NOT NULL CHECK(price_basis IN ('cost','price')),
 finalized_at TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS ix_inventory_company ON inventory_snapshots(company_id,as_of,id);
CREATE TABLE IF NOT EXISTS inventory_lines (
 id INTEGER PRIMARY KEY, snapshot_id INTEGER NOT NULL REFERENCES inventory_snapshots(id) ON DELETE CASCADE,
 sku TEXT NOT NULL, name TEXT NOT NULL, category TEXT NOT NULL, unit TEXT NOT NULL, lagerort TEXT NOT NULL,
 original_stock TEXT NOT NULL, original_cost TEXT NOT NULL, original_price TEXT NOT NULL,
 quantity TEXT NOT NULL, valuation_price TEXT NOT NULL, track_stock INTEGER NOT NULL, active INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_inventory_lines_snapshot ON inventory_lines(snapshot_id,id);
CREATE TABLE IF NOT EXISTS invoices (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 kind TEXT NOT NULL CHECK(kind IN ('invoice','quote','credit')),
 number TEXT NOT NULL, customer_id INTEGER REFERENCES customers(id) ON DELETE SET NULL,
 customer_snapshot TEXT NOT NULL DEFAULT '{}', company_snapshot TEXT NOT NULL DEFAULT '{}',
 invoice_date TEXT NOT NULL, service_date TEXT NOT NULL DEFAULT '', due_date TEXT NOT NULL,
 currency TEXT NOT NULL DEFAULT 'CHF', status TEXT NOT NULL DEFAULT 'draft',
 notes TEXT NOT NULL DEFAULT '', subject TEXT NOT NULL DEFAULT '', discount TEXT NOT NULL DEFAULT '0',
 subtotal TEXT NOT NULL DEFAULT '0.00', tax_total TEXT NOT NULL DEFAULT '0.00',
 total TEXT NOT NULL DEFAULT '0.00', paid_total TEXT NOT NULL DEFAULT '0.00',
 tax_breakdown TEXT NOT NULL DEFAULT '{}', pdf_file TEXT NOT NULL DEFAULT '',
 pdf_sha256 TEXT NOT NULL DEFAULT '', issued_at TEXT NOT NULL DEFAULT '',
 parent_id INTEGER DEFAULT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(company_id, number)
);
CREATE TABLE IF NOT EXISTS invoice_lines (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
 item_id INTEGER REFERENCES items(id) ON DELETE SET NULL,
 position INTEGER NOT NULL, description TEXT NOT NULL,
 qty TEXT NOT NULL, unit TEXT NOT NULL DEFAULT 'Stk.',
 price TEXT NOT NULL, tax_rate TEXT NOT NULL, tax_mode TEXT NOT NULL DEFAULT 'taxable', discount TEXT NOT NULL DEFAULT '0',
 line_net TEXT NOT NULL DEFAULT '0.00'
);
CREATE TABLE IF NOT EXISTS payments (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
 paid_at TEXT NOT NULL, amount TEXT NOT NULL, method TEXT NOT NULL DEFAULT 'Bank',
 note TEXT NOT NULL DEFAULT '', created_at TEXT DEFAULT CURRENT_TIMESTAMP,
 reversed_at TEXT NOT NULL DEFAULT '', reversed_by INTEGER, reversal_note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS reminders (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
 level INTEGER NOT NULL, sent_at TEXT NOT NULL, note TEXT NOT NULL DEFAULT '',
 balance_at TEXT NOT NULL DEFAULT '', pdf_file TEXT NOT NULL DEFAULT '', pdf_sha256 TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recurrings (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 source_invoice_id INTEGER NOT NULL REFERENCES invoices(id) ON DELETE CASCADE,
 interval_months INTEGER NOT NULL DEFAULT 1, next_date TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1, UNIQUE(company_id, source_invoice_id)
);
CREATE TABLE IF NOT EXISTS bank_transactions (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 fingerprint TEXT NOT NULL, source TEXT NOT NULL, account_iban TEXT NOT NULL,
 value_date TEXT NOT NULL, amount TEXT NOT NULL, currency TEXT NOT NULL,
 bank_reference TEXT NOT NULL DEFAULT '', payment_reference TEXT NOT NULL DEFAULT '',
 debtor TEXT NOT NULL DEFAULT '', message TEXT NOT NULL DEFAULT '', import_name TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','matched','ignored')),
 payment_id INTEGER REFERENCES payments(id) ON DELETE SET NULL,
 ignore_reason TEXT NOT NULL DEFAULT '', imported_at TEXT DEFAULT CURRENT_TIMESTAMP,
 UNIQUE(company_id, fingerprint)
);
CREATE INDEX IF NOT EXISTS ix_bank_company_status ON bank_transactions(company_id, status, value_date);
CREATE TABLE IF NOT EXISTS stock_movements (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 item_id INTEGER NOT NULL REFERENCES items(id) ON DELETE CASCADE,
 invoice_id INTEGER REFERENCES invoices(id) ON DELETE SET NULL,
 quantity TEXT NOT NULL, note TEXT NOT NULL, at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS winoffice_sources (
 id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, record_id INTEGER NOT NULL, original_number TEXT NOT NULL,
 source_json TEXT NOT NULL, imported_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS activity (
 id INTEGER PRIMARY KEY, company_id INTEGER REFERENCES companies(id) ON DELETE CASCADE,
 user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
 action TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS ix_cust_company ON customers(company_id, name);
CREATE INDEX IF NOT EXISTS ix_items_company ON items(company_id, name);
CREATE INDEX IF NOT EXISTS ix_invoices_company ON invoices(company_id, invoice_date);
CREATE INDEX IF NOT EXISTS ix_payments_company ON payments(company_id, invoice_id);
CREATE INDEX IF NOT EXISTS ix_lines_company ON invoice_lines(company_id, invoice_id);
"""


def db_connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path), timeout=15)
    con.row_factory = sqlite3.Row
    con.execute('PRAGMA foreign_keys=ON')
    con.execute('PRAGMA busy_timeout=15000')
    return con


def initialize(path):
    con = db_connect(path)
    try:
        con.executescript(SCHEMA)
        # SQLite erweitert vorhandene Installationen additiv, ohne Belege zu loeschen.
        extra_columns = {
            'users': {'session_nonce': "TEXT NOT NULL DEFAULT ''",
                      'restricted_company_id': 'INTEGER DEFAULT NULL',
                      'can_create_company': 'INTEGER NOT NULL DEFAULT 0',
                      'invited_from_company_id': 'INTEGER DEFAULT NULL',
                      'global_company_role': "TEXT NOT NULL DEFAULT '' CHECK(global_company_role IN ('','viewer','editor','admin'))",
                      'can_reset_passwords': 'INTEGER NOT NULL DEFAULT 0 CHECK(can_reset_passwords IN (0,1))'},
            'inventory_snapshots': {'type_scope': "TEXT NOT NULL DEFAULT '[\"product\"]'", 'previous_id': 'INTEGER', 'default_reduction': "TEXT NOT NULL DEFAULT '0'"},
            'inventory_lines': {'kind': "TEXT NOT NULL DEFAULT 'product'", 'included': 'INTEGER NOT NULL DEFAULT 1', 'reduction': "TEXT NOT NULL DEFAULT '0'", 'review': "TEXT NOT NULL DEFAULT ''", 'reviewed': 'INTEGER NOT NULL DEFAULT 0'},
            'customers': {'payment_days': 'INTEGER NOT NULL DEFAULT 0'},
            'items': {'reorder_point': "TEXT NOT NULL DEFAULT '5'", **{k: "TEXT NOT NULL DEFAULT ''" for k in ('unit','lagerort','product_group','barcode','manufacturer','internal_note')}},
            'invoice_lines': {'sku': "TEXT NOT NULL DEFAULT ''", 'free_text': "TEXT NOT NULL DEFAULT ''"},
            'invoices': {'order_number': "TEXT NOT NULL DEFAULT ''", 'removed_at': "TEXT NOT NULL DEFAULT ''", 'subject': "TEXT NOT NULL DEFAULT ''", 'layout_snapshot': "TEXT NOT NULL DEFAULT ''", 'layout_name': "TEXT NOT NULL DEFAULT ''" },
            'companies': {
                'archived_at': "TEXT NOT NULL DEFAULT ''",
                'invoice_direct_issue': 'INTEGER NOT NULL DEFAULT 0',
                'invoice_allow_edit': 'INTEGER NOT NULL DEFAULT 0',
                'invoice_allow_remove': 'INTEGER NOT NULL DEFAULT 0',
                'template_logo_path': "TEXT NOT NULL DEFAULT ''",
                'template_sender_mode': "TEXT NOT NULL DEFAULT 'inherit'",
                **{'template_sender_'+k: "TEXT NOT NULL DEFAULT ''" for k in ('name','street','building','zip','city','country','email','phone')},
                'business_type': "TEXT NOT NULL DEFAULT 'company'",
                'quote_prefix': "TEXT NOT NULL DEFAULT 'OF'",
                'credit_prefix': "TEXT NOT NULL DEFAULT 'GS'",
                'number_padding': 'INTEGER NOT NULL DEFAULT 5',
                'qr_reference_type': "TEXT NOT NULL DEFAULT 'AUTO'",
                'qr_message': "TEXT NOT NULL DEFAULT '{number}'",
                'template_header_layout': "TEXT NOT NULL DEFAULT 'standard'",
                'template_title_size': 'INTEGER NOT NULL DEFAULT 26',
                'template_density': "TEXT NOT NULL DEFAULT 'normal'",
                'template_show_service_date': 'INTEGER NOT NULL DEFAULT 1',
                'template_show_tax_breakdown': 'INTEGER NOT NULL DEFAULT 1',
                'template_show_payment_terms': 'INTEGER NOT NULL DEFAULT 1',
                'template_show_customer_email': 'INTEGER NOT NULL DEFAULT 0',
                'default_invoice_notes': "TEXT NOT NULL DEFAULT ''",
                'template_table_style': "TEXT NOT NULL DEFAULT 'lines'",
                'template_logo_size': 'INTEGER NOT NULL DEFAULT 110',
                'template_logo_x_mm': "TEXT NOT NULL DEFAULT '15'",
                'template_logo_y_mm': "TEXT NOT NULL DEFAULT '16'",
                'template_logo_height_mm': "TEXT NOT NULL DEFAULT '19'",
                'template_logo_fit': "TEXT NOT NULL DEFAULT 'contain'",
                'template_body_size': 'INTEGER NOT NULL DEFAULT 9',
                'template_show_page_numbers': 'INTEGER NOT NULL DEFAULT 1',
                'designer_enabled': 'INTEGER NOT NULL DEFAULT 0',
                'designer_layout': "TEXT NOT NULL DEFAULT ''",
                'app_logo_path': "TEXT NOT NULL DEFAULT ''",
                'pdf_show_draft_mark': 'INTEGER NOT NULL DEFAULT 1',
            },
            'payments': {
                'reversed_at': "TEXT NOT NULL DEFAULT ''",
                'reversed_by': 'INTEGER',
                'reversal_note': "TEXT NOT NULL DEFAULT ''",
            },
            'reminders': {
                'balance_at': "TEXT NOT NULL DEFAULT ''",
                'pdf_file': "TEXT NOT NULL DEFAULT ''",
                'pdf_sha256': "TEXT NOT NULL DEFAULT ''",
            },
        }
        for table, columns in extra_columns.items():
            existing = {row['name'] for row in con.execute(f'PRAGMA table_info({table})')}
            for field, declaration in columns.items():
                if field not in existing:
                    con.execute(f'ALTER TABLE {table} ADD COLUMN {field} {declaration}')
        con.execute('CREATE TABLE IF NOT EXISTS company_id_counter (id INTEGER PRIMARY KEY CHECK(id=1),last_id INTEGER NOT NULL)')
        con.execute('INSERT OR IGNORE INTO company_id_counter VALUES(1,0)')
        con.execute('UPDATE company_id_counter SET last_id=MAX(last_id,(SELECT COALESCE(MAX(id),0) FROM companies)) WHERE id=1')
        con.execute('''CREATE TABLE IF NOT EXISTS invoice_revisions (id INTEGER PRIMARY KEY, company_id INTEGER NOT NULL REFERENCES companies(id), invoice_id INTEGER NOT NULL REFERENCES invoices(id), snapshot TEXT NOT NULL, pdf_file TEXT NOT NULL, pdf_sha256 TEXT NOT NULL, created_at TEXT DEFAULT CURRENT_TIMESTAMP, user_id INTEGER)''')
        con.execute('PRAGMA user_version=18')
        con.execute('PRAGMA journal_mode=WAL')
        con.commit()
    finally:
        con.close()


@contextmanager
def transaction(path, write=False):
    con = db_connect(path)
    try:
        if write:
            con.execute('BEGIN IMMEDIATE')
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()


def one(con, sql, args=()):
    return con.execute(sql, args).fetchone()


def allrows(con, sql, args=()):
    return con.execute(sql, args).fetchall()


def next_user_id(con):
    """Reserve a never-before-issued ID inside an IMMEDIATE write transaction."""
    last=con.execute('SELECT last_id FROM user_id_counter WHERE id=1').fetchone()[0]
    maximum=con.execute('SELECT COALESCE(MAX(id),0) FROM users').fetchone()[0]
    nxt=max(last,maximum)+1
    con.execute('UPDATE user_id_counter SET last_id=? WHERE id=1',(nxt,))
    return nxt


def audit(con, company_id, user_id, action, detail=''):
    con.execute('INSERT INTO activity(company_id,user_id,action,detail) VALUES(?,?,?,?)',
                (company_id, user_id, action, str(detail)[:300]))


def next_company_id(con):
    con.execute('UPDATE company_id_counter SET last_id=MAX(last_id,(SELECT COALESCE(MAX(id),0) FROM companies))+1 WHERE id=1')
    return con.execute('SELECT last_id FROM company_id_counter WHERE id=1').fetchone()[0]
