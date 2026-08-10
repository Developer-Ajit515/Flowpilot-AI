from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_request_user_agent
from app.core.permissions import permissions_for_role
from app.db.session import get_db
from app.models.organization import OrganizationMember
from app.models.user import User
from app.schemas.auth import (
    LoginRequest,
    MembershipWithOrg,
    MeResponse,
    OrganizationOut,
    PasswordResetConfirm,
    PasswordResetRequest,
    RefreshRequest,
    RegisterRequest,
    TokenPair,
    UserOut,
)
from app.schemas.common import MessageResponse
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=TokenPair, status_code=201)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
    user_agent: str | None = Depends(get_request_user_agent),
):
    user, _org = auth_service.register(
        db,
        email=data.email,
        password=data.password,
        full_name=data.full_name,
        organization_name=data.organization_name,
    )
    _user, access, refresh, expires_in = auth_service.login(
        db, email=data.email, password=data.password, user_agent=user_agent
    )
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)


@router.post("/login", response_model=TokenPair)
def login(
    data: LoginRequest,
    db: Session = Depends(get_db),
    user_agent: str | None = Depends(get_request_user_agent),
):
    _user, access, refresh, expires_in = auth_service.login(
        db, email=data.email, password=data.password, user_agent=user_agent
    )
    return TokenPair(access_token=access, refresh_token=refresh, expires_in=expires_in)


@router.post("/refresh", response_model=TokenPair)
def refresh(
    data: RefreshRequest,
    db: Session = Depends(get_db),
    user_agent: str | None = Depends(get_request_user_agent),
):
    _user, access, refresh_token, expires_in = auth_service.refresh_tokens(
        db, refresh_token=data.refresh_token, user_agent=user_agent
    )
    return TokenPair(access_token=access, refresh_token=refresh_token, expires_in=expires_in)


@router.post("/logout", response_model=MessageResponse)
def logout(data: RefreshRequest, db: Session = Depends(get_db)):
    auth_service.logout(db, refresh_token=data.refresh_token)
    return MessageResponse(message="Logged out")


@router.get("/me", response_model=MeResponse)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = db.scalars(
        select(OrganizationMember)
        .where(OrganizationMember.user_id == user.id)
        .options(selectinload(OrganizationMember.organization))
    ).all()
    return MeResponse(
        user=UserOut.model_validate(user),
        memberships=[
            MembershipWithOrg(
                id=m.id,
                organization_id=m.organization_id,
                role=m.role,
                title=m.title,
                client_id=m.client_id,
                organization=OrganizationOut.model_validate(m.organization),
                permissions=permissions_for_role(m.role),
            )
            for m in memberships
        ],
    )


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(data: PasswordResetRequest, db: Session = Depends(get_db)):
    auth_service.request_password_reset(db, email=data.email)
    # Always the same response — no account enumeration.
    return MessageResponse(message="If that email exists, a reset link has been sent")


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(data: PasswordResetConfirm, db: Session = Depends(get_db)):
    auth_service.confirm_password_reset(db, token=data.token, new_password=data.new_password)
    return MessageResponse(message="Password updated. Please log in again.")
