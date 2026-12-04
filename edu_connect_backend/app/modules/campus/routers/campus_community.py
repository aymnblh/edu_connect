"""Campus Community Router (Wave 3): Moderated Books/Uniforms Exchange & Verified Parent Carpooling."""
import uuid
from datetime import datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import User, UserRole
from app.modules.campus.models import CampusCommunityInterest, CampusCommunityListing
from app.modules.campus.routers.campus import (
    SCHOOL_ADMIN_ROLES,
    _clean_optional,
    _excerpt,
    _parent_enrolled_student_ids,
    _require_campus_access,
    _school_admin_ids,
)
from app.utils.notifications import create_notification

router = APIRouter(tags=["Campus Community"])


class CommunityListingCreate(BaseModel):
    listing_type: Literal["books_uniforms", "carpool"] = "books_uniforms"
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=3, max_length=3000)
    # Books & uniforms
    grade_level: Optional[str] = Field(default=None, max_length=60)
    condition: Optional[Literal["new", "good", "fair"]] = None
    is_free: bool = True
    price_dzd: Optional[int] = Field(default=None, ge=0, le=500_000)
    # Carpool
    neighborhood: Optional[str] = Field(default=None, max_length=160)
    schedule_days: Optional[str] = Field(default=None, max_length=160)
    seats_available: Optional[int] = Field(default=None, ge=1, le=8)
    direction: Optional[Literal["round_trip", "to_school", "from_school"]] = None

    @model_validator(mode="after")
    def validate_by_type(self):
        if self.listing_type == "carpool":
            if not _clean_optional(self.neighborhood):
                raise ValueError("Le quartier de depart est obligatoire pour le covoiturage.")
            self.is_free = True
            self.price_dzd = None
        else:
            if self.is_free:
                self.price_dzd = None
        return self


class CommunityListingModerate(BaseModel):
    moderation_status: Literal["approved", "rejected", "closed"]
    moderation_note: Optional[str] = Field(default=None, max_length=300)


class CommunityListingOut(BaseModel):
    id: str
    listing_type: str
    title: str
    description: str
    grade_level: Optional[str] = None
    condition: Optional[str] = None
    is_free: bool
    price_dzd: Optional[int] = None
    neighborhood: Optional[str] = None
    schedule_days: Optional[str] = None
    seats_available: Optional[int] = None
    direction: Optional[str] = None
    moderation_status: str
    moderation_note: Optional[str] = None
    author_id: str
    author_name: Optional[str] = None
    is_mine: bool = False
    interest_count: Optional[int] = None
    my_interest_sent: bool = False
    created_at: datetime


class CommunityInterestCreate(BaseModel):
    message: str = Field(min_length=2, max_length=500)


class CommunityInterestOut(BaseModel):
    id: str
    listing_id: str
    user_id: str
    sender_name: Optional[str] = None
    message: str
    created_at: datetime


