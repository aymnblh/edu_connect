import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.db.database import get_db, ws_db_session
from app.models import Class, ClassMember, ClassTeacher, ClassTemporaryAccess, Message, StudentParent, User, UserRole
from app.schemas import MessageOut
from app.core.access import assert_class_read_access, assert_school_is_active
from app.core.audit import record_audit_event
from app.core.middleware import role_may_call
from app.core.rate_limit import check_rate_limit
from app.core.rls import set_request_rls_context
from app.core.security import get_current_user, decode_token, session_rejection
from app.ws_manager import manager
from app.modules.demo.access import DEMO_READ_ONLY_MESSAGE, is_read_only_demo_user
from sqlalchemy.orm import selectinload

router = APIRouter(prefix="/classes/{class_id}", tags=["Chat"])

_STAFF_ROLES = {UserRole.teacher, UserRole.principal, UserRole.secretary}
_ADMIN_ROLES = {UserRole.principal, UserRole.secretary}
_WS_AUTH_TIMEOUT_SECONDS = 10.0
_MAX_WS_MESSAGE_LENGTH = 4000
_CHAT_REPORT_REASONS = {"harassment", "spam", "inappropriate", "threat", "other"}


class ChatMessageReportRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=32)
    details: str | None = Field(default=None, max_length=500)


async def _assert_can_access_class_chat(
    class_id: str,
    current_user: User,
    db: AsyncSession,
) -> Class:
    cls_res = await db.execute(select(Class).where(Class.id == class_id))
    cls = cls_res.scalar_one_or_none()
    if not cls:
        raise HTTPException(status_code=404, detail="Classe introuvable.")

    if current_user.role == UserRole.system_admin:
        return cls

    if not current_user.school_id or cls.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")

    if current_user.role in _ADMIN_ROLES:
        return cls

    if current_user.role == UserRole.teacher:
        await assert_class_read_access(class_id, current_user, db)
        return cls

    if current_user.role == UserRole.parent:
        parent_res = await db.execute(
            select(ClassMember.student_id)
            .join(StudentParent, StudentParent.student_id == ClassMember.student_id)
            .where(
                ClassMember.school_id == cls.school_id,
                ClassMember.class_id == class_id,
                StudentParent.school_id == cls.school_id,
                StudentParent.parent_id == current_user.id,
            )
            .limit(1)
        )
        if parent_res.scalar_one_or_none():
            return cls

    raise HTTPException(status_code=403, detail="Acces refuse.")


async def _class_teacher_ids(class_id: str, school_id: str, db: AsyncSession) -> set[str]:
    res = await db.execute(
        select(ClassTeacher.teacher_id).where(
            ClassTeacher.school_id == school_id,
            ClassTeacher.class_id == class_id,
        )
    )
    return set(res.scalars().all())


async def _class_temporary_teacher_ids(class_id: str, school_id: str, db: AsyncSession) -> set[str]:
    now = datetime.now(timezone.utc)
    res = await db.execute(
        select(ClassTemporaryAccess.user_id).where(
            ClassTemporaryAccess.school_id == school_id,
            ClassTemporaryAccess.class_id == class_id,
            ClassTemporaryAccess.starts_at <= now,
            ClassTemporaryAccess.expires_at >= now,
        )
    )
    return set(res.scalars().all())


async def _class_parent_ids(class_id: str, school_id: str, db: AsyncSession) -> set[str]:
    res = await db.execute(
        select(StudentParent.parent_id)
        .join(ClassMember, ClassMember.student_id == StudentParent.student_id)
        .where(
            ClassMember.school_id == school_id,
            ClassMember.class_id == class_id,
            StudentParent.school_id == school_id,
        )
        .distinct()
    )
    return set(res.scalars().all())


async def _school_admin_ids(school_id: str, db: AsyncSession) -> set[str]:
    res = await db.execute(
        select(User.id).where(
            User.school_id == school_id,
            User.role.in_([UserRole.principal, UserRole.secretary]),
        )
    )
    return set(res.scalars().all())


async def _class_audience_ids(
    class_id: str,
    school_id: str,
    db: AsyncSession,
    *,
    include_parents: bool,
) -> set[str]:
    audience = await _class_teacher_ids(class_id, school_id, db)
    audience.update(await _class_temporary_teacher_ids(class_id, school_id, db))
    audience.update(await _school_admin_ids(school_id, db))
    if include_parents:
        audience.update(await _class_parent_ids(class_id, school_id, db))
    return audience


