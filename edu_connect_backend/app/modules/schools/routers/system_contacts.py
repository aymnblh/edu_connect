"""SuperAdmin management of public landing-page contact requests."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import ContactRequest, User, UserRole

router = APIRouter(tags=["System Administration"])


def _require_system_admin(current_user: User) -> User:
    if current_user.role != UserRole.system_admin:
        raise HTTPException(status_code=403, detail="Unprivileged")
    return current_user


class ContactRequestOut(BaseModel):
    id: str
    full_name: str
    email: str
    phone: str | None = None
    school_name: str | None = None
    subject: str
    message: str
    status: str
    created_at: str


class ContactRequestStatusUpdate(BaseModel):
    status: Literal["new", "contacted", "archived"]


def _serialize_contact(item: ContactRequest) -> ContactRequestOut:
    return ContactRequestOut(
        id=item.id,
        full_name=item.full_name,
        email=item.email,
        phone=item.phone,
        school_name=item.school_name,
        subject=item.subject,
        message=item.message,
        status=item.status,
        created_at=item.created_at.isoformat() if item.created_at else "",
    )


@router.get("/contact-requests", response_model=list[ContactRequestOut])
async def list_contact_requests(
    status_filter: Literal["all", "new", "contacted", "archived"] = Query(default="all"),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """SuperAdmin only: list incoming contact requests from the landing page."""
    _require_system_admin(current_user)
    stmt = select(ContactRequest).order_by(ContactRequest.created_at.desc()).limit(limit)
    if status_filter != "all":
        stmt = stmt.where(ContactRequest.status == status_filter)
    rows = (await db.execute(stmt)).scalars().all()
    return [_serialize_contact(row) for row in rows]


@router.patch("/contact-requests/{request_id}", response_model=ContactRequestOut)
async def update_contact_request_status(
    request_id: str,
    payload: ContactRequestStatusUpdate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """SuperAdmin only: update the follow-up status of a contact request."""
    _require_system_admin(current_user)
    item = await db.get(ContactRequest, request_id)
    if not item:
        raise HTTPException(status_code=404, detail="Demande de contact introuvable.")

    item.status = payload.status
    await record_audit_event(
        db,
        action="system.contact_request_updated",
        actor=current_user,
        school_id=None,
        resource_type="contact_request",
        resource_id=item.id,
        method=request.method,
        path=request.url.path,
        metadata={"status": payload.status, "email": item.email},
    )
    await db.commit()
    await db.refresh(item)
    return _serialize_contact(item)


@router.delete("/contact-requests/{request_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_contact_request(
    request_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """SuperAdmin only: delete a contact request."""
    _require_system_admin(current_user)
    item = await db.get(ContactRequest, request_id)
    if not item:
        raise HTTPException(status_code=404, detail="Demande de contact introuvable.")

    email = item.email
    await db.delete(item)
    await record_audit_event(
        db,
        action="system.contact_request_deleted",
        actor=current_user,
        school_id=None,
        resource_type="contact_request",
        resource_id=request_id,
        method=request.method,
        path=request.url.path,
        metadata={"email": email},
    )
    await db.commit()
