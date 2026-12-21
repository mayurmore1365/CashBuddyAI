from datetime import timedelta
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import get_client_ip, rate_limit_dependency
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_secret_token,
    utcnow,
    verify_password,
)
from app.models.finance import FinancialAccount
from app.models.user import (
    PasswordResetToken,
    RefreshToken,
    User,
    UserPreference,
    UserProfile,
)
from app.schemas.auth import (
    AuthTokensResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserOut,
)
from app.services.audit_service import log_event
from app.services.email_service import send_password_reset_email
from app.utils.defaults import DEFAULT_ESSENTIAL_CATEGORIES, DEFAULT_HEALTH_SCORE_WEIGHTS

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _ensure_utc(dt):
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=utcnow().tzinfo)
    return dt


def _issue_session_tokens(db: Session, user: User, request: Request, family_id: Optional[UUID] = None) -> AuthTokensResponse:
    access_token = create_access_token(user.id, role=user.role)
    raw_refresh = generate_opaque_token(48)
    refresh_hash = hash_secret_token(raw_refresh)
    rt = RefreshToken(
        user_id=user.id,
        token_hash=refresh_hash,
        user_agent=request.headers.get("user-agent", "")[:300],
        ip_address=get_client_ip(request),
        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
    )
    if family_id:
        rt.family_id = family_id
    db.add(rt)
    db.commit()
    db.refresh(user)
    return AuthTokensResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserOut.model_validate(user),
    )


@router.post("/register", response_model=AuthTokensResponse, status_code=status.HTTP_201_CREATED, dependencies=[Depends(rate_limit_dependency("register", 10, 300))])
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    if payload.password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    email = payload.email.lower().strip()
    existing = db.query(User).filter(User.email == email).first()
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    now = utcnow()
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        is_email_verified=True,
        is_active=True,
        last_login_at=now,
    )
    db.add(user)
    db.flush()
    db.add(UserProfile(user_id=user.id, currency="INR", locale="en-IN"))
    db.add(
        UserPreference(
            user_id=user.id,
            essential_categories=DEFAULT_ESSENTIAL_CATEGORIES,
            health_score_weights=DEFAULT_HEALTH_SCORE_WEIGHTS,
        )
    )
    db.add(
        FinancialAccount(
            user_id=user.id,
            name="Primary Account",
            account_type="bank",
            currency="INR",
            is_default=True,
        )
    )
    log_event(db, "auth.register", user_id=user.id, ip_address=get_client_ip(request), user_agent=request.headers.get("user-agent"))
    db.commit()

    return _issue_session_tokens(db, user, request)


@router.post("/login", response_model=AuthTokensResponse, dependencies=[Depends(rate_limit_dependency("login", 12, 300))])
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your account has been deactivated.")

    user.last_login_at = utcnow()
    log_event(db, "auth.login", user_id=user.id, ip_address=get_client_ip(request), user_agent=request.headers.get("user-agent"))
    db.commit()
    return _issue_session_tokens(db, user, request)


@router.post("/refresh", response_model=AuthTokensResponse)
def refresh_tokens(payload: RefreshTokenRequest, request: Request, db: Session = Depends(get_db)):
    token_hash = hash_secret_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if not stored:
        raise HTTPException(status_code=401, detail="Invalid refresh token.")

    now = utcnow()
    if stored.revoked_at is not None:
        # Refresh token reuse detected — revoke entire family!
        db.query(RefreshToken).filter(RefreshToken.family_id == stored.family_id, RefreshToken.revoked_at.is_(None)).update(
            {"revoked_at": now}
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token has been revoked. Please log in again.")

    if _ensure_utc(stored.expires_at) < now:
        stored.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Refresh token expired. Please log in again.")

    user = db.query(User).filter(User.id == stored.user_id).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="User not found or inactive.")

    # Rotate refresh token
    stored.revoked_at = now
    db.commit()
    return _issue_session_tokens(db, user, request, family_id=stored.family_id)


@router.post("/logout")
def logout(payload: LogoutRequest, request: Request, db: Session = Depends(get_db)):
    if payload.refresh_token:
        token_hash = hash_secret_token(payload.refresh_token)
        stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
        if stored and not stored.revoked_at:
            stored.revoked_at = utcnow()
            log_event(db, "auth.logout", user_id=stored.user_id, ip_address=get_client_ip(request))
            db.commit()
    return {"message": "Logged out successfully."}


@router.post("/logout-all")
def logout_all_devices(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utcnow()
    revoked = (
        db.query(RefreshToken)
        .filter(RefreshToken.user_id == current_user.id, RefreshToken.revoked_at.is_(None))
        .update({"revoked_at": now})
    )
    log_event(db, "auth.logout_all", user_id=current_user.id, ip_address=get_client_ip(request), metadata={"revoked_sessions": revoked})
    db.commit()
    return {"message": "All active sessions have been revoked.", "revoked_count": revoked}


@router.get("/sessions")
def list_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = utcnow()
    sessions = (
        db.query(RefreshToken)
        .filter(
            RefreshToken.user_id == current_user.id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now,
        )
        .order_by(RefreshToken.created_at.desc())
        .all()
    )
    return [
        {
            "id": str(s.id),
            "user_agent": s.user_agent or "Unknown device",
            "ip_address": s.ip_address or "Unknown",
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
        }
        for s in sessions
    ]


@router.post("/forgot-password", dependencies=[Depends(rate_limit_dependency("forgot_pw", 5, 300))])
async def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = db.query(User).filter(User.email == email).first()
    generic = {"message": "If an account exists for that email, a password reset link has been sent."}
    if not user:
        return generic

    raw_token = generate_opaque_token(36)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_secret_token(raw_token),
            expires_at=utcnow() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES),
        )
    )
    log_event(db, "auth.forgot_password", user_id=user.id, ip_address=get_client_ip(request))
    db.commit()

    reset_link = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
    delivered, status_str = await send_password_reset_email(email, user.full_name, reset_link)
    resp = dict(generic)
    resp["email_delivered"] = delivered
    resp["email_provider_status"] = status_str
    if settings.ALLOW_DEV_RESET_PREVIEW and not settings.is_production and not delivered:
        resp["dev_reset_token_preview"] = raw_token
    return resp


@router.post("/reset-password", dependencies=[Depends(rate_limit_dependency("reset_pw", 10, 300))])
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="Passwords do not match.")

    token_hash = hash_secret_token(payload.token)
    rec = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash, PasswordResetToken.is_used.is_(False))
        .first()
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or already used password reset token.")

    now = utcnow()
    if _ensure_utc(rec.expires_at) < now:
        raise HTTPException(status_code=400, detail="Password reset link has expired.")

    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Account not found.")

    user.password_hash = hash_password(payload.new_password)
    rec.is_used = True
    rec.used_at = now
    # Revoke all active refresh tokens on password reset
    db.query(RefreshToken).filter(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)).update({"revoked_at": now})
    log_event(db, "auth.reset_password", user_id=user.id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Password reset successfully. Please log in with your new password."}


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.new_password != payload.confirm_password:
        raise HTTPException(status_code=400, detail="New passwords do not match.")
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    current_user.password_hash = hash_password(payload.new_password)
    log_event(db, "auth.change_password", user_id=current_user.id, ip_address=get_client_ip(request))
    db.commit()
    return {"message": "Password updated successfully."}


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)
