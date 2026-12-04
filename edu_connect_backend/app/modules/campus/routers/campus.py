"""Campus Hub Router: Partner Benefits & QR Member Card, Back-to-School Kits, and Lost & Found."""
import hashlib
import hmac
import uuid
from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import ClassMember, School, Student, StudentParent, User, UserRole
from app.modules.campus.models import CampusLostItem, CampusOffer, CampusOfferRequest
from app.utils.notifications import create_notification

router = APIRouter(prefix="/campus", tags=["Campus Hub"])

SCHOOL_ADMIN_ROLES = {UserRole.principal, UserRole.secretary}
CAMPUS_ROLES = {
    UserRole.system_admin,
    UserRole.principal,
    UserRole.secretary,
    UserRole.teacher,
    UserRole.parent,
}


def _clean_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def _excerpt(text: str, limit: int = 160) -> str:
    compact = " ".join(text.split())
    return compact if len(compact) <= limit else f"{compact[: limit - 1].rstrip()}..."


def _require_campus_access(user: User) -> None:
    if user.role not in CAMPUS_ROLES:
        raise HTTPException(status_code=403, detail="Acces non autorise a l'espace Campus.")
    if user.role != UserRole.system_admin and not user.school_id:
        raise HTTPException(status_code=400, detail="Utilisateur non assigne a un etablissement.")


async def _parent_enrolled_student_ids(db: AsyncSession, user: User) -> list[str]:
    if user.role != UserRole.parent or not user.school_id:
        return []
    result = await db.execute(
        select(StudentParent.student_id)
        .join(ClassMember, ClassMember.student_id == StudentParent.student_id)
        .where(
            StudentParent.school_id == user.school_id,
            ClassMember.school_id == user.school_id,
            StudentParent.parent_id == user.id,
        )
        .distinct()
    )
    return list(result.scalars().all())


async def _eligible_school_recipients(db: AsyncSession, school_id: str, exclude_user_id: Optional[str] = None) -> list[str]:
    """Teachers and parents with enrolled children in school_id."""
    enrolled_parents = (
        select(StudentParent.parent_id)
        .join(ClassMember, ClassMember.student_id == StudentParent.student_id)
        .where(
            StudentParent.school_id == school_id,
            ClassMember.school_id == school_id,
        )
    )
    stmt = select(User.id).where(
        User.school_id == school_id,
        User.deactivated_at.is_(None),
        or_(
            User.role == UserRole.teacher,
            and_(User.role == UserRole.parent, User.id.in_(enrolled_parents)),
        ),
    )
    if exclude_user_id:
        stmt = stmt.where(User.id != exclude_user_id)
    return list((await db.execute(stmt.distinct())).scalars().all())


async def _school_admin_ids(db: AsyncSession, school_id: str, exclude_user_id: Optional[str] = None) -> list[str]:
    stmt = select(User.id).where(
        User.school_id == school_id,
        User.role.in_([UserRole.principal, UserRole.secretary]),
        User.deactivated_at.is_(None),
    )
    if exclude_user_id:
        stmt = stmt.where(User.id != exclude_user_id)
    return list((await db.execute(stmt)).scalars().all())


# ── Schemas ──────────────────────────────────────────────────────────────────


class MemberCardOut(BaseModel):
    eligible: bool
    member_code: str
    full_name: str
    role: str
    school_name: str
    enrolled_children_count: int
    valid_month: str
    qr_payload: str


class CampusOfferCreate(BaseModel):
    offer_type: Literal["partnership", "kit", "tutoring"] = "partnership"
    title: str = Field(min_length=2, max_length=200)
    partner_name: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=3, max_length=4000)
    badge_label: Optional[str] = Field(default=None, max_length=60)
    promo_code: Optional[str] = Field(default=None, max_length=80)
    price_dzd: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    location: Optional[str] = Field(default=None, max_length=200)
    contact_info: Optional[str] = Field(default=None, max_length=200)
    valid_until: Optional[date] = None
    # SuperAdmin broadcast targeting
    target_schools: Literal["active", "all", "selected"] = "active"
    school_ids: list[str] = Field(default_factory=list, max_length=500)


