import hashlib
import logging
from datetime import datetime, timezone
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from app.core.config import settings
from app.core.security import decode_token
from app.core.rls import set_request_rls_context
from app.core.security_alerts import record_security_response_if_needed
from app.db.database import AsyncSessionLocal
from app.models import AuditEvent, School
from sqlalchemy import select
from app.core.context import system_admin_context, tenant_id_context
from app.modules.demo.access import DEMO_READ_ONLY_MESSAGE, DEMO_WRITE_ALLOWLIST

logger = logging.getLogger(__name__)

# Routes that are always public — skip activation / tenant checks
_PUBLIC_PREFIXES = ("/onboarding", "/auth", "/health", "/platform", "/docs", "/openapi.json")
_PUBLIC_EXACT   = {"/users/me"}
_AUDIT_GET_MARKERS = (
    "/grades",
    "/attendance",
    "/remarks",
    "/admin/students",
    "/links",
    "/export",
    "/media/attachments",
)


def _try_decode_jwt(request: Request) -> dict | None:
    """
    Decode the Bearer JWT once and cache the result in request.state.
    Returns the payload dict or None if the token is absent / invalid.
    """
    cached = getattr(request.state, "jwt_payload", ...)
    if cached is not ...:
        return cached

    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        request.state.jwt_payload = None
        return None

    token = auth_header[7:]
    try:
        payload = decode_token(token)
        request.state.jwt_payload = payload
        return payload
    except (ValueError, TypeError):
        request.state.jwt_payload = None
        return None


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        device_id = request.headers.get("X-Device-Id", "unknown")
        platform  = request.headers.get("X-Device-Platform", "unknown")
        ip        = request.client.host if request.client else "unknown"

        fingerprint_raw = f"{device_id}:{platform}:{settings.server_fingerprint_salt}"
        request.state.device_fingerprint = (
            __import__("hashlib").sha256(fingerprint_raw.encode()).hexdigest()
        )
        request.state.device_platform = platform
        request.state.ip_address      = ip

        response = await call_next(request)
        payload = _try_decode_jwt(request)
        # Demo visitors share one account; their traffic is neither evidence nor an attack.
        if payload and payload.get("demo"):
            return response
        await self._record_request_audit(request, response)
        await self._record_security_alert(request, response)
        return response

    async def _record_request_audit(self, request: Request, response: Response):
        path = request.url.path
        method = request.method.upper()
        if not self._should_audit(method, path):
            return

        payload = _try_decode_jwt(request)
        if not payload:
            return

        try:
            async with AsyncSessionLocal() as db:
                await set_request_rls_context(
                    db,
                    school_id=payload.get("school_id"),
                    is_system_admin=payload.get("role") == "system_admin",
                )
                db.add(
                    AuditEvent(
                        school_id=payload.get("school_id"),
                        actor_id=payload.get("sub"),
                        actor_role=payload.get("role"),
                        action=f"http.{method.lower()}",
                        resource_type=self._resource_type(path),
                        method=method,
                        path=path,
                        status_code=response.status_code,
                        ip_address=getattr(request.state, "ip_address", None),
                        device_fingerprint=getattr(request.state, "device_fingerprint", None),
                        device_platform=getattr(request.state, "device_platform", None),
                        user_agent=request.headers.get("user-agent"),
                    )
                )
                await db.commit()
        except Exception:
            logger.exception("Audit event write failed")

    async def _record_security_alert(self, request: Request, response: Response):
        path = request.url.path
        if path.startswith(("/health", "/docs", "/openapi.json")):
            return

        payload = _try_decode_jwt(request)
        try:
            async with AsyncSessionLocal() as db:
                alerted = await record_security_response_if_needed(
                    db,
                    status_code=response.status_code,
                    path=path,
                    method=request.method.upper(),
                    ip_address=getattr(request.state, "ip_address", None),
                    device_fingerprint=getattr(request.state, "device_fingerprint", None),
                    device_platform=getattr(request.state, "device_platform", None),
                    user_agent=request.headers.get("user-agent"),
                    actor_id=payload.get("sub") if payload else None,
                    actor_role=payload.get("role") if payload else None,
                    school_id=payload.get("school_id") if payload else None,
                )
                if alerted:
                    await db.commit()
        except Exception:
            logger.exception("Security response alert write failed")

    @staticmethod
    def _should_audit(method: str, path: str) -> bool:
        if path.startswith(("/health", "/docs", "/openapi.json")):
            return False
        if method in {"POST", "PUT", "PATCH", "DELETE"}:
            return True
        return method == "GET" and any(marker in path for marker in _AUDIT_GET_MARKERS)

    @staticmethod
    def _resource_type(path: str) -> str | None:
        parts = [part for part in path.split("/") if part]
        if not parts:
            return None
        if parts[0] == "classes" and len(parts) >= 3:
            return parts[2]
        return parts[0]


class SchoolActivationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        # WebSockets authenticate during their handshake/message exchange.
        if (
            path in _PUBLIC_EXACT
            or any(path.startswith(p) for p in _PUBLIC_PREFIXES)
        ):
            return await call_next(request)

        payload = _try_decode_jwt(request)
        if not payload:
            return await call_next(request)  # let auth deps raise 401

        if payload.get("impersonator_role") == "system_admin":
            return await call_next(request)

        school_id = payload.get("school_id")
        if school_id and payload.get("role") != "system_admin":
            async with AsyncSessionLocal() as db:
                await set_request_rls_context(
                    db,
                    school_id=school_id,
                    is_system_admin=False,
                )
                stmt = select(School.is_active, School.subscription_expires_at).where(School.id == school_id)
                row = (await db.execute(stmt)).one_or_none()

                if row is not None:
                    is_active, exp = row
                    if not is_active:
                        return Response(
                            content='{"detail": {"code": "school_inactive", "message": "Votre établissement est en attente d\'activation."}}',
                            status_code=403,
                            media_type="application/json",
                        )
                    if exp and exp < datetime.now(timezone.utc):
                        return Response(
                            content='{"detail": {"code": "subscription_expired", "message": "L\'abonnement de votre établissement a expiré."}}',
                            status_code=402,
                            media_type="application/json",
                        )

        return await call_next(request)


