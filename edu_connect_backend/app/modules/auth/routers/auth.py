import asyncio
import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status, Body, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, func, select, update
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.core.audit import record_audit_event
from app.core.rate_limit import (
    CODE_LOOKUP_IP_LIMIT,
    CODE_LOOKUP_WINDOW_SECONDS,
    STUDENT_PIN_ATTEMPT_LIMIT,
    check_rate_limit,
    rate_key_part,
)
from app.core.rls import (
    set_auth_invite_code,
    set_auth_lookup_email,
    set_auth_user_id,
    set_pending_link_token,
    set_refresh_token_lookup,
    set_request_rls_context,
    set_student_pin_lookup,
)
from app.db.database import get_db
from app.modules.demo import refresh as demo_refresh
from app.modules.demo.access import DEMO_ROLE_ACCOUNTS, is_read_only_demo_user
from app.models import User, RefreshToken, UserRole
from app.core.security import (
    _DUMMY_BCRYPT_HASH,
    verify_password,
    verify_password_async,
    get_password_hash,
    get_password_hash_async,
    create_access_token_for_user,
    create_refresh_token,
    get_current_user,
    rotate_refresh_token
)

# Roles that can redeem an admin-issued activation / access-reset code.
ACCESS_CODE_ROLES = [UserRole.teacher, UserRole.secretary, UserRole.nurse, UserRole.canteen, UserRole.driver, UserRole.parent]
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["Authentication"])
TERMS_VERSION = "privacy-terms-2026-10-24"


async def _verify_pw(plain_password: str, hashed_password: str) -> bool:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return verify_password(plain_password, hashed_password)
    return await asyncio.to_thread(verify_password, plain_password, hashed_password)


async def _hash_pw(password: str) -> str:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return get_password_hash(password)
    return await asyncio.to_thread(get_password_hash, password)

def require_terms_accepted(accepted: bool):
    if not accepted:
        raise HTTPException(
            status_code=400,
            detail="Vous devez accepter la politique de confidentialite et les conditions d'utilisation.",
        )

def mark_terms_accepted(user: User):
    user.terms_accepted_at = datetime.now(timezone.utc)
    user.terms_version = TERMS_VERSION

class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)
    remember_device: bool = False

class SetPasswordRequest(BaseModel):
    email: EmailStr
    invite_code: str = Field(min_length=16, max_length=128)
    password: str = Field(min_length=8, max_length=128)
    terms_accepted: bool = False

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class SessionOut(BaseModel):
    family_id: str
    device_platform: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime

    model_config = {"from_attributes": True}


def _set_refresh_cookie(response: Response | None, refresh_token: str, *, persistent: bool) -> None:
    if response is None:
        return
    response.set_cookie(
        key="educonnect_refresh",
        value=refresh_token,
        max_age=settings.refresh_token_expire_days * 86400 if persistent else None,
        httponly=True,
        secure=settings.is_production,
        samesite="none" if settings.is_production else "lax",
        path="/auth",
    )


def _clear_refresh_cookie(response: Response | None) -> None:
    if response is None:
        return
    response.delete_cookie(
        key="educonnect_refresh",
        path="/auth",
        httponly=True,
        secure=settings.is_production,
        samesite="none" if settings.is_production else "lax",
    )


