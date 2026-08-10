"""Registration, login, token refresh with rotation, password reset."""
import re
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.permissions import Role
from app.core.security import (
    create_access_token,
    generate_action_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db.base import utcnow
from app.models.organization import Organization, OrganizationMember, Subscription
from app.models.user import RefreshToken, User, UserActionToken
from app.services import audit_service


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "org"
    return slug[:60]


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    n = 1
    while db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        n += 1
        slug = f"{base}-{n}"
    return slug


def register(db: Session, *, email: str, password: str, full_name: str, organization_name: str):
    email = email.lower().strip()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ConflictError("An account with this email already exists")

    user = User(email=email, hashed_password=hash_password(password), full_name=full_name)
    org = Organization(name=organization_name, slug=_unique_slug(db, organization_name))
    db.add_all([user, org])
    db.flush()
    membership = OrganizationMember(organization_id=org.id, user_id=user.id, role=Role.OWNER.value)
    subscription = Subscription(organization_id=org.id, plan="starter", status="active")
    db.add_all([membership, subscription])

    # Email verification architecture: token is generated and stored; an
    # email provider integration (see app/services/email_provider.py)
    # delivers it. Verification is not required to log in during development.
    verify_token = generate_action_token()
    db.add(
        UserActionToken(
            user_id=user.id,
            purpose="email_verify",
            token_hash=hash_refresh_token(verify_token),
            expires_at=utcnow() + timedelta(days=3),
            created_at=utcnow(),
        )
    )
    audit_service.record(
        db,
        organization_id=org.id,
        actor_id=user.id,
        actor_label=email,
        action="user.registered",
        resource_type="user",
        resource_id=user.id,
    )
    db.flush()
    return user, org


def _issue_tokens(db: Session, user: User, *, family_id: uuid.UUID | None = None, user_agent: str | None = None):
    settings = get_settings()
    refresh_raw = generate_refresh_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_raw),
            family_id=family_id or uuid.uuid4(),
            expires_at=utcnow() + timedelta(days=settings.refresh_token_expire_days),
            created_at=utcnow(),
            user_agent=(user_agent or "")[:400] or None,
        )
    )
    access = create_access_token(str(user.id))
    return access, refresh_raw, settings.access_token_expire_minutes * 60


def login(db: Session, *, email: str, password: str, user_agent: str | None = None):
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    # verify_password against a dummy hash on unknown users keeps timing uniform
    if user is None:
        verify_password(password, hash_password("timing-equalizer"))
        raise UnauthorizedError("Invalid email or password")
    if not verify_password(password, user.hashed_password):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("This account has been deactivated")
    user.last_login_at = utcnow()
    access, refresh_raw, expires_in = _issue_tokens(db, user, user_agent=user_agent)
    return user, access, refresh_raw, expires_in


def refresh_tokens(db: Session, *, refresh_token: str, user_agent: str | None = None):
    """Rotate a refresh token. Reuse of a rotated token revokes the family."""
    token_hash = hash_refresh_token(refresh_token)
    record = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    if record is None:
        raise UnauthorizedError("Invalid refresh token")
    now = utcnow()
    expires_at = record.expires_at
    if expires_at.tzinfo is None:  # SQLite loses tzinfo
        from datetime import timezone

        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if record.revoked_at is not None or expires_at < now:
        raise UnauthorizedError("Refresh token expired or revoked")
    if record.rotated_at is not None:
        # Token reuse detected -> revoke the whole family.
        family = db.scalars(
            select(RefreshToken).where(RefreshToken.family_id == record.family_id)
        ).all()
        for t in family:
            t.revoked_at = now
        # Commit immediately: the request will end with a 401 (rollback),
        # but the family revocation must survive.
        db.commit()
        raise UnauthorizedError("Refresh token reuse detected; session revoked")

    record.rotated_at = now
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Account unavailable")
    access, refresh_raw, expires_in = _issue_tokens(
        db, user, family_id=record.family_id, user_agent=user_agent
    )
    return user, access, refresh_raw, expires_in


def logout(db: Session, *, refresh_token: str) -> None:
    record = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(refresh_token))
    )
    if record is not None:
        record.revoked_at = utcnow()


def request_password_reset(db: Session, *, email: str) -> str | None:
    """Returns the raw token so the email provider can deliver it.

    The API endpoint never returns the token to the caller — it always
    responds with a generic message to avoid account enumeration.
    """
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None:
        return None
    token = generate_action_token()
    db.add(
        UserActionToken(
            user_id=user.id,
            purpose="password_reset",
            token_hash=hash_refresh_token(token),
            expires_at=utcnow() + timedelta(hours=2),
            created_at=utcnow(),
        )
    )
    return token


def confirm_password_reset(db: Session, *, token: str, new_password: str) -> None:
    record = db.scalar(
        select(UserActionToken).where(
            UserActionToken.token_hash == hash_refresh_token(token),
            UserActionToken.purpose == "password_reset",
        )
    )
    now = utcnow()
    if record is None or record.used_at is not None:
        raise UnauthorizedError("Invalid or expired reset token")
    expires_at = record.expires_at
    if expires_at.tzinfo is None:
        from datetime import timezone

        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise UnauthorizedError("Invalid or expired reset token")
    user = db.get(User, record.user_id)
    if user is None:
        raise UnauthorizedError("Invalid or expired reset token")
    user.hashed_password = hash_password(new_password)
    record.used_at = now
    # Revoke all sessions after a password reset.
    for t in db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id)).all():
        t.revoked_at = now
