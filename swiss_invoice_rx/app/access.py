"""Effective access: explicit company assignments plus optional global role.

Global rights do not create or delete memberships. Removing them restores the
previous assignments. Only the installation administrator may grant them.
"""
from .db import allrows
from .workspaces import ROLES

ROLE_LABELS = {'': 'Kein Zugriff', 'viewer': 'Lesen', 'editor': 'Bearbeiten', 'admin': 'Geschäftsleitung'}


def effective_companies(con, user, include_archived=False):
    global_role = user.get('global_company_role', '')
    if user.get('can_create_company') or not user.get('active', 1):
        return []
    rows = allrows(con, '''SELECT c.*,m.role AS assigned_role FROM companies c
        LEFT JOIN memberships m ON m.company_id=c.id AND m.user_id=?
          AND (? IS NULL OR c.id=?)
        WHERE (?=1 OR c.archived_at='') AND (m.role IS NOT NULL OR ?<>'')
        ORDER BY c.name COLLATE NOCASE,c.id''', (user['id'],user.get('restricted_company_id'),
        user.get('restricted_company_id'),int(include_archived),global_role))
    result = []
    for row in rows:
        company = dict(row)
        assigned = company['assigned_role'] or ''
        role = max((assigned,global_role),key=lambda r:ROLES.get(r,-1))
        if role in ROLES:
            company['role'] = role
            company['global_access'] = ROLES.get(global_role,-1)>ROLES.get(assigned,-1)
            result.append(company)
    return result


def central_access(user):
    return bool(user.get('is_superadmin') or user.get('global_company_role')=='admin')


def protected_account(user):
    return bool(user.get('is_superadmin') or user.get('global_company_role') or user.get('can_reset_passwords'))


def password_reset_allowed(actor, target):
    if actor['id']==target['id'] or target.get('is_superadmin'):
        return False
    return bool(actor.get('is_superadmin') or (actor.get('global_company_role')=='admin'
                and actor.get('can_reset_passwords') and not protected_account(target)))