@router.get("/community", response_model=list[CommunityListingOut])
async def list_community_listings(
    listing_type: Optional[Literal["books_uniforms", "carpool"]] = Query(default=None),
    include_pending: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List school-internal community listings. Carpool is restricted to verified enrolled parents & admins."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        return []

    school_id = current_user.school_id
    is_admin = current_user.role in SCHOOL_ADMIN_ROLES
    can_access_carpool = is_admin
    if current_user.role == UserRole.parent:
        can_access_carpool = bool(await _parent_enrolled_student_ids(db, current_user))

    if listing_type == "carpool" and not can_access_carpool:
        return []

    stmt = (
        select(CampusCommunityListing, User.full_name)
        .outerjoin(User, User.id == CampusCommunityListing.author_id)
        .where(CampusCommunityListing.school_id == school_id)
    )
    if listing_type:
        stmt = stmt.where(CampusCommunityListing.listing_type == listing_type)
    elif not can_access_carpool:
        stmt = stmt.where(CampusCommunityListing.listing_type != "carpool")

    if is_admin:
        if not include_pending:
            stmt = stmt.where(CampusCommunityListing.moderation_status != "rejected")
    else:
        stmt = stmt.where(
            or_(
                CampusCommunityListing.moderation_status == "approved",
                CampusCommunityListing.author_id == current_user.id,
            )
        )

    rows = (await db.execute(stmt.order_by(CampusCommunityListing.created_at.desc()).limit(200))).all()
    if not rows:
        return []

    listing_ids = [item.id for item, _ in rows]
    my_sent_ids = set(
        (
            await db.execute(
                select(CampusCommunityInterest.listing_id).where(
                    CampusCommunityInterest.school_id == school_id,
                    CampusCommunityInterest.user_id == current_user.id,
                    CampusCommunityInterest.listing_id.in_(listing_ids),
                )
            )
        ).scalars().all()
    )

    visible_count_ids = [
        item.id for item, _ in rows if is_admin or item.author_id == current_user.id
    ]
    counts_map: dict[str, int] = {}
    if visible_count_ids:
        counts_map = dict(
            (
                await db.execute(
                    select(CampusCommunityInterest.listing_id, func.count())
                    .where(
                        CampusCommunityInterest.school_id == school_id,
                        CampusCommunityInterest.listing_id.in_(visible_count_ids),
                    )
                    .group_by(CampusCommunityInterest.listing_id)
                )
            ).all()
        )

    return [
        CommunityListingOut(
            id=item.id,
            listing_type=item.listing_type,
            title=item.title,
            description=item.description,
            grade_level=item.grade_level,
            condition=item.condition,
            is_free=item.is_free,
            price_dzd=item.price_dzd,
            neighborhood=item.neighborhood,
            schedule_days=item.schedule_days,
            seats_available=item.seats_available,
            direction=item.direction,
            moderation_status=item.moderation_status,
            moderation_note=item.moderation_note,
            author_id=item.author_id,
            author_name=author_name,
            is_mine=item.author_id == current_user.id,
            interest_count=counts_map.get(item.id, 0) if item.id in visible_count_ids else None,
            my_interest_sent=item.id in my_sent_ids,
            created_at=item.created_at,
        )
        for item, author_name in rows
    ]


@router.post("/community", response_model=CommunityListingOut, status_code=status.HTTP_201_CREATED)
async def create_community_listing(
    payload: CommunityListingCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Create a books/uniforms or carpool listing. Parent/teacher submissions require secretariat approval."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve aux membres d'un etablissement.")

    school_id = current_user.school_id
    is_admin = current_user.role in SCHOOL_ADMIN_ROLES

    if current_user.role == UserRole.parent:
        if not await _parent_enrolled_student_ids(db, current_user):
            raise HTTPException(
                status_code=403,
                detail="Seuls les parents ayant un enfant inscrit dans l'ecole peuvent publier dans l'entraide.",
            )
    elif payload.listing_type == "carpool" and not is_admin:
        raise HTTPException(
            status_code=403,
            detail="Le covoiturage est reserve aux parents d'eleves inscrits et a la direction.",
        )

    now = datetime.now(timezone.utc)
    mod_status = "approved" if is_admin else "pending"
    listing = CampusCommunityListing(
        id=str(uuid.uuid4()),
        school_id=school_id,
        listing_type=payload.listing_type,
        title=payload.title.strip(),
        description=payload.description.strip(),
        grade_level=_clean_optional(payload.grade_level),
        condition=payload.condition,
        is_free=payload.is_free,
        price_dzd=payload.price_dzd,
        neighborhood=_clean_optional(payload.neighborhood),
        schedule_days=_clean_optional(payload.schedule_days),
        seats_available=payload.seats_available,
        direction=payload.direction,
        moderation_status=mod_status,
        moderated_by=current_user.id if is_admin else None,
        moderated_at=now if is_admin else None,
        author_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(listing)

    if mod_status == "pending":
        admin_ids = await _school_admin_ids(db, school_id, exclude_user_id=current_user.id)
        kind_label = "Covoiturage" if payload.listing_type == "carpool" else "Bourse livres/uniformes"
        for aid in admin_ids:
            await create_notification(
                db,
                user_id=aid,
                title=f"Annonce Entraide a valider ({kind_label})",
                content=_excerpt(f"{current_user.full_name} : {listing.title}"),
                type="INFO",
                school_id=school_id,
            )

    await record_audit_event(
        db,
        action="campus.community_created",
        actor=current_user,
        school_id=school_id,
        resource_type="campus_community_listing",
        resource_id=listing.id,
        method=request.method,
        path=request.url.path,
        metadata={"listing_type": payload.listing_type, "moderation_status": mod_status},
    )
    await db.commit()
    return CommunityListingOut(
        id=listing.id,
        listing_type=listing.listing_type,
        title=listing.title,
        description=listing.description,
        grade_level=listing.grade_level,
        condition=listing.condition,
        is_free=listing.is_free,
        price_dzd=listing.price_dzd,
        neighborhood=listing.neighborhood,
        schedule_days=listing.schedule_days,
        seats_available=listing.seats_available,
        direction=listing.direction,
        moderation_status=listing.moderation_status,
        author_id=current_user.id,
        author_name=current_user.full_name,
        is_mine=True,
        interest_count=0,
        my_interest_sent=False,
        created_at=now,
    )


@router.patch("/community/{listing_id}/moderate", response_model=CommunityListingOut)
async def moderate_community_listing(
    listing_id: str,
    payload: CommunityListingModerate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary approves, rejects, or closes a listing (author may also close their own)."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    rows = (
        await db.execute(
            select(CampusCommunityListing, User.full_name)
            .outerjoin(User, User.id == CampusCommunityListing.author_id)
            .where(
                CampusCommunityListing.id == listing_id,
                CampusCommunityListing.school_id == current_user.school_id,
            )
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Annonce introuvable.")

    listing, author_name = rows[0]
    is_admin = current_user.role in SCHOOL_ADMIN_ROLES
    if not is_admin:
        if listing.author_id != current_user.id or payload.moderation_status != "closed":
            raise HTTPException(
                status_code=403,
                detail="Seuls la direction et le secretariat peuvent valider ou refuser une annonce.",
            )

    now = datetime.now(timezone.utc)
    listing.moderation_status = payload.moderation_status
    listing.moderation_note = _clean_optional(payload.moderation_note)
    listing.moderated_by = current_user.id
    listing.moderated_at = now
    listing.updated_at = now

    if is_admin and listing.author_id != current_user.id and payload.moderation_status in ("approved", "rejected"):
        status_fr = "approuvee et publiee" if payload.moderation_status == "approved" else "refusee"
        await create_notification(
            db,
            user_id=listing.author_id,
            title=f"Entraide : annonce {status_fr}",
            content=_excerpt(
                f"Votre annonce « {listing.title} » a ete {status_fr}."
                + (f" Note : {listing.moderation_note}" if listing.moderation_note else "")
            ),
            type="INFO",
            school_id=current_user.school_id,
        )

    await record_audit_event(
        db,
        action="campus.community_moderated",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="campus_community_listing",
        resource_id=listing.id,
        method=request.method,
        path=request.url.path,
        metadata={"moderation_status": payload.moderation_status},
    )
    await db.commit()
    return CommunityListingOut(
        id=listing.id,
        listing_type=listing.listing_type,
        title=listing.title,
        description=listing.description,
        grade_level=listing.grade_level,
        condition=listing.condition,
        is_free=listing.is_free,
        price_dzd=listing.price_dzd,
        neighborhood=listing.neighborhood,
        schedule_days=listing.schedule_days,
        seats_available=listing.seats_available,
        direction=listing.direction,
        moderation_status=listing.moderation_status,
        moderation_note=listing.moderation_note,
        author_id=listing.author_id,
        author_name=author_name,
        is_mine=listing.author_id == current_user.id,
        created_at=listing.created_at,
    )


@router.delete("/community/{listing_id}")
async def delete_community_listing(
    listing_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    listing = (
        await db.execute(
            select(CampusCommunityListing).where(
                CampusCommunityListing.id == listing_id,
                CampusCommunityListing.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Annonce introuvable.")
    if current_user.role not in SCHOOL_ADMIN_ROLES and listing.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Non autorise.")
    await db.delete(listing)
    await db.commit()
    return {"status": "deleted"}


@router.post("/community/{listing_id}/interest", response_model=CommunityInterestOut, status_code=status.HTTP_201_CREATED)
async def send_community_interest(
    listing_id: str,
    payload: CommunityInterestCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Verified school member sends a private in-app contact message to the listing author."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    school_id = current_user.school_id
    listing = (
        await db.execute(
            select(CampusCommunityListing).where(
                CampusCommunityListing.id == listing_id,
                CampusCommunityListing.school_id == school_id,
                CampusCommunityListing.moderation_status == "approved",
            )
        )
    ).scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Annonce introuvable ou non publiee.")
    if listing.author_id == current_user.id:
        raise HTTPException(status_code=400, detail="Vous etes l'auteur de cette annonce.")

    if current_user.role == UserRole.parent:
        if not await _parent_enrolled_student_ids(db, current_user):
            raise HTTPException(status_code=403, detail="Aucun enfant inscrit trouve dans cet etablissement.")
    elif listing.listing_type == "carpool" and current_user.role not in SCHOOL_ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Reserve aux parents d'eleves inscrits.")

    now = datetime.now(timezone.utc)
    interest = CampusCommunityInterest(
        id=str(uuid.uuid4()),
        school_id=school_id,
        listing_id=listing.id,
        user_id=current_user.id,
        message=payload.message.strip(),
        created_at=now,
    )
    db.add(interest)

    await create_notification(
        db,
        user_id=listing.author_id,
        title=f"Entraide — Reponse a « {listing.title} »",
        content=_excerpt(f"{current_user.full_name} : {interest.message}"),
        type="INFO",
        school_id=school_id,
    )
    await db.commit()
    return CommunityInterestOut(
        id=interest.id,
        listing_id=listing.id,
        user_id=current_user.id,
        sender_name=current_user.full_name,
        message=interest.message,
        created_at=now,
    )


@router.get("/community/{listing_id}/interests", response_model=list[CommunityInterestOut])
async def list_community_interests(
    listing_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Only the listing author or school administration can read private contact responses."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    listing = (
        await db.execute(
            select(CampusCommunityListing).where(
                CampusCommunityListing.id == listing_id,
                CampusCommunityListing.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Annonce introuvable.")
    if current_user.role not in SCHOOL_ADMIN_ROLES and listing.author_id != current_user.id:
        raise HTTPException(status_code=403, detail="Acces reserve a l'auteur ou a la direction.")

    rows = (
        await db.execute(
            select(CampusCommunityInterest, User.full_name)
            .outerjoin(User, User.id == CampusCommunityInterest.user_id)
            .where(
                CampusCommunityInterest.school_id == current_user.school_id,
                CampusCommunityInterest.listing_id == listing.id,
            )
            .order_by(CampusCommunityInterest.created_at.desc())
        )
    ).all()
    return [
        CommunityInterestOut(
            id=item.id,
            listing_id=item.listing_id,
            user_id=item.user_id,
            sender_name=sender_name,
            message=item.message,
            created_at=item.created_at,
        )
        for item, sender_name in rows
    ]