class CampusOfferOut(BaseModel):
    id: str
    school_id: str
    broadcast_group_id: Optional[str] = None
    is_network_wide: bool
    offer_type: str
    title: str
    partner_name: str
    description: str
    badge_label: Optional[str] = None
    promo_code: Optional[str] = None
    price_dzd: Optional[int] = None
    location: Optional[str] = None
    contact_info: Optional[str] = None
    valid_until: Optional[date] = None
    is_active: bool
    created_at: datetime
    schools_count: int = 1
    request_count: Optional[int] = None
    my_request_status: Optional[str] = None


class CampusOfferRequestCreate(BaseModel):
    student_id: Optional[str] = None
    quantity: int = Field(default=1, ge=1, le=20)
    note: Optional[str] = Field(default=None, max_length=500)


class CampusOfferRequestOut(BaseModel):
    id: str
    offer_id: str
    user_id: str
    requester_name: Optional[str] = None
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    quantity: int
    note: Optional[str] = None
    status: str
    created_at: datetime


class CampusOfferRequestStatusUpdate(BaseModel):
    status: Literal["pending", "confirmed", "completed", "cancelled"]


class LostItemCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=2, max_length=2000)
    found_location: Optional[str] = Field(default=None, max_length=160)
    found_date: Optional[date] = None


class LostItemClaimCreate(BaseModel):
    note: Optional[str] = Field(default=None, max_length=300)


class LostItemStatusUpdate(BaseModel):
    status: Literal["found", "claimed", "returned"]


class LostItemOut(BaseModel):
    id: str
    title: str
    description: str
    found_location: Optional[str] = None
    found_date: date
    status: str
    claimed_by_user_id: Optional[str] = None
    claimed_by_name: Optional[str] = None
    claimed_note: Optional[str] = None
    claimed_at: Optional[datetime] = None
    returned_at: Optional[datetime] = None
    created_at: datetime


# ── Digital Member QR Card ───────────────────────────────────────────────────


