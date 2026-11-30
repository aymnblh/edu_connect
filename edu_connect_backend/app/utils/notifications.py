import asyncio
from sqlalchemy.ext.asyncio import AsyncSession
from app.models import Notification, NotificationPreference, PushDevice, StudentParent, User
from app.utils.fcm import fcm_enabled, send_to_devices
from sqlalchemy import select
import uuid

CRITICAL_NOTIFICATION_TYPES = {"ACCOUNT", "SECURITY"}
_BACKGROUND_TASKS: set[asyncio.Task] = set()


def _spawn_push_task(coro) -> None:
    task = asyncio.create_task(coro)
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)


async def _notification_preference(
    db: AsyncSession,
    user_id: str,
    notification_type: str,
    school_id: str,
) -> tuple[bool, bool]:
    result = await db.execute(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.school_id == school_id,
            NotificationPreference.notification_type.in_([notification_type, "ALL"]),
        )
    )
    preferences = result.scalars().all()
    specific = next((pref for pref in preferences if pref.notification_type == notification_type), None)
    fallback = next((pref for pref in preferences if pref.notification_type == "ALL"), None)
    preference = specific or fallback
    if not preference:
        return True, True
    return preference.in_app_enabled, preference.push_enabled

async def create_notification(
    db: AsyncSession,
    user_id: str,
    title: str,
    content: str,
    type: str = "INFO",
    school_id: str | None = None,
):
    """Creates an in-app notification and triggers local push if a topic exists."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise ValueError("Cannot create notification for an unknown user.")

    resolved_school_id = school_id or user.school_id
    if resolved_school_id is None:
        link_result = await db.execute(
            select(StudentParent.school_id).where(StudentParent.parent_id == user_id).limit(1)
        )
        resolved_school_id = link_result.scalar_one_or_none()
    if resolved_school_id is None:
        raise ValueError("Cannot create notification without a school_id.")

    notification_type = (type or "INFO").strip().upper() or "INFO"
    is_critical = notification_type in CRITICAL_NOTIFICATION_TYPES
    in_app_enabled, push_enabled = await _notification_preference(
        db,
        user_id,
        notification_type,
        resolved_school_id,
    )
    if not in_app_enabled and not is_critical:
        return None

    notification = Notification(
        id=str(uuid.uuid4()),
        school_id=resolved_school_id,
        user_id=user_id,
        title=title,
        content=content,
        type=notification_type
    )
    db.add(notification)
    await db.flush() 
    
    # Trigger local ntfy push in background.
    from app.utils.push import send_push
    if user and user.push_token and (push_enabled or is_critical):
        _spawn_push_task(send_push(user.push_token, title, content))

    # Phones registered with Firebase get it even when the app is closed.
    if push_enabled or is_critical:
        if fcm_enabled():
            tokens = (
                await db.execute(select(PushDevice.token).where(PushDevice.user_id == user_id, PushDevice.school_id == resolved_school_id))
            ).scalars().all()
            if tokens:
                _spawn_push_task(send_to_devices(resolved_school_id, list(tokens), title, content, notification_type))
    
    return notification
