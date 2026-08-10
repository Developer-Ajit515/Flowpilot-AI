"""Organization and member management."""
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import Membership
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.core.permissions import Role
from app.core.security import hash_password
from app.models.organization import Organization, OrganizationMember
from app.models.user import User
from app.schemas.misc import MemberInvite
from app.services import audit_service


def get_organization(db: Session, membership: Membership) -> Organization:
    org = db.get(Organization, membership.organization_id)
    if org is None:
        raise NotFoundError("Organization not found")
    return org


def list_members(db: Session, membership: Membership) -> list[dict]:
    rows = db.execute(
        select(OrganizationMember, User)
        .join(User, OrganizationMember.user_id == User.id)
        .where(OrganizationMember.organization_id == membership.organization_id)
        .order_by(User.full_name)
    ).all()
    return [
        {
            "id": member.id,
            "user_id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": member.role,
            "title": member.title,
            "client_id": member.client_id,
        }
        for member, user in rows
    ]


def invite_member(db: Session, membership: Membership, data: MemberInvite) -> dict:
    if data.role == Role.CLIENT.value and data.client_id is None:
        raise BadRequestError("client_id is required when inviting a client member")

    email = data.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(
            email=email, full_name=data.full_name, hashed_password=hash_password(data.password)
        )
        db.add(user)
        db.flush()
    existing = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == membership.organization_id,
            OrganizationMember.user_id == user.id,
        )
    )
    if existing is not None:
        raise ConflictError("This user is already a member of the organization")
    member = OrganizationMember(
        organization_id=membership.organization_id,
        user_id=user.id,
        role=data.role,
        client_id=data.client_id,
    )
    db.add(member)
    db.flush()
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="member.invited",
        resource_type="member",
        resource_id=member.id,
        meta={"email": email, "role": data.role},
    )
    return {
        "id": member.id,
        "user_id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": member.role,
        "title": member.title,
        "client_id": member.client_id,
    }


def change_role(db: Session, membership: Membership, member_id: uuid.UUID, new_role: str) -> None:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == membership.organization_id,
        )
    )
    if member is None:
        raise NotFoundError("Member not found")
    if member.role == Role.OWNER.value:
        raise ForbiddenError("The owner's role cannot be changed")
    old_role = member.role
    member.role = new_role
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="member.role_changed",
        resource_type="member",
        resource_id=member.id,
        meta={"from": old_role, "to": new_role},
    )


def remove_member(db: Session, membership: Membership, member_id: uuid.UUID) -> None:
    member = db.scalar(
        select(OrganizationMember).where(
            OrganizationMember.id == member_id,
            OrganizationMember.organization_id == membership.organization_id,
        )
    )
    if member is None:
        raise NotFoundError("Member not found")
    if member.role == Role.OWNER.value:
        raise ForbiddenError("The owner cannot be removed")
    audit_service.record(
        db,
        organization_id=membership.organization_id,
        actor_id=membership.user.id,
        actor_label=membership.actor_label,
        action="member.removed",
        resource_type="member",
        resource_id=member.id,
    )
    db.delete(member)