def _requested_recipient_ids(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    cleaned: list[str] = []
    for value in raw:
        if isinstance(value, str):
            recipient_id = value.strip()
            if recipient_id and recipient_id not in cleaned:
                cleaned.append(recipient_id)
    return cleaned


async def _resolve_class_message_recipients(
    *,
    class_id: str,
    school_id: str,
    sender: User,
    is_announcement: bool,
    requested_ids: list[str],
    db: AsyncSession,
) -> list[str]:
    if is_announcement:
        audience = await _class_audience_ids(class_id, school_id, db, include_parents=True)
        audience.add(sender.id)
        return sorted(audience)

    if requested_ids:
        allowed = await _class_audience_ids(class_id, school_id, db, include_parents=True)
        if sender.role == UserRole.parent:
            parent_ids = await _class_parent_ids(class_id, school_id, db)
            if any(recipient_id in parent_ids for recipient_id in requested_ids):
                raise HTTPException(
                    status_code=403,
                    detail="Un parent ne peut pas envoyer de message aux autres parents.",
                )

        unauthorized = [recipient_id for recipient_id in requested_ids if recipient_id not in allowed]
        if unauthorized:
            raise HTTPException(status_code=403, detail="Destinataire non autorise.")

        audience = set(requested_ids)
        audience.add(sender.id)
        return sorted(audience)

    # Privacy-first defaults:
    # - parent notes go only to class staff/admins and the sender
    # - staff notes stay internal unless explicit recipients or announcement mode are used
    audience = await _class_audience_ids(class_id, school_id, db, include_parents=False)
    audience.add(sender.id)
    return sorted(audience)


def _can_view_message(message: Message, current_user: User) -> bool:
    if message.recipient_ids is not None:
        return current_user.id in message.recipient_ids

    # Legacy messages had no audience. Keep announcements class-wide, but do not
    # show old parent chat messages to other parents.
    if message.is_announcement or message.sender_id == current_user.id:
        return True
    return current_user.role in _STAFF_ROLES or current_user.role == UserRole.system_admin


async def _ws_auth_payload(websocket: WebSocket) -> tuple[str, dict] | None:
    try:
        auth_frame = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=_WS_AUTH_TIMEOUT_SECONDS,
        )
        if not isinstance(auth_frame, dict) or auth_frame.get("type") != "auth":
            return None
        token = auth_frame.get("token")
        if not isinstance(token, str) or not token:
            return None
        payload = decode_token(token)
        uid = payload.get("sub")
    except Exception:
        return None
    if not uid or not role_may_call(payload.get("role"), websocket.url.path):
        return None
    return token, payload


async def _load_ws_sender(payload: dict, db: AsyncSession) -> User | None:
    uid = payload.get("sub")
    if not uid:
        return None
    stmt = select(User).options(selectinload(User.school)).where(User.id == uid)
    if payload.get("role") != "system_admin":
        stmt = stmt.where(User.school_id == payload.get("school_id"))
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if not user or user.role.value != payload.get("role"):
        return None
    if session_rejection(user, payload):
        return None
    try:
        assert_school_is_active(user)
    except HTTPException:
        return None
    return user


async def _user_from_ws(websocket: WebSocket, db: AsyncSession) -> User | None:
    auth = await _ws_auth_payload(websocket)
    if not auth:
        return None
    _, payload = auth
    await set_request_rls_context(
        db,
        school_id=payload.get("school_id"),
        is_system_admin=payload.get("role") == "system_admin",
    )
    return await _load_ws_sender(payload, db)


