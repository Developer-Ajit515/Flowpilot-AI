"""FastAPI dependencies: authentication, tenancy, and RBAC enforcement.

Tenant isolation model
----------------------
Every org-scoped endpoint depends on `get_current_membership`, which
resolves the organization from the `X-Organization-Id` header and
verifies the authenticated user actually belongs to it. Services then
filter every query by `membership.organization_id`. A user can never
reach another organization's rows because the org id used in queries is
taken from the verified membership — never from the request body.
"""
import uuid
from dataclasses import dataclass

import structlog
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import BadRequestError, ForbiddenError, UnauthorizedError
from app.core.permissions import Permission, Role, role_has_permission
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.organization import OrganizationMember
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise UnauthorizedError("Not authenticated")
    payload = decode_access_token(credentials.credentials)
    user = db.get(User, uuid.UUID(payload["sub"]))
    if user is None or not user.is_active:
        raise UnauthorizedError("Account unavailable")
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return user


@dataclass
class Membership:
    user: User
    organization_id: uuid.UUID
    role: Role
    client_id: uuid.UUID | None
    membership_id: uuid.UUID

    def has(self, permission: Permission) -> bool:
        return role_has_permission(self.role, permission)

    @property
    def actor_label(self) -> str:
        return f"{self.user.full_name} <{self.user.email}>"


def get_current_membership(
    x_organization_id: str | None = Header(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Membership:
    if not x_organization_id:
        raise BadRequestError("Missing X-Organization-Id header")
    try:
        org_id = uuid.UUID(x_organization_id)
    except ValueError as exc:
        raise BadRequestError("Invalid X-Organization-Id header") from exc
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == org_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if member is None:
        # 403 (not 404): the caller is authenticated but not a member.
        raise ForbiddenError("You are not a member of this organization")
    structlog.contextvars.bind_contextvars(organization_id=str(org_id))
    return Membership(
        user=user,
        organization_id=org_id,
        role=Role(member.role),
        client_id=member.client_id,
        membership_id=member.id,
    )


def require_permission(permission: Permission):
    def checker(membership: Membership = Depends(get_current_membership)) -> Membership:
        if not membership.has(permission):
            raise ForbiddenError(f"Missing permission: {permission.value}")
        return membership

    return checker


def get_request_user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")
