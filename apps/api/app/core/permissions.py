"""Role-based access control.

Roles are per-organization (a user can be Owner of org A and Employee of
org B). Permissions are declared centrally here and enforced in API
dependencies and service-layer checks — never only on the frontend, and
never by the LLM (AI tools re-check permissions independently).
"""
from enum import StrEnum


class Role(StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MANAGER = "manager"
    EMPLOYEE = "employee"
    CLIENT = "client"


class Permission(StrEnum):
    # Organization
    ORG_MANAGE = "org:manage"
    ORG_BILLING = "org:billing"
    MEMBERS_MANAGE = "members:manage"
    AUDIT_VIEW = "audit:view"
    # CRM
    LEADS_READ = "leads:read"
    LEADS_WRITE = "leads:write"
    CLIENTS_READ = "clients:read"
    CLIENTS_WRITE = "clients:write"
    # Projects
    PROJECTS_READ = "projects:read"
    PROJECTS_WRITE = "projects:write"
    TASKS_READ = "tasks:read"
    TASKS_WRITE = "tasks:write"
    # Finance
    INVOICES_READ = "invoices:read"
    INVOICES_WRITE = "invoices:write"
    # Documents
    DOCUMENTS_READ = "documents:read"
    DOCUMENTS_WRITE = "documents:write"
    # Analytics & AI
    ANALYTICS_VIEW = "analytics:view"
    AI_USE = "ai:use"
    AI_ACTIONS_APPROVE = "ai_actions:approve"
    AUTOMATION_MANAGE = "automation:manage"


_COMMON_INTERNAL: set[Permission] = {
    Permission.LEADS_READ,
    Permission.CLIENTS_READ,
    Permission.PROJECTS_READ,
    Permission.TASKS_READ,
    Permission.TASKS_WRITE,
    Permission.DOCUMENTS_READ,
    Permission.AI_USE,
}

ROLE_PERMISSIONS: dict[Role, set[Permission]] = {
    Role.OWNER: set(Permission),  # everything
    Role.ADMIN: set(Permission) - {Permission.ORG_BILLING},
    Role.MANAGER: _COMMON_INTERNAL
    | {
        Permission.LEADS_WRITE,
        Permission.CLIENTS_WRITE,
        Permission.PROJECTS_WRITE,
        Permission.INVOICES_READ,
        Permission.DOCUMENTS_WRITE,
        Permission.ANALYTICS_VIEW,
        Permission.AI_ACTIONS_APPROVE,
        Permission.AUTOMATION_MANAGE,
    },
    Role.EMPLOYEE: _COMMON_INTERNAL | {Permission.DOCUMENTS_WRITE},
    # Clients see only resources explicitly shared with them; the service
    # layer additionally filters by client linkage for this role.
    Role.CLIENT: {
        Permission.PROJECTS_READ,
        Permission.TASKS_READ,
        Permission.DOCUMENTS_READ,
        Permission.INVOICES_READ,
    },
}


def role_has_permission(role: Role | str, permission: Permission) -> bool:
    try:
        role = Role(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(role, set())


def permissions_for_role(role: Role | str) -> list[str]:
    try:
        role = Role(role)
    except ValueError:
        return []
    return sorted(p.value for p in ROLE_PERMISSIONS.get(role, set()))