@router.get("/messages", response_model=list[MessageOut])
async def get_messages(
    class_id: str,
    limit: int = 200,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    safe_limit = max(1, min(limit, 500))
    safe_offset = max(0, offset)
    cls = await _assert_can_access_class_chat(class_id, current_user, db)
    result = await db.execute(
        select(Message)
        .where(Message.school_id == cls.school_id, Message.class_id == class_id)
        .order_by(Message.created_at.asc())
        .limit(safe_limit)
        .offset(safe_offset)
    )
    messages = result.scalars().all()
    return [message for message in messages if _can_view_message(message, current_user)]


@router.post("/messages/{message_id}/report", status_code=201)
async def report_class_message(
    class_id: str,
    message_id: str,
    req: ChatMessageReportRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Report an abusive or inappropriate class chat message to school administrators."""
    cls = await _assert_can_access_class_chat(class_id, current_user, db)
    reason = req.reason.strip().lower()
    if reason not in _CHAT_REPORT_REASONS:
        raise HTTPException(status_code=400, detail="Motif de signalement invalide.")

    await check_rate_limit(f"chat_report:{current_user.id}", limit=10, window_seconds=3600)

    msg_res = await db.execute(
        select(Message).where(
            Message.school_id == cls.school_id,
            Message.class_id == class_id,
            Message.id == message_id,
        )
    )
    message = msg_res.scalar_one_or_none()
    if not message or not _can_view_message(message, current_user):
        raise HTTPException(status_code=404, detail="Message introuvable.")
    if message.sender_id == current_user.id:
        raise HTTPException(status_code=400, detail="Vous ne pouvez pas vous signaler vous-meme.")

    await record_audit_event(
        db,
        action="chat.message_reported",
        actor=current_user,
        school_id=cls.school_id,
        resource_type="class_message",
        resource_id=message.id,
        method=request.method,
        path=request.url.path,
        status_code=201,
        ip_address=getattr(request.state, "ip_address", None),
        device_fingerprint=getattr(request.state, "device_fingerprint", None),
        device_platform=getattr(request.state, "device_platform", None),
        user_agent=request.headers.get("user-agent"),
        metadata={
            "class_id": class_id,
            "reported_user_id": message.sender_id,
            "reason": reason,
            "details": req.details.strip()[:200] if req.details else None,
        },
    )

    from app.utils.notifications import create_notification

    admins_res = await db.execute(
        select(User.id).where(
            User.school_id == cls.school_id,
            User.role.in_(_ADMIN_ROLES),
            User.deactivated_at.is_(None),
        )
    )
    for admin_id in admins_res.scalars().all():
        if admin_id == current_user.id:
            continue
        await create_notification(
            db,
            user_id=admin_id,
            title="Signalement de message",
            content=f"Un message dans {cls.name} a ete signale ({reason}).",
            type="SECURITY",
            school_id=cls.school_id,
        )

    await db.commit()
    return {"status": "reported", "message_id": message.id}


@router.websocket("/ws")
async def ws_chat(
    class_id: str,
    websocket: WebSocket,
):
    """
    WebSocket endpoint for real-time class chat.
    
    Clients authenticate once with {"type": "auth", "token": "<access_token>"}
    and then send content frames without repeating the JWT.
    
    Server broadcasts to all room members:
      {"id": "...", "sender_id": "...", "sender_name": "...", "content": "...", ...}
    """
    await websocket.accept()
    auth = await _ws_auth_payload(websocket)
    if not auth:
        await websocket.close(code=1008)
        return
    token, initial_payload = auth

    async with ws_db_session(
        school_id=initial_payload.get("school_id"),
        is_system_admin=initial_payload.get("role") == "system_admin",
    ) as db:
        sender = await _load_ws_sender(initial_payload, db)
        if not sender:
            await websocket.close(code=1008)
            return
        try:
            await _assert_can_access_class_chat(class_id, sender, db)
        except HTTPException:
            await websocket.close(code=1008)
            return
        sender_id = sender.id

    room_key = manager.class_user_room(class_id, sender_id)
    await manager.connect(websocket, room_key)
    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue

            try:
                payload_claims = decode_token(token)
            except Exception:
                await websocket.close(code=1008)
                return

            content = str(data.get("content", "")).strip()
            if not content:
                continue
            if len(content) > _MAX_WS_MESSAGE_LENGTH:
                await websocket.send_json({"error": "Message trop long."})
                continue

            async with ws_db_session(
                school_id=payload_claims.get("school_id"),
                is_system_admin=payload_claims.get("role") == "system_admin",
            ) as db:
                sender = await _load_ws_sender(payload_claims, db)
                if not sender:
                    await websocket.close(code=1008)
                    return
                if is_read_only_demo_user(sender):
                    await websocket.send_json({"error": DEMO_READ_ONLY_MESSAGE})
                    continue

                is_announcement = bool(data.get("is_announcement", False))
                if is_announcement and sender.role not in _STAFF_ROLES:
                    await websocket.send_json({"error": "Only teachers can send announcements"})
                    continue

                requested_ids = _requested_recipient_ids(data.get("recipient_ids"))
                if not is_announcement and not requested_ids:
                    await websocket.send_json({"error": "Choisissez au moins un destinataire."})
                    continue

                try:
                    cls = await _assert_can_access_class_chat(class_id, sender, db)
                    await check_rate_limit(f"class_chat:{sender.id}:{class_id}", limit=60, window_seconds=60)
                    recipient_ids = await _resolve_class_message_recipients(
                        class_id=class_id,
                        school_id=cls.school_id,
                        sender=sender,
                        is_announcement=is_announcement,
                        requested_ids=requested_ids,
                        db=db,
                    )
                except HTTPException as exc:
                    await websocket.send_json({"error": exc.detail})
                    continue

                msg = Message(
                    school_id=cls.school_id,
                    class_id=class_id,
                    sender_id=sender.id,
                    sender_name=sender.full_name,
                    content=content,
                    is_announcement=is_announcement,
                    recipient_ids=recipient_ids,
                )
                db.add(msg)

                if is_announcement:
                    from app.utils.notifications import create_notification
                    for mid in recipient_ids:
                        if mid == sender.id:
                            continue
                        await create_notification(
                            db,
                            user_id=mid,
                            title="Arrivée de l'annonce",
                            content=f"Une nouvelle annonce a été publiée par {sender.full_name}.",
                            type="INFO",
                            school_id=cls.school_id,
                        )

                await db.commit()
                await db.refresh(msg)

                ws_payload = {
                    "id": msg.id,
                    "class_id": msg.class_id,
                    "sender_id": msg.sender_id,
                    "sender_name": msg.sender_name,
                    "content": msg.content,
                    "is_announcement": msg.is_announcement,
                    "recipient_ids": msg.recipient_ids,
                    "created_at": msg.created_at.isoformat(),
                }

            for recipient_id in recipient_ids:
                await manager.broadcast(manager.class_user_room(class_id, recipient_id), ws_payload)

    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket, room_key)