def _extract_origin(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlparse(value.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def _assert_cookie_csrf_origin(request: Request) -> None:
    """Block cross-site POSTs relying on the SameSite=None refresh cookie."""
    origin = _extract_origin(request.headers.get("origin")) or _extract_origin(request.headers.get("referer"))
    allowed = {o.rstrip("/").lower() for o in settings.allowed_cors_origins}
    if origin is None:
        if settings.is_production:
            raise HTTPException(status_code=403, detail="Origin header required for cookie-authenticated session requests.")
        return
    if allowed and origin not in allowed:
        raise HTTPException(status_code=403, detail="Cross-site session request blocked.")


def _session_metadata(request: Request) -> dict:
    return {
        "device_fingerprint": getattr(request.state, "device_fingerprint", None),
        "device_platform": getattr(request.state, "device_platform", None),
        "ip_address": getattr(request.state, "ip_address", None),
        "user_agent": request.headers.get("user-agent"),
    }


async def _enforce_session_limit(db: AsyncSession, user_id: str) -> None:
    max_families = max(settings.max_active_session_families, 1)
    families_res = await db.execute(
        select(RefreshToken.family_id, func.max(RefreshToken.created_at).label("last_created"))
        .where(RefreshToken.user_id == user_id)
        .group_by(RefreshToken.family_id)
        .order_by(func.max(RefreshToken.created_at).desc())
    )
    families = families_res.all()
    stale_family_ids = [family_id for family_id, _ in families[max_families:]]
    if stale_family_ids:
        await db.execute(
            delete(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.family_id.in_(stale_family_ids),
            )
        )


async def _audit_auth(
    db: AsyncSession,
    request: Request,
    *,
    action: str,
    user: User | None = None,
    school_id: str | None = None,
    status_code: int = 200,
    metadata: dict | None = None,
) -> None:
    await record_audit_event(
        db,
        action=action,
        actor=user,
        school_id=school_id,
        resource_type="auth",
        resource_id=user.id if user else None,
        method=request.method,
        path=request.url.path,
        status_code=status_code,
        ip_address=getattr(request.state, "ip_address", None),
        device_fingerprint=getattr(request.state, "device_fingerprint", None),
        device_platform=getattr(request.state, "device_platform", None),
        user_agent=request.headers.get("user-agent"),
        metadata=metadata,
    )

@router.post("/login", response_model=TokenResponse)
async def login(
    req: LoginRequest,
    request: Request,
    response: Response = None,
    db: AsyncSession = Depends(get_db),
):
    ip_address = getattr(request.state, "ip_address", "unknown")
    email = str(req.email).strip().lower()
    await check_rate_limit(f"login:ip:{ip_address}", limit=30, window_seconds=300)
    await check_rate_limit(f"login:email:{rate_key_part(email)}", limit=15, window_seconds=300)
    await check_rate_limit(f"login:{ip_address}:{email}", limit=10, window_seconds=300)

    await set_auth_lookup_email(db, email)
    result = await db.execute(select(User).where(func.lower(User.email) == email))
    user = result.scalar_one_or_none()

    if not user:
        await verify_password_async(req.password, _DUMMY_BCRYPT_HASH)
        await _audit_auth(
            db,
            request,
            action="auth.login_failed",
            status_code=401,
            metadata={"email": email, "reason": "unknown_email"},
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Identifiants incorrects.")

    await set_request_rls_context(
        db,
        school_id=user.school_id,
        is_system_admin=user.role == UserRole.system_admin,
    )

    if user.deactivated_at is not None:
        await _audit_auth(
            db,
            request,
            action="auth.login_deactivated",
            user=user,
            status_code=403,
        )
        await db.commit()
        raise HTTPException(
            status_code=403,
            detail={
                "code": "account_deactivated",
                "message": "Ce compte a ete desactive. Contactez l'administration de votre etablissement.",
            },
        )

    # Migration Check: password_hash IS NULL
    if user.password_hash is None:
        await _audit_auth(
            db,
            request,
            action="auth.password_setup_required",
            user=user,
            status_code=403,
        )
        await db.commit()
        raise HTTPException(
            status_code=403, 
            detail={"code": "password_setup_required", "message": "Veuillez définir votre mot de passe pour continuer."}
        )

    if not await _verify_pw(req.password, user.password_hash):
        await _audit_auth(
            db,
            request,
            action="auth.login_failed",
            user=user,
            status_code=401,
            metadata={"reason": "bad_password"},
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Identifiants incorrects.")

    # Issue Tokens
    family_id = str(uuid.uuid4())
    access_token = create_access_token_for_user(user)
    refresh_token = create_refresh_token(user.id, family_id)
    session_metadata = _session_metadata(request)
    existing_session_res = await db.execute(
        select(RefreshToken.id).where(RefreshToken.user_id == user.id).limit(1)
    )
    device_res = await db.execute(
        select(RefreshToken.id)
        .where(
            RefreshToken.user_id == user.id,
            RefreshToken.device_fingerprint == session_metadata.get("device_fingerprint"),
        )
        .limit(1)
    )
    should_alert_new_device = (
        existing_session_res.scalar_one_or_none() is not None
        and device_res.scalar_one_or_none() is None
    )

    # Save Refresh Token
    token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
    db_token = RefreshToken(
        school_id=user.school_id,
        user_id=user.id,
        token_hash=token_hash,
        family_id=family_id,
        **session_metadata,
        last_used_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    )
    db.add(db_token)
    if should_alert_new_device and user.school_id:
        from app.utils.notifications import create_notification

        await create_notification(
            db,
            user_id=user.id,
            title="Nouvelle connexion",
            content="Une connexion a ete detectee depuis un nouvel appareil.",
            type="SECURITY",
            school_id=user.school_id,
        )
    await _enforce_session_limit(db, user.id)
    await _audit_auth(db, request, action="auth.login_success", user=user)
    await db.commit()

    if req.remember_device:
        _set_refresh_cookie(response, refresh_token, persistent=True)
    else:
        _clear_refresh_cookie(response)

    return {"access_token": access_token, "refresh_token": refresh_token}

class DemoLoginRequest(BaseModel):
    role: Literal["principal", "teacher", "parent"]


@router.get("/demo")
async def demo_availability():
    """Lets the login page know whether to offer the public demo."""
    payload: dict[str, object] = {
        "enabled": settings.public_demo_enabled,
        "roles": list(DEMO_ROLE_ACCOUNTS),
    }
    if settings.public_demo_enabled and demo_refresh.last_refresh_error():
        if settings.is_production:
            payload["degraded"] = True
        else:
            payload["error"] = demo_refresh.last_refresh_error()
    return payload


@router.post("/demo-login", response_model=TokenResponse)
async def demo_login(
    req: DemoLoginRequest,
    request: Request,
    response: Response = None,
    db: AsyncSession = Depends(get_db),
):
    """Open a read-only session on the demo school, without an account."""
    if not settings.public_demo_enabled:
        raise HTTPException(status_code=404, detail="La démo n'est pas disponible.")
    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(f"demo_login:{ip_address}", limit=30, window_seconds=3600)

    email = DEMO_ROLE_ACCOUNTS[req.role]
    await set_auth_lookup_email(db, email)
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or user.deactivated_at is not None or user.password_hash is None or user.school_id is None:
        if await demo_refresh.ensure_demo_ready():
            rollback = getattr(db, "rollback", None)
            if callable(rollback):
                await rollback()
            await set_auth_lookup_email(db, email)
            user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or user.deactivated_at is not None or user.password_hash is None or user.school_id is None:
        raise HTTPException(status_code=503, detail="La démo est en cours de préparation. Réessayez dans une minute.")
    await set_request_rls_context(db, school_id=user.school_id)

    # Every visitor shares this account: no session cap (it would sign other visitors
    # out), no new-device alert, and nothing that identifies the visitor's device.
    family_id = str(uuid.uuid4())
    access_token = create_access_token_for_user(user)
    refresh_token = create_refresh_token(user.id, family_id)
    db.add(
        RefreshToken(
            school_id=user.school_id,
            user_id=user.id,
            token_hash=hashlib.sha256(refresh_token.encode()).hexdigest(),
            family_id=family_id,
            device_platform=getattr(request.state, "device_platform", None),
            last_used_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
    )
    await db.commit()
    _clear_refresh_cookie(response)
    return {"access_token": access_token, "refresh_token": refresh_token}


@router.post("/set-password")
async def set_password(
    req: SetPasswordRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Initial password setup for migrated or invited users."""
    require_terms_accepted(req.terms_accepted)

    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(
        f"set_password:ip:{ip_address}",
        limit=15,
        window_seconds=900,
    )
    await check_rate_limit(
        f"set_password:{ip_address}:{hashlib.sha256(req.invite_code.encode()).hexdigest()}",
        limit=5,
        window_seconds=900,
    )

    normalized_email = str(req.email).strip().lower()
    await set_auth_invite_code(db, req.invite_code)
    result = await db.execute(
        select(User).where(
            func.lower(User.email) == normalized_email,
            User.invite_code == req.invite_code,
            User.password_hash.is_(None),
        )
    )
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé.")

    if user.invite_expires_at and user.invite_expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Code d'activation expire.")

    if user.password_hash is not None:
        raise HTTPException(
            status_code=409, 
            detail="Un mot de passe est déjà défini. Utilisez la procédure de changement de mot de passe."
        )

    await set_request_rls_context(
        db,
        school_id=user.school_id,
        is_system_admin=user.role == UserRole.system_admin,
    )

    # Set password
    user.password_hash = await _hash_pw(req.password)
    user.invite_code = None
    user.invite_expires_at = None
    mark_terms_accepted(user)
    await db.commit()

    return {"message": "Mot de passe défini avec succès. Vous pouvez maintenant vous connecter."}

@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: Request,
    response: Response = None,
    refresh_token: str | None = Body(None, embed=True),
    refresh_cookie: str | None = Cookie(None, alias="educonnect_refresh"),
    db: AsyncSession = Depends(get_db),
):
    """Strict rotation: invalidate old, issue new."""
    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(f"refresh:ip:{ip_address}", limit=60, window_seconds=300)
    used_cookie = refresh_token is None and refresh_cookie is not None
    if used_cookie:
        _assert_cookie_csrf_origin(request)
    refresh_token = refresh_token or refresh_cookie
    if not refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token is required.")
    try:
        new_access, new_refresh = await rotate_refresh_token(db, refresh_token, _session_metadata(request))
    except HTTPException as exc:
        await _audit_auth(
            db,
            request,
            action="auth.refresh_failed",
            status_code=exc.status_code,
            metadata={"detail": str(exc.detail)},
        )
        await db.commit()
        raise
    if refresh_cookie:
        _set_refresh_cookie(response, new_refresh, persistent=True)
    return {"access_token": new_access, "refresh_token": new_refresh}

@router.post("/logout")
async def logout(
    request: Request,
    response: Response = None,
    refresh_token: str | None = Body(None, embed=True),
    refresh_cookie: str | None = Cookie(None, alias="educonnect_refresh"),
    db: AsyncSession = Depends(get_db),
):
    """Invalidate a specific refresh token."""
    used_cookie = refresh_token is None and refresh_cookie is not None
    if used_cookie:
        _assert_cookie_csrf_origin(request)
    refresh_token = refresh_token or refresh_cookie
    if not refresh_token:
        _clear_refresh_cookie(response)
        return {"message": "Logged out."}
    token_hash = await set_refresh_token_lookup(db, refresh_token)
    token_res = await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))
    token = token_res.scalar_one_or_none()
    if token:
        if token.school_id:
            await set_request_rls_context(db, school_id=token.school_id)
        else:
            await set_auth_user_id(db, token.user_id)
    user = await db.get(User, token.user_id) if token else None
    if user and user.role == UserRole.system_admin:
        await set_request_rls_context(db, is_system_admin=True)
    await db.execute(delete(RefreshToken).where(RefreshToken.token_hash == token_hash))
    _clear_refresh_cookie(response)
    await _audit_auth(
        db,
        request,
        action="auth.logout",
        user=user,
        school_id=token.school_id if token else None,
        metadata={"family_id": token.family_id if token else None},
    )
    await db.commit()
    return {"message": "Déconnexion réussie."}


# ─── Code / QR Based Authentication ──────────────────────────────────────────

@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if is_read_only_demo_user(current_user):
        # These would be other visitors' sessions.
        return []
    result = await db.execute(
        select(RefreshToken)
        .where(
            RefreshToken.school_id == current_user.school_id,
            RefreshToken.user_id == current_user.id,
        )
        .order_by(RefreshToken.created_at.desc())
    )
    return result.scalars().all()


@router.delete("/sessions/{family_id}")
async def revoke_session(
    family_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(RefreshToken).where(
            RefreshToken.school_id == current_user.school_id,
            RefreshToken.user_id == current_user.id,
            RefreshToken.family_id == family_id,
        )
    )
    tokens = result.scalars().all()
    if not tokens:
        raise HTTPException(status_code=404, detail="Session introuvable.")

    await db.execute(
        delete(RefreshToken).where(
            RefreshToken.school_id == current_user.school_id,
            RefreshToken.user_id == current_user.id,
            RefreshToken.family_id == family_id,
        )
    )
    await _audit_auth(
        db,
        request,
        action="auth.session_revoked",
        user=current_user,
        metadata={"family_id": family_id},
    )
    await db.commit()
    return {"status": "success"}


class VerifyCodeRequest(BaseModel):
    code: str | None = Field(default=None, min_length=8, max_length=255)
    student_id: str | None = Field(default=None, min_length=1, max_length=20)
    pin: str | None = Field(default=None, pattern=r"^\d{6}$")

class VerifyCodeResponse(BaseModel):
    type: str
    email: str | None = None
    name: str | None = None
    label: str | None = None
    role: str | None = None

async def limit_code_lookup(scope: str, ip_address: str, *, code: str | None, student_id: str | None) -> None:
    """Throttle invite/QR/PIN lookups so codes cannot be enumerated.

    Counters are keyed on the caller's IP and on the *target* (the student ID
    for PIN lookups), never on the guessed secret itself; keying on the guess
    would give every new guess a fresh budget.
    """
    await check_rate_limit(
        f"{scope}:ip:{ip_address}",
        limit=CODE_LOOKUP_IP_LIMIT,
        window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
    )
    if not code and student_id:
        await check_rate_limit(
            f"{scope}:student:{rate_key_part(student_id)}",
            limit=STUDENT_PIN_ATTEMPT_LIMIT,
            window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
        )


@router.post("/verify-code", response_model=VerifyCodeResponse)
async def verify_code(
    req: VerifyCodeRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    from app.models import PendingLink, Student

    ip_address = getattr(request.state, "ip_address", "unknown")
    await limit_code_lookup("verify_code", ip_address, code=req.code, student_id=req.student_id)
    
    # 1. Is it a QR Token or Invite Code?
    if req.code:
        # Check staff invite
        await set_auth_invite_code(db, req.code)
        user_res = await db.execute(
            select(User).where(
                User.invite_code == req.code,
                User.role.in_(ACCESS_CODE_ROLES),
            )
        )
        user = user_res.scalar_one_or_none()
        if user:
            if user.invite_expires_at and user.invite_expires_at < datetime.now(timezone.utc):
                raise HTTPException(status_code=400, detail="Code d'invitation expire.")
            invite_type = {
                UserRole.teacher: "teacher_invite",
                UserRole.secretary: "staff_invite",
                UserRole.nurse: "staff_invite",
                UserRole.canteen: "staff_invite",
                UserRole.driver: "staff_invite",
                UserRole.parent: "account_reset",
            }[user.role]
            return VerifyCodeResponse(
                type=invite_type,
                email=user.email,
                name=user.full_name,
                role=user.role.value,
            )
        
        # Check Parent QR Token (PendingLink)
        await set_pending_link_token(db, req.code)
        link_res = await db.execute(
            select(PendingLink).where(
                PendingLink.token == req.code,
                PendingLink.status == "pending",
                PendingLink.revoked_at.is_(None),
            )
        )
        link = link_res.scalar_one_or_none()
        if link:
            # Check expiration
            if link.expires_at < datetime.now(timezone.utc):
                raise HTTPException(status_code=400, detail="Ce QR Code a expiré.")
            await set_request_rls_context(db, school_id=link.school_id)
            student_res = await db.execute(
                select(Student).where(
                    Student.school_id == link.school_id,
                    Student.id == link.student_id,
                    Student.archived_at.is_(None),
                )
            )
            if not student_res.scalar_one_or_none():
                raise HTTPException(status_code=400, detail="Ce lien n'est plus actif.")
            return VerifyCodeResponse(type="parent_qr", label=link.label)

    # 2. Is it a Student ID + PIN?
    if req.student_id and req.pin:
        await set_student_pin_lookup(db, student_id=req.student_id, pin=req.pin)
        student_res = await db.execute(
            select(Student).where(
                Student.student_id == req.student_id,
                Student.linking_pin == req.pin,
                Student.archived_at.is_(None),
            )
        )
        student = student_res.scalar_one_or_none()
        if student:
            return VerifyCodeResponse(type="student_pin", name=student.full_name)

    raise HTTPException(status_code=404, detail="Code invalide ou expiré.")

class ParentRegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    terms_accepted: bool = False
    code: str | None = Field(default=None, min_length=16, max_length=255)  # QR Token
    student_id: str | None = Field(default=None, min_length=1, max_length=20)
    pin: str | None = Field(default=None, pattern=r"^\d{6}$")
    remember_device: bool = False

@router.post("/register-parent-code", response_model=TokenResponse)
async def register_parent_code(
    req: ParentRegisterRequest,
    request: Request,
    response: Response = None,
    db: AsyncSession = Depends(get_db),
):
    from app.models import PendingLink, School, Student, StudentParent
    require_terms_accepted(req.terms_accepted)

    ip_address = getattr(request.state, "ip_address", "unknown")
    await limit_code_lookup("register_parent_code", ip_address, code=req.code, student_id=req.student_id)
    
    # Verify Email is not taken
    normalized_email = str(req.email).strip().lower()
    await set_auth_lookup_email(db, normalized_email)
    exist_res = await db.execute(select(User).where(func.lower(User.email) == normalized_email))
    if exist_res.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Cet email est déjà utilisé.")
        
    student = None
    school_id = None
    pending_link = None
    
    if req.code: # QR Flow
        await set_pending_link_token(db, req.code)
        link_res = await db.execute(
            select(PendingLink).where(
                PendingLink.token == req.code,
                PendingLink.status == "pending",
                PendingLink.revoked_at.is_(None),
            )
            .with_for_update()
        )
        pending_link = link_res.scalar_one_or_none()
        if not pending_link or pending_link.expires_at < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Code QR invalide ou expiré.")
        await set_request_rls_context(db, school_id=pending_link.school_id)
        student_res = await db.execute(
            select(Student).where(
                Student.school_id == pending_link.school_id,
                Student.id == pending_link.student_id,
            )
            .with_for_update()
        )
        student = student_res.scalar_one_or_none()
        if not student or student.archived_at:
            raise HTTPException(status_code=400, detail="Ce lien n'est plus actif.")
        school_id = pending_link.school_id
    elif req.student_id and req.pin: # PIN Flow
        await set_student_pin_lookup(db, student_id=req.student_id, pin=req.pin)
        student_res = await db.execute(
            select(Student).where(
                Student.student_id == req.student_id,
                Student.linking_pin == req.pin,
                Student.archived_at.is_(None),
            )
            .with_for_update()
        )
        student = student_res.scalar_one_or_none()
        if not student:
            raise HTTPException(status_code=400, detail="ID ou Code PIN incorrect.")
        school_id = student.school_id
        await set_request_rls_context(db, school_id=school_id)
    else:
        raise HTTPException(status_code=400, detail="Méthode d'identification manquante.")

    school = await db.get(School, school_id)
    if school and (school.tenant_config or {}).get("demo_data"):
        # Demo PINs are on screen for every visitor; nobody may join the demo school with them.
        raise HTTPException(status_code=403, detail="Les codes de la démo ne permettent pas de créer un compte.")
    max_parents = int((school.tenant_config or {}).get("max_parents_per_student", 2)) if school else 2
    parent_count = await db.execute(
        select(func.count(StudentParent.parent_id)).where(
            StudentParent.school_id == school_id,
            StudentParent.student_id == student.id,
        )
    )
    if (parent_count.scalar() or 0) >= max_parents:
        raise HTTPException(status_code=409, detail="Le nombre maximal de parents lies est atteint.")

    # Create Parent User
    new_user = User(
        id=str(uuid.uuid4()),
        email=normalized_email,
        full_name=req.full_name,
        role=UserRole.parent,
        password_hash=await _hash_pw(req.password),
        school_id=school_id,
        terms_accepted_at=datetime.now(timezone.utc),
        terms_version=TERMS_VERSION,
    )
    db.add(new_user)
    
    # Create Link
    new_link = StudentParent(school_id=school_id, student_id=student.id, parent_id=new_user.id)
    db.add(new_link)

    if pending_link:
        pending_link.status = "used"
        pending_link.used_at = datetime.now(timezone.utc)
        pending_link.parent_id = new_user.id

    await db.commit()
    await db.refresh(new_user)

    # Issue Tokens
    family_id = str(uuid.uuid4())
    access_token = create_access_token_for_user(new_user)
    refresh_token = create_refresh_token(new_user.id, family_id)
    
    db_token = RefreshToken(
        school_id=new_user.school_id,
        user_id=new_user.id,
        token_hash=hashlib.sha256(refresh_token.encode()).hexdigest(),
        family_id=family_id,
        **_session_metadata(request),
        last_used_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    )
    db.add(db_token)
    await _audit_auth(
        db,
        request,
        action="auth.parent_registered",
        user=new_user,
        metadata={"student_id": student.id},
    )
    await db.commit()

    if req.remember_device:
        _set_refresh_cookie(response, refresh_token, persistent=True)
    
    return {"access_token": access_token, "refresh_token": refresh_token}


class TeacherCompleteRequest(BaseModel):
    invite_code: str = Field(min_length=16, max_length=128)
    password: str = Field(min_length=8, max_length=128)
    terms_accepted: bool = False
    remember_device: bool = False


async def _complete_staff_invite_code(
    req: TeacherCompleteRequest,
    request: Request,
    response: Response,
    db: AsyncSession,
) -> dict[str, str]:
    require_terms_accepted(req.terms_accepted)

    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(
        f"complete_staff_code:ip:{ip_address}",
        limit=15,
        window_seconds=900,
    )
    await check_rate_limit(
        f"complete_staff_code:{ip_address}:{hashlib.sha256(req.invite_code.encode()).hexdigest()}",
        limit=5,
        window_seconds=900,
    )

    await set_auth_invite_code(db, req.invite_code)
    user_res = await db.execute(
        select(User).where(
            User.invite_code == req.invite_code,
            User.role.in_(ACCESS_CODE_ROLES),
        )
    )
    user = user_res.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="Code d'invitation invalide.")
    if user.invite_expires_at and user.invite_expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Code d'invitation expire.")

    await set_request_rls_context(db, school_id=user.school_id)
        
    # Update user password, clear invite code, and revoke any prior sessions.
    user.password_hash = await _hash_pw(req.password)
    user.invite_code = None
    user.invite_expires_at = None
    user.token_version = (user.token_version or 0) + 1
    mark_terms_accepted(user)
    await db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))
    
    await db.commit()
    
    # Issue Tokens
    family_id = str(uuid.uuid4())
    access_token = create_access_token_for_user(user)
    refresh_token = create_refresh_token(user.id, family_id)
    
    db_token = RefreshToken(
        school_id=user.school_id,
        user_id=user.id,
        token_hash=hashlib.sha256(refresh_token.encode()).hexdigest(),
        family_id=family_id,
        **_session_metadata(request),
        last_used_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    )
    db.add(db_token)
    action = {
        UserRole.teacher: "auth.teacher_completed",
        UserRole.secretary: "auth.secretary_completed",
        UserRole.nurse: "auth.nurse_completed",
        UserRole.canteen: "auth.canteen_completed",
        UserRole.driver: "auth.driver_completed",
        UserRole.parent: "auth.parent_access_restored",
    }[user.role]
    await _audit_auth(db, request, action=action, user=user)
    await db.commit()

    if req.remember_device:
        _set_refresh_cookie(response, refresh_token, persistent=True)
    
    return {"access_token": access_token, "refresh_token": refresh_token}


@router.post("/complete-teacher-code", response_model=TokenResponse)
async def complete_teacher_code(
    req: TeacherCompleteRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    return await _complete_staff_invite_code(req, request, response, db)


@router.post("/complete-staff-code", response_model=TokenResponse)
async def complete_staff_code(
    req: TeacherCompleteRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    return await _complete_staff_invite_code(req, request, response, db)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    remember_device: bool = False


@router.post("/change-password", response_model=TokenResponse)
async def change_password(
    req: ChangePasswordRequest,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Change the signed-in user's password and sign out every other session."""
    await check_rate_limit(f"change_password:{current_user.id}", limit=5, window_seconds=900)
    if not await _verify_pw(req.current_password, current_user.password_hash):
        await _audit_auth(db, request, action="auth.password_change_failed", user=current_user, status_code=400)
        await db.commit()
        raise HTTPException(status_code=400, detail="Mot de passe actuel incorrect.")
    if await _verify_pw(req.new_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="Le nouveau mot de passe doit etre different de l'actuel.")

    current_user.password_hash = await _hash_pw(req.new_password)
    tokens = await _restart_sessions(db, request, response, current_user, remember_device=req.remember_device)
    await _audit_auth(db, request, action="auth.password_changed", user=current_user)
    await db.commit()
    return tokens


async def _restart_sessions(
    db: AsyncSession,
    request: Request,
    response: Response | None,
    user: User,
    *,
    remember_device: bool,
) -> dict[str, str]:
    """End every session of ``user`` and open a fresh one for this device.

    Bumping token_version also rejects access tokens already issued elsewhere.
    """
    user.token_version = (user.token_version or 0) + 1
    await db.execute(delete(RefreshToken).where(RefreshToken.user_id == user.id))

    family_id = str(uuid.uuid4())
    access_token = create_access_token_for_user(user)
    refresh_token = create_refresh_token(user.id, family_id)
    db.add(RefreshToken(
        school_id=user.school_id,
        user_id=user.id,
        token_hash=hashlib.sha256(refresh_token.encode()).hexdigest(),
        family_id=family_id,
        **_session_metadata(request),
        last_used_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days),
    ))
    if remember_device:
        _set_refresh_cookie(response, refresh_token, persistent=True)
    else:
        _clear_refresh_cookie(response)
    return {"access_token": access_token, "refresh_token": refresh_token}


class RevokeOthersRequest(BaseModel):
    remember_device: bool = False


@router.post("/sessions/revoke-others", response_model=TokenResponse)
async def revoke_other_sessions(
    request: Request,
    response: Response,
    req: RevokeOthersRequest = Body(default_factory=RevokeOthersRequest),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Sign out every other device; this device continues with new tokens."""
    tokens = await _restart_sessions(db, request, response, current_user, remember_device=req.remember_device)
    await _audit_auth(db, request, action="auth.sessions_revoked_all", user=current_user)
    await db.commit()
    return tokens