class TenantMiddleware(BaseHTTPMiddleware):
    """
    Reads the already-decoded JWT payload from request.state (set by
    _try_decode_jwt) and injects school_id into the async context so
    database.py can apply row-level tenant filtering — zero extra DB round-trip.
    """
    async def dispatch(self, request: Request, call_next):
        payload   = _try_decode_jwt(request)
        school_id = payload.get("school_id") if payload else None
        is_system_admin = payload.get("role") == "system_admin" if payload else False

        if school_id or is_system_admin:
            ctx_token = tenant_id_context.set(school_id)
            admin_token = system_admin_context.set(is_system_admin)
            try:
                return await call_next(request)
            finally:
                tenant_id_context.reset(ctx_token)
                system_admin_context.reset(admin_token)

        return await call_next(request)


class DemoReadOnlyMiddleware(BaseHTTPMiddleware):
    """Public demo sessions can read every screen but never write."""

    async def dispatch(self, request: Request, call_next):
        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"} and request.url.path not in DEMO_WRITE_ALLOWLIST:
            payload = _try_decode_jwt(request)
            if payload and payload.get("demo"):
                return JSONResponse(
                    {"detail": DEMO_READ_ONLY_MESSAGE},
                    status_code=403,
                    headers={"X-Demo-Read-Only": "1"},
                )
        return await call_next(request)


_ROLE_COMMON_PREFIXES = ("/auth/", "/users/me", "/notifications", "/schools/branding")
_NURSE_PREFIXES = (*_ROLE_COMMON_PREFIXES, "/infirmary/")
_CANTEEN_PREFIXES = (*_ROLE_COMMON_PREFIXES, "/canteen/")
_DRIVER_PREFIXES = (*_ROLE_COMMON_PREFIXES, "/transport/driver/")


def nurse_may_call(path: str) -> bool:
    if path.startswith(_NURSE_PREFIXES):
        return True
    parts = [part for part in path.split("/") if part]
    # /students/{id}/health and /classes/{id}/health-alerts
    return len(parts) == 3 and (
        (parts[0] == "students" and parts[2] == "health") or (parts[0] == "classes" and parts[2] == "health-alerts")
    )


def canteen_may_call(path: str) -> bool:
    return path.startswith(_CANTEEN_PREFIXES)


def driver_may_call(path: str) -> bool:
    return path.startswith(_DRIVER_PREFIXES)


# Single-purpose accounts: each role reaches its own area and nothing else
# (grades, messages, fees...). Every other role is unaffected.
ROLE_SCOPES = {
    "nurse": (nurse_may_call, "Reserve aux fiches sante pour le compte infirmerie."),
    "canteen": (canteen_may_call, "Reserve a la cantine pour le compte cantine."),
    "driver": (driver_may_call, "Reserve aux trajets du transport scolaire pour le compte chauffeur."),
}


def role_may_call(role: str | None, path: str) -> bool:
    scope = ROLE_SCOPES.get(role or "")
    return scope is None or scope[0](path)


class RoleScopeMiddleware(BaseHTTPMiddleware):
    """Nurse, canteen and driver accounts only reach their own area of the API."""

    async def dispatch(self, request: Request, call_next):
        payload = _try_decode_jwt(request)
        role = payload.get("role") if payload else None
        scope = ROLE_SCOPES.get(role or "")
        if scope is not None and not scope[0](request.url.path):
            return JSONResponse({"detail": scope[1]}, status_code=403)
        return await call_next(request)


# Backwards-compatible name (the nurse was the first single-purpose account).
NurseScopeMiddleware = RoleScopeMiddleware

class _PayloadTooLargeError(Exception):
    pass


class RequestBodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized HTTP request bodies early (Layer 7 DoS protection)."""

    _DEFAULT_MAX_BYTES = 1 * 1024 * 1024  # 1 MiB for JSON / form payloads

    def _max_bytes_for_request(self, request: Request) -> int:
        content_type = (request.headers.get("content-type") or "").lower()
        if content_type.startswith("multipart/form-data"):
            return settings.media_max_upload_bytes + (1 * 1024 * 1024)
        return self._DEFAULT_MAX_BYTES

    async def dispatch(self, request: Request, call_next):
        max_bytes = self._max_bytes_for_request(request)
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                size = int(content_length)
            except ValueError:
                return JSONResponse({"detail": "Invalid Content-Length header."}, status_code=400)
            if size > max_bytes:
                return JSONResponse({"detail": "Request payload too large."}, status_code=413)

        orig_receive = getattr(request, "_receive", None)
        if callable(orig_receive):
            seen_bytes = 0

            async def limited_receive():
                nonlocal seen_bytes
                message = await orig_receive()
                if message.get("type") == "http.request":
                    seen_bytes += len(message.get("body", b""))
                    if seen_bytes > max_bytes:
                        raise _PayloadTooLargeError()
                return message

            request._receive = limited_receive

        try:
            return await call_next(request)
        except _PayloadTooLargeError:
            return JSONResponse({"detail": "Request payload too large."}, status_code=413)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.url.scheme == "https" or settings.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response