@router.get("/member-card", response_model=MemberCardOut)
async def get_member_card(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return a signed monthly Wasel Edu membership QR card for verified teachers & enrolled parents."""
    _require_campus_access(current_user)

    school_name = "Reseau Wasel Edu"
    if current_user.school_id:
        school_res = await db.execute(select(School.name).where(School.id == current_user.school_id))
        school_name = school_res.scalar_one_or_none() or school_name

    enrolled_count = 0
    if current_user.role == UserRole.parent:
        enrolled_ids = await _parent_enrolled_student_ids(db, current_user)
        enrolled_count = len(enrolled_ids)
        eligible = enrolled_count > 0
    else:
        eligible = True

    valid_month = datetime.now(timezone.utc).strftime("%Y-%m")
    raw_token = f"{current_user.id}:{current_user.school_id or 'global'}:{current_user.role.value}:{valid_month}"
    sig = hmac.new(
        settings.platform_secret.encode("utf-8"),
        raw_token.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()[:12].upper()
    member_code = f"WASEL-{valid_month.replace('-', '')}-{sig[:8]}"
    qr_payload = f"WASEL-CARD|v1|{member_code}|{current_user.role.value}|{valid_month}|{sig}"

    return MemberCardOut(
        eligible=eligible,
        member_code=member_code,
        full_name=current_user.full_name,
        role=current_user.role.value,
        school_name=school_name,
        enrolled_children_count=enrolled_count,
        valid_month=valid_month,
        qr_payload=qr_payload,
    )


# ── Offers (Partnerships, Back-to-School Kits, Tutoring) ─────────────────────


@router.get("/offers", response_model=list[CampusOfferOut])
async def list_campus_offers(
    offer_type: Optional[Literal["partnership", "kit", "tutoring"]] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List campus offers visible to the current user (school-local + SuperAdmin network broadcasts)."""
    _require_campus_access(current_user)

    if current_user.role == UserRole.system_admin:
        stmt = select(CampusOffer).where(CampusOffer.is_active.is_(True))
        if offer_type:
            stmt = stmt.where(CampusOffer.offer_type == offer_type)
        rows = (await db.execute(stmt.order_by(CampusOffer.created_at.desc()).limit(400))).scalars().all()
        grouped: dict[str, tuple[CampusOffer, int]] = {}
        ordered_keys: list[str] = []
        for offer in rows:
            key = offer.broadcast_group_id or offer.id
            if key not in grouped:
                grouped[key] = (offer, 1)
                ordered_keys.append(key)
            else:
                prev_offer, count = grouped[key]
                grouped[key] = (prev_offer, count + 1)
        return [
            CampusOfferOut(
                id=grouped[key][0].id,
                school_id=grouped[key][0].school_id,
                broadcast_group_id=grouped[key][0].broadcast_group_id,
                is_network_wide=grouped[key][0].is_network_wide,
                offer_type=grouped[key][0].offer_type,
                title=grouped[key][0].title,
                partner_name=grouped[key][0].partner_name,
                description=grouped[key][0].description,
                badge_label=grouped[key][0].badge_label,
                promo_code=grouped[key][0].promo_code,
                price_dzd=grouped[key][0].price_dzd,
                location=grouped[key][0].location,
                contact_info=grouped[key][0].contact_info,
                valid_until=grouped[key][0].valid_until,
                is_active=grouped[key][0].is_active,
                created_at=grouped[key][0].created_at,
                schools_count=grouped[key][1],
            )
            for key in ordered_keys
        ]

    school_id = current_user.school_id
    assert school_id is not None

    has_enrolled_children = True
    if current_user.role == UserRole.parent:
        has_enrolled_children = bool(await _parent_enrolled_student_ids(db, current_user))

    stmt = select(CampusOffer).where(
        CampusOffer.school_id == school_id,
        CampusOffer.is_active.is_(True),
    )
    if offer_type:
        stmt = stmt.where(CampusOffer.offer_type == offer_type)
    if current_user.role == UserRole.parent and not has_enrolled_children:
        stmt = stmt.where(CampusOffer.offer_type != "partnership")

    offers = (await db.execute(stmt.order_by(CampusOffer.created_at.desc()).limit(200))).scalars().all()
    if not offers:
        return []

    offer_ids = [o.id for o in offers]
    my_req_rows = (
        await db.execute(
            select(CampusOfferRequest.offer_id, CampusOfferRequest.status)
            .where(
                CampusOfferRequest.school_id == school_id,
                CampusOfferRequest.user_id == current_user.id,
                CampusOfferRequest.offer_id.in_(offer_ids),
            )
            .order_by(CampusOfferRequest.created_at.desc())
        )
    ).all()
    my_status_map: dict[str, str] = {}
    for oid, st in my_req_rows:
        my_status_map.setdefault(oid, st)

    req_counts: dict[str, int] = {}
    is_admin = current_user.role in SCHOOL_ADMIN_ROLES
    if is_admin:
        req_counts = dict(
            (
                await db.execute(
                    select(CampusOfferRequest.offer_id, func.count())
                    .where(
                        CampusOfferRequest.school_id == school_id,
                        CampusOfferRequest.offer_id.in_(offer_ids),
                    )
                    .group_by(CampusOfferRequest.offer_id)
                )
            ).all()
        )

    return [
        CampusOfferOut(
            id=o.id,
            school_id=o.school_id,
            broadcast_group_id=o.broadcast_group_id,
            is_network_wide=o.is_network_wide,
            offer_type=o.offer_type,
            title=o.title,
            partner_name=o.partner_name,
            description=o.description,
            badge_label=o.badge_label,
            promo_code=o.promo_code,
            price_dzd=o.price_dzd,
            location=o.location,
            contact_info=o.contact_info,
            valid_until=o.valid_until,
            is_active=o.is_active,
            created_at=o.created_at,
            schools_count=1,
            request_count=req_counts.get(o.id, 0) if is_admin else None,
            my_request_status=my_status_map.get(o.id),
        )
        for o in offers
    ]


@router.post("/offers", response_model=CampusOfferOut, status_code=status.HTTP_201_CREATED)
async def create_campus_offer(
    payload: CampusOfferCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary: post an offer to their school. SuperAdmin: broadcast across schools."""
    if current_user.role not in SCHOOL_ADMIN_ROLES | {UserRole.system_admin}:
        raise HTTPException(
            status_code=403,
            detail="Seuls la direction, le secretariat ou le SuperAdmin peuvent publier une offre.",
        )

    now = datetime.now(timezone.utc)
    title = payload.title.strip()
    partner_name = payload.partner_name.strip()
    description = payload.description.strip()
    badge_label = _clean_optional(payload.badge_label)
    promo_code = _clean_optional(payload.promo_code)
    location = _clean_optional(payload.location)
    contact_info = _clean_optional(payload.contact_info)

    type_label = {
        "partnership": "Partenariat",
        "kit": "Kit Rentree",
        "tutoring": "Soutien scolaire",
    }[payload.offer_type]

    if current_user.role == UserRole.system_admin:
        school_stmt = select(School).order_by(School.name.asc())
        if payload.target_schools == "active":
            school_stmt = school_stmt.where(School.is_active.is_(True))
        elif payload.target_schools == "selected":
            selected_ids = sorted(set(payload.school_ids))
            if not selected_ids:
                raise HTTPException(status_code=400, detail="Selectionnez au moins un etablissement.")
            school_stmt = school_stmt.where(School.id.in_(selected_ids))

        schools = (await db.execute(school_stmt)).scalars().all()
        if not schools:
            raise HTTPException(status_code=404, detail="Aucun etablissement cible trouve.")

        group_id = str(uuid.uuid4())
        first_offer: Optional[CampusOffer] = None
        for school in schools:
            offer = CampusOffer(
                id=str(uuid.uuid4()),
                school_id=school.id,
                broadcast_group_id=group_id,
                is_network_wide=True,
                offer_type=payload.offer_type,
                title=title,
                partner_name=partner_name,
                description=description,
                badge_label=badge_label,
                promo_code=promo_code,
                price_dzd=payload.price_dzd,
                location=location,
                contact_info=contact_info,
                valid_until=payload.valid_until,
                is_active=True,
                created_by=current_user.id,
                created_at=now,
                updated_at=now,
            )
            db.add(offer)
            if first_offer is None:
                first_offer = offer
            recipients = await _eligible_school_recipients(db, school.id)
            for uid in recipients:
                await create_notification(
                    db,
                    user_id=uid,
                    title=f"{type_label} Wasel Edu : {title}",
                    content=_excerpt(f"{partner_name} — {description}"),
                    type="ANNOUNCEMENT",
                    school_id=school.id,
                )

        assert first_offer is not None
        await record_audit_event(
            db,
            action="campus.offer_broadcast",
            actor=current_user,
            school_id=None,
            resource_type="campus_offer",
            resource_id=group_id,
            method=request.method,
            path=request.url.path,
            metadata={"title": title, "offer_type": payload.offer_type, "schools_count": len(schools)},
        )
        await db.commit()
        return CampusOfferOut(
            id=first_offer.id,
            school_id=first_offer.school_id,
            broadcast_group_id=group_id,
            is_network_wide=True,
            offer_type=first_offer.offer_type,
            title=first_offer.title,
            partner_name=first_offer.partner_name,
            description=first_offer.description,
            badge_label=first_offer.badge_label,
            promo_code=first_offer.promo_code,
            price_dzd=first_offer.price_dzd,
            location=first_offer.location,
            contact_info=first_offer.contact_info,
            valid_until=first_offer.valid_until,
            is_active=True,
            created_at=now,
            schools_count=len(schools),
        )

    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Etablissement manquant.")
    school_id = current_user.school_id

    offer = CampusOffer(
        id=str(uuid.uuid4()),
        school_id=school_id,
        broadcast_group_id=None,
        is_network_wide=False,
        offer_type=payload.offer_type,
        title=title,
        partner_name=partner_name,
        description=description,
        badge_label=badge_label,
        promo_code=promo_code,
        price_dzd=payload.price_dzd,
        location=location,
        contact_info=contact_info,
        valid_until=payload.valid_until,
        is_active=True,
        created_by=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(offer)
    recipients = await _eligible_school_recipients(db, school_id, exclude_user_id=current_user.id)
    for uid in recipients:
        await create_notification(
            db,
            user_id=uid,
            title=f"{type_label} : {title}",
            content=_excerpt(f"{partner_name} — {description}"),
            type="ANNOUNCEMENT",
            school_id=school_id,
        )
    await record_audit_event(
        db,
        action="campus.offer_created",
        actor=current_user,
        school_id=school_id,
        resource_type="campus_offer",
        resource_id=offer.id,
        method=request.method,
        path=request.url.path,
        metadata={"title": title, "offer_type": payload.offer_type, "recipients": len(recipients)},
    )
    await db.commit()
    return CampusOfferOut(
        id=offer.id,
        school_id=school_id,
        broadcast_group_id=None,
        is_network_wide=False,
        offer_type=offer.offer_type,
        title=offer.title,
        partner_name=offer.partner_name,
        description=offer.description,
        badge_label=offer.badge_label,
        promo_code=offer.promo_code,
        price_dzd=offer.price_dzd,
        location=offer.location,
        contact_info=offer.contact_info,
        valid_until=offer.valid_until,
        is_active=True,
        created_at=now,
        schools_count=1,
        request_count=0,
    )


@router.delete("/offers/{offer_id}")
async def delete_campus_offer(
    offer_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES | {UserRole.system_admin}:
        raise HTTPException(status_code=403, detail="Non autorise.")

    if current_user.role == UserRole.system_admin:
        offer = (await db.execute(select(CampusOffer).where(CampusOffer.id == offer_id))).scalar_one_or_none()
        if not offer:
            raise HTTPException(status_code=404, detail="Offre introuvable.")
        if offer.broadcast_group_id:
            group_rows = (
                await db.execute(
                    select(CampusOffer).where(CampusOffer.broadcast_group_id == offer.broadcast_group_id)
                )
            ).scalars().all()
            for row in group_rows:
                await db.delete(row)
        else:
            await db.delete(offer)
        await record_audit_event(
            db,
            action="campus.offer_deleted",
            actor=current_user,
            school_id=None,
            resource_type="campus_offer",
            resource_id=offer_id,
            method=request.method,
            path=request.url.path,
            metadata={"title": offer.title},
        )
        await db.commit()
        return {"status": "deleted"}

    offer = (
        await db.execute(
            select(CampusOffer).where(
                CampusOffer.id == offer_id,
                CampusOffer.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable.")
    if offer.is_network_wide:
        raise HTTPException(status_code=403, detail="Seul le SuperAdmin peut supprimer une offre reseau.")
    await db.delete(offer)
    await record_audit_event(
        db,
        action="campus.offer_deleted",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="campus_offer",
        resource_id=offer.id,
        method=request.method,
        path=request.url.path,
        metadata={"title": offer.title},
    )
    await db.commit()
    return {"status": "deleted"}


@router.post("/offers/{offer_id}/request", response_model=CampusOfferRequestOut, status_code=status.HTTP_201_CREATED)
async def request_campus_offer(
    offer_id: str,
    payload: CampusOfferRequestCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Parent or teacher orders a back-to-school kit or registers interest for a partner/tutoring offer."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve aux membres d'un etablissement.")

    school_id = current_user.school_id
    offer = (
        await db.execute(
            select(CampusOffer).where(
                CampusOffer.id == offer_id,
                CampusOffer.school_id == school_id,
                CampusOffer.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not offer:
        raise HTTPException(status_code=404, detail="Offre introuvable.")

    student_id = payload.student_id
    student_name: Optional[str] = None
    if current_user.role == UserRole.parent:
        enrolled_ids = await _parent_enrolled_student_ids(db, current_user)
        if not enrolled_ids:
            raise HTTPException(status_code=403, detail="Aucun enfant inscrit trouve dans cet etablissement.")
        if student_id:
            if student_id not in enrolled_ids:
                raise HTTPException(status_code=403, detail="Eleve non rattache a votre compte.")
        else:
            student_id = enrolled_ids[0]
        student_name = (
            await db.execute(select(Student.full_name).where(Student.id == student_id))
        ).scalar_one_or_none()

    now = datetime.now(timezone.utc)
    req = CampusOfferRequest(
        id=str(uuid.uuid4()),
        school_id=school_id,
        offer_id=offer.id,
        user_id=current_user.id,
        student_id=student_id,
        quantity=payload.quantity,
        note=_clean_optional(payload.note),
        status="pending",
        created_at=now,
    )
    db.add(req)

    admin_ids = await _school_admin_ids(db, school_id, exclude_user_id=current_user.id)
    for aid in admin_ids:
        await create_notification(
            db,
            user_id=aid,
            title=f"Demande Campus : {offer.title}",
            content=_excerpt(
                f"{current_user.full_name} (x{payload.quantity})"
                + (f" — Eleve : {student_name}" if student_name else "")
            ),
            type="INFO",
            school_id=school_id,
        )
    await db.commit()
    return CampusOfferRequestOut(
        id=req.id,
        offer_id=offer.id,
        user_id=current_user.id,
        requester_name=current_user.full_name,
        student_id=student_id,
        student_name=student_name,
        quantity=req.quantity,
        note=req.note,
        status=req.status,
        created_at=now,
    )


@router.get("/offers/{offer_id}/requests", response_model=list[CampusOfferRequestOut])
async def list_offer_requests(
    offer_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    rows = (
        await db.execute(
            select(CampusOfferRequest, User.full_name, Student.full_name)
            .outerjoin(User, User.id == CampusOfferRequest.user_id)
            .outerjoin(Student, Student.id == CampusOfferRequest.student_id)
            .where(
                CampusOfferRequest.school_id == current_user.school_id,
                CampusOfferRequest.offer_id == offer_id,
            )
            .order_by(CampusOfferRequest.created_at.desc())
        )
    ).all()
    return [
        CampusOfferRequestOut(
            id=req.id,
            offer_id=req.offer_id,
            user_id=req.user_id,
            requester_name=requester_name,
            student_id=req.student_id,
            student_name=student_name,
            quantity=req.quantity,
            note=req.note,
            status=req.status,
            created_at=req.created_at,
        )
        for req, requester_name, student_name in rows
    ]


@router.patch("/offers/requests/{request_id}", response_model=CampusOfferRequestOut)
async def update_offer_request_status(
    request_id: str,
    payload: CampusOfferRequestStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    rows = (
        await db.execute(
            select(CampusOfferRequest, User.full_name, Student.full_name)
            .outerjoin(User, User.id == CampusOfferRequest.user_id)
            .outerjoin(Student, Student.id == CampusOfferRequest.student_id)
            .where(
                CampusOfferRequest.id == request_id,
                CampusOfferRequest.school_id == current_user.school_id,
            )
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Demande introuvable.")

    req, requester_name, student_name = rows[0]
    req.status = payload.status
    await db.commit()
    return CampusOfferRequestOut(
        id=req.id,
        offer_id=req.offer_id,
        user_id=req.user_id,
        requester_name=requester_name,
        student_id=req.student_id,
        student_name=student_name,
        quantity=req.quantity,
        note=req.note,
        status=req.status,
        created_at=req.created_at,
    )


# ── Lost & Found (Objets trouves) ────────────────────────────────────────────


@router.get("/lost-items", response_model=list[LostItemOut])
async def list_lost_items(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        return []

    rows = (
        await db.execute(
            select(CampusLostItem, User.full_name)
            .outerjoin(User, User.id == CampusLostItem.claimed_by_user_id)
            .where(CampusLostItem.school_id == current_user.school_id)
            .order_by(CampusLostItem.created_at.desc())
            .limit(200)
        )
    ).all()
    return [
        LostItemOut(
            id=item.id,
            title=item.title,
            description=item.description,
            found_location=item.found_location,
            found_date=item.found_date,
            status=item.status,
            claimed_by_user_id=item.claimed_by_user_id,
            claimed_by_name=claimer_name,
            claimed_note=item.claimed_note,
            claimed_at=item.claimed_at,
            returned_at=item.returned_at,
            created_at=item.created_at,
        )
        for item, claimer_name in rows
    ]


@router.post("/lost-items", response_model=LostItemOut, status_code=status.HTTP_201_CREATED)
async def create_lost_item(
    payload: LostItemCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """School staff (principal, secretary, teacher) reports a found item."""
    if current_user.role not in SCHOOL_ADMIN_ROLES | {UserRole.teacher} or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Seul le personnel de l'ecole peut publier un objet trouve.")

    now = datetime.now(timezone.utc)
    item = CampusLostItem(
        id=str(uuid.uuid4()),
        school_id=current_user.school_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        found_location=_clean_optional(payload.found_location),
        found_date=payload.found_date or now.date(),
        status="found",
        created_by=current_user.id,
        created_at=now,
    )
    db.add(item)
    await db.commit()
    return LostItemOut(
        id=item.id,
        title=item.title,
        description=item.description,
        found_location=item.found_location,
        found_date=item.found_date,
        status=item.status,
        created_at=now,
    )


@router.post("/lost-items/{item_id}/claim", response_model=LostItemOut)
async def claim_lost_item(
    item_id: str,
    payload: LostItemClaimCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Parent (with enrolled child) or teacher claims a found item and notifies secretariat."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    if current_user.role == UserRole.parent:
        if not await _parent_enrolled_student_ids(db, current_user):
            raise HTTPException(status_code=403, detail="Aucun enfant inscrit trouve dans cet etablissement.")

    item = (
        await db.execute(
            select(CampusLostItem).where(
                CampusLostItem.id == item_id,
                CampusLostItem.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Objet trouve introuvable.")
    if item.status == "returned":
        raise HTTPException(status_code=409, detail="Cet objet a deja ete restitue.")

    now = datetime.now(timezone.utc)
    item.status = "claimed"
    item.claimed_by_user_id = current_user.id
    item.claimed_note = _clean_optional(payload.note)
    item.claimed_at = now

    admin_ids = await _school_admin_ids(db, current_user.school_id, exclude_user_id=current_user.id)
    for aid in admin_ids:
        await create_notification(
            db,
            user_id=aid,
            title=f"Objet reclame : {item.title}",
            content=_excerpt(
                f"{current_user.full_name} a signale que cet objet lui appartient"
                + (f" ({item.claimed_note})" if item.claimed_note else ".")
            ),
            type="INFO",
            school_id=current_user.school_id,
        )
    await db.commit()
    return LostItemOut(
        id=item.id,
        title=item.title,
        description=item.description,
        found_location=item.found_location,
        found_date=item.found_date,
        status=item.status,
        claimed_by_user_id=current_user.id,
        claimed_by_name=current_user.full_name,
        claimed_note=item.claimed_note,
        claimed_at=now,
        returned_at=item.returned_at,
        created_at=item.created_at,
    )


@router.patch("/lost-items/{item_id}/status", response_model=LostItemOut)
async def update_lost_item_status(
    item_id: str,
    payload: LostItemStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    rows = (
        await db.execute(
            select(CampusLostItem, User.full_name)
            .outerjoin(User, User.id == CampusLostItem.claimed_by_user_id)
            .where(
                CampusLostItem.id == item_id,
                CampusLostItem.school_id == current_user.school_id,
            )
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Objet introuvable.")

    item, claimer_name = rows[0]
    item.status = payload.status
    if payload.status == "returned":
        item.returned_at = datetime.now(timezone.utc)
    elif payload.status == "found":
        item.claimed_by_user_id = None
        item.claimed_note = None
        item.claimed_at = None
        item.returned_at = None
        claimer_name = None

    await db.commit()
    return LostItemOut(
        id=item.id,
        title=item.title,
        description=item.description,
        found_location=item.found_location,
        found_date=item.found_date,
        status=item.status,
        claimed_by_user_id=item.claimed_by_user_id,
        claimed_by_name=claimer_name,
        claimed_note=item.claimed_note,
        claimed_at=item.claimed_at,
        returned_at=item.returned_at,
        created_at=item.created_at,
    )


@router.delete("/lost-items/{item_id}")
async def delete_lost_item(
    item_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    item = (
        await db.execute(
            select(CampusLostItem).where(
                CampusLostItem.id == item_id,
                CampusLostItem.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Objet introuvable.")
    await db.delete(item)
    await db.commit()
    return {"status": "deleted"}


from app.modules.campus.routers.campus_activities import router as _activities_router  # noqa: E402
from app.modules.campus.routers.campus_community import router as _community_router  # noqa: E402

router.include_router(_activities_router)
router.include_router(_community_router)
