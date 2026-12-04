"""Campus Activities Router: Clubs, Field Trips (with Digital Consent), Competitions, Conferences & Solidarity."""
import uuid
from datetime import date, datetime, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import record_audit_event
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import ClassMember, School, Student, StudentParent, User, UserRole
from app.modules.campus.models import CampusActivity, CampusActivityRegistration
from app.modules.campus.routers.campus import (
    SCHOOL_ADMIN_ROLES,
    _clean_optional,
    _eligible_school_recipients,
    _excerpt,
    _parent_enrolled_student_ids,
    _require_campus_access,
    _school_admin_ids,
)
from app.utils.notifications import create_notification

router = APIRouter(tags=["Campus Activities"])

ACTIVITY_TYPE_LABELS = {
    "club": "Club / Atelier",
    "trip": "Sortie / Colonie",
    "competition": "Concours / Olympiade",
    "conference": "Conference",
    "solidarity": "Action solidaire",
}


class EnrolledChildOut(BaseModel):
    id: str
    full_name: str


class MyRegistrationSummary(BaseModel):
    id: str
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    status: str
    consent_granted: bool
    consented_at: Optional[datetime] = None


class CampusActivityCreate(BaseModel):
    activity_type: Literal["club", "trip", "competition", "conference", "solidarity"] = "club"
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=3, max_length=4000)
    organizer: Optional[str] = Field(default=None, max_length=160)
    location: Optional[str] = Field(default=None, max_length=200)
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    schedule_text: Optional[str] = Field(default=None, max_length=160)
    price_dzd: Optional[int] = Field(default=None, ge=0, le=1_000_000)
    max_spots: Optional[int] = Field(default=None, ge=1, le=10_000)
    requires_consent: bool = False
    target_schools: Literal["active", "all", "selected"] = "active"
    school_ids: list[str] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.ends_on is not None and self.starts_on is not None and self.ends_on < self.starts_on:
            raise ValueError("La date de fin doit suivre la date de debut.")
        return self


class CampusActivityOut(BaseModel):
    id: str
    school_id: str
    broadcast_group_id: Optional[str] = None
    is_network_wide: bool
    activity_type: str
    title: str
    description: str
    organizer: Optional[str] = None
    location: Optional[str] = None
    starts_on: Optional[date] = None
    ends_on: Optional[date] = None
    schedule_text: Optional[str] = None
    price_dzd: Optional[int] = None
    max_spots: Optional[int] = None
    requires_consent: bool
    is_active: bool
    created_at: datetime
    schools_count: int = 1
    registered_count: int = 0
    spots_left: Optional[int] = None
    my_registrations: list[MyRegistrationSummary] = Field(default_factory=list)


class ActivityRegistrationCreate(BaseModel):
    student_id: Optional[str] = None
    consent_granted: bool = False
    consent_note: Optional[str] = Field(default=None, max_length=400)


class ActivityRegistrationOut(BaseModel):
    id: str
    activity_id: str
    user_id: str
    user_name: Optional[str] = None
    student_id: Optional[str] = None
    student_name: Optional[str] = None
    status: str
    consent_granted: bool
    consented_at: Optional[datetime] = None
    consent_note: Optional[str] = None
    created_at: datetime


class ActivityRegistrationStatusUpdate(BaseModel):
    status: Literal["registered", "confirmed", "cancelled"]


@router.get("/my-children", response_model=list[EnrolledChildOut])
async def list_my_enrolled_children(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return enrolled children of the current parent in their school for 1-click activity enrollment."""
    _require_campus_access(current_user)
    if current_user.role != UserRole.parent or not current_user.school_id:
        return []

    rows = (
        await db.execute(
            select(Student.id, Student.full_name)
            .join(StudentParent, StudentParent.student_id == Student.id)
            .join(ClassMember, ClassMember.student_id == Student.id)
            .where(
                Student.school_id == current_user.school_id,
                StudentParent.school_id == current_user.school_id,
                ClassMember.school_id == current_user.school_id,
                StudentParent.parent_id == current_user.id,
            )
            .distinct()
            .order_by(Student.full_name.asc())
        )
    ).all()
    return [EnrolledChildOut(id=sid, full_name=name) for sid, name in rows]


@router.get("/activities", response_model=list[CampusActivityOut])
async def list_campus_activities(
    activity_type: Optional[Literal["club", "trip", "competition", "conference", "solidarity"]] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_campus_access(current_user)

    if current_user.role == UserRole.system_admin:
        stmt = select(CampusActivity).where(CampusActivity.is_active.is_(True))
        if activity_type:
            stmt = stmt.where(CampusActivity.activity_type == activity_type)
        rows = (await db.execute(stmt.order_by(CampusActivity.created_at.desc()).limit(400))).scalars().all()
        grouped: dict[str, tuple[CampusActivity, int]] = {}
        ordered_keys: list[str] = []
        for act in rows:
            key = act.broadcast_group_id or act.id
            if key not in grouped:
                grouped[key] = (act, 1)
                ordered_keys.append(key)
            else:
                prev_act, cnt = grouped[key]
                grouped[key] = (prev_act, cnt + 1)
        return [
            CampusActivityOut(
                id=grouped[k][0].id,
                school_id=grouped[k][0].school_id,
                broadcast_group_id=grouped[k][0].broadcast_group_id,
                is_network_wide=grouped[k][0].is_network_wide,
                activity_type=grouped[k][0].activity_type,
                title=grouped[k][0].title,
                description=grouped[k][0].description,
                organizer=grouped[k][0].organizer,
                location=grouped[k][0].location,
                starts_on=grouped[k][0].starts_on,
                ends_on=grouped[k][0].ends_on,
                schedule_text=grouped[k][0].schedule_text,
                price_dzd=grouped[k][0].price_dzd,
                max_spots=grouped[k][0].max_spots,
                requires_consent=grouped[k][0].requires_consent,
                is_active=grouped[k][0].is_active,
                created_at=grouped[k][0].created_at,
                schools_count=grouped[k][1],
            )
            for k in ordered_keys
        ]

    school_id = current_user.school_id
    assert school_id is not None

    stmt = select(CampusActivity).where(
        CampusActivity.school_id == school_id,
        CampusActivity.is_active.is_(True),
    )
    if activity_type:
        stmt = stmt.where(CampusActivity.activity_type == activity_type)
    activities = (await db.execute(stmt.order_by(CampusActivity.created_at.desc()).limit(200))).scalars().all()
    if not activities:
        return []

    act_ids = [a.id for a in activities]
    counts_map: dict[str, int] = dict(
        (
            await db.execute(
                select(CampusActivityRegistration.activity_id, func.count())
                .where(
                    CampusActivityRegistration.school_id == school_id,
                    CampusActivityRegistration.activity_id.in_(act_ids),
                    CampusActivityRegistration.status != "cancelled",
                )
                .group_by(CampusActivityRegistration.activity_id)
            )
        ).all()
    )

    my_rows = (
        await db.execute(
            select(CampusActivityRegistration, Student.full_name)
            .outerjoin(Student, Student.id == CampusActivityRegistration.student_id)
            .where(
                CampusActivityRegistration.school_id == school_id,
                CampusActivityRegistration.user_id == current_user.id,
                CampusActivityRegistration.activity_id.in_(act_ids),
                CampusActivityRegistration.status != "cancelled",
            )
            .order_by(CampusActivityRegistration.created_at.asc())
        )
    ).all()
    my_regs_map: dict[str, list[MyRegistrationSummary]] = {}
    for reg, student_name in my_rows:
        my_regs_map.setdefault(reg.activity_id, []).append(
            MyRegistrationSummary(
                id=reg.id,
                student_id=reg.student_id,
                student_name=student_name,
                status=reg.status,
                consent_granted=reg.consent_granted,
                consented_at=reg.consented_at,
            )
        )

    out: list[CampusActivityOut] = []
    for a in activities:
        reg_count = counts_map.get(a.id, 0)
        spots_left = max(0, a.max_spots - reg_count) if a.max_spots is not None else None
        out.append(
            CampusActivityOut(
                id=a.id,
                school_id=a.school_id,
                broadcast_group_id=a.broadcast_group_id,
                is_network_wide=a.is_network_wide,
                activity_type=a.activity_type,
                title=a.title,
                description=a.description,
                organizer=a.organizer,
                location=a.location,
                starts_on=a.starts_on,
                ends_on=a.ends_on,
                schedule_text=a.schedule_text,
                price_dzd=a.price_dzd,
                max_spots=a.max_spots,
                requires_consent=a.requires_consent,
                is_active=a.is_active,
                created_at=a.created_at,
                schools_count=1,
                registered_count=reg_count,
                spots_left=spots_left,
                my_registrations=my_regs_map.get(a.id, []),
            )
        )
    return out


@router.post("/activities", response_model=CampusActivityOut, status_code=status.HTTP_201_CREATED)
async def create_campus_activity(
    payload: CampusActivityCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Principal/Secretary: create a school activity. SuperAdmin: broadcast across schools."""
    if current_user.role not in SCHOOL_ADMIN_ROLES | {UserRole.system_admin}:
        raise HTTPException(
            status_code=403,
            detail="Seuls la direction, le secretariat ou le SuperAdmin peuvent creer une activite.",
        )

    now = datetime.now(timezone.utc)
    title = payload.title.strip()
    description = payload.description.strip()
    organizer = _clean_optional(payload.organizer)
    location = _clean_optional(payload.location)
    schedule_text = _clean_optional(payload.schedule_text)
    requires_consent = True if payload.activity_type == "trip" else payload.requires_consent
    type_label = ACTIVITY_TYPE_LABELS[payload.activity_type]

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
        first_act: Optional[CampusActivity] = None
        for school in schools:
            act = CampusActivity(
                id=str(uuid.uuid4()),
                school_id=school.id,
                broadcast_group_id=group_id,
                is_network_wide=True,
                activity_type=payload.activity_type,
                title=title,
                description=description,
                organizer=organizer,
                location=location,
                starts_on=payload.starts_on,
                ends_on=payload.ends_on,
                schedule_text=schedule_text,
                price_dzd=payload.price_dzd,
                max_spots=payload.max_spots,
                requires_consent=requires_consent,
                is_active=True,
                created_by=current_user.id,
                created_at=now,
                updated_at=now,
            )
            db.add(act)
            if first_act is None:
                first_act = act
            recipients = await _eligible_school_recipients(db, school.id)
            for uid in recipients:
                await create_notification(
                    db,
                    user_id=uid,
                    title=f"{type_label} Wasel Edu : {title}",
                    content=_excerpt(description),
                    type="ANNOUNCEMENT",
                    school_id=school.id,
                )

        assert first_act is not None
        await record_audit_event(
            db,
            action="campus.activity_broadcast",
            actor=current_user,
            school_id=None,
            resource_type="campus_activity",
            resource_id=group_id,
            method=request.method,
            path=request.url.path,
            metadata={"title": title, "activity_type": payload.activity_type, "schools_count": len(schools)},
        )
        await db.commit()
        return CampusActivityOut(
            id=first_act.id,
            school_id=first_act.school_id,
            broadcast_group_id=group_id,
            is_network_wide=True,
            activity_type=first_act.activity_type,
            title=first_act.title,
            description=first_act.description,
            organizer=first_act.organizer,
            location=first_act.location,
            starts_on=first_act.starts_on,
            ends_on=first_act.ends_on,
            schedule_text=first_act.schedule_text,
            price_dzd=first_act.price_dzd,
            max_spots=first_act.max_spots,
            requires_consent=first_act.requires_consent,
            is_active=True,
            created_at=now,
            schools_count=len(schools),
            registered_count=0,
            spots_left=first_act.max_spots,
        )

    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Etablissement manquant.")
    school_id = current_user.school_id
    act = CampusActivity(
        id=str(uuid.uuid4()),
        school_id=school_id,
        broadcast_group_id=None,
        is_network_wide=False,
        activity_type=payload.activity_type,
        title=title,
        description=description,
        organizer=organizer,
        location=location,
        starts_on=payload.starts_on,
        ends_on=payload.ends_on,
        schedule_text=schedule_text,
        price_dzd=payload.price_dzd,
        max_spots=payload.max_spots,
        requires_consent=requires_consent,
        is_active=True,
        created_by=current_user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(act)
    recipients = await _eligible_school_recipients(db, school_id, exclude_user_id=current_user.id)
    for uid in recipients:
        await create_notification(
            db,
            user_id=uid,
            title=f"{type_label} : {title}",
            content=_excerpt(description),
            type="ANNOUNCEMENT",
            school_id=school_id,
        )
    await record_audit_event(
        db,
        action="campus.activity_created",
        actor=current_user,
        school_id=school_id,
        resource_type="campus_activity",
        resource_id=act.id,
        method=request.method,
        path=request.url.path,
        metadata={"title": title, "activity_type": payload.activity_type, "recipients": len(recipients)},
    )
    await db.commit()
    return CampusActivityOut(
        id=act.id,
        school_id=school_id,
        broadcast_group_id=None,
        is_network_wide=False,
        activity_type=act.activity_type,
        title=act.title,
        description=act.description,
        organizer=act.organizer,
        location=act.location,
        starts_on=act.starts_on,
        ends_on=act.ends_on,
        schedule_text=act.schedule_text,
        price_dzd=act.price_dzd,
        max_spots=act.max_spots,
        requires_consent=act.requires_consent,
        is_active=True,
        created_at=now,
        schools_count=1,
        registered_count=0,
        spots_left=act.max_spots,
    )


@router.delete("/activities/{activity_id}")
async def delete_campus_activity(
    activity_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES | {UserRole.system_admin}:
        raise HTTPException(status_code=403, detail="Non autorise.")

    if current_user.role == UserRole.system_admin:
        act = (await db.execute(select(CampusActivity).where(CampusActivity.id == activity_id))).scalar_one_or_none()
        if not act:
            raise HTTPException(status_code=404, detail="Activite introuvable.")
        if act.broadcast_group_id:
            group_rows = (
                await db.execute(
                    select(CampusActivity).where(CampusActivity.broadcast_group_id == act.broadcast_group_id)
                )
            ).scalars().all()
            for row in group_rows:
                await db.delete(row)
        else:
            await db.delete(act)
        await record_audit_event(
            db,
            action="campus.activity_deleted",
            actor=current_user,
            school_id=None,
            resource_type="campus_activity",
            resource_id=activity_id,
            method=request.method,
            path=request.url.path,
            metadata={"title": act.title},
        )
        await db.commit()
        return {"status": "deleted"}

    act = (
        await db.execute(
            select(CampusActivity).where(
                CampusActivity.id == activity_id,
                CampusActivity.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not act:
        raise HTTPException(status_code=404, detail="Activite introuvable.")
    if act.is_network_wide:
        raise HTTPException(status_code=403, detail="Seul le SuperAdmin peut supprimer une activite reseau.")
    await db.delete(act)
    await record_audit_event(
        db,
        action="campus.activity_deleted",
        actor=current_user,
        school_id=current_user.school_id,
        resource_type="campus_activity",
        resource_id=act.id,
        method=request.method,
        path=request.url.path,
        metadata={"title": act.title},
    )
    await db.commit()
    return {"status": "deleted"}


@router.post("/activities/{activity_id}/register", response_model=ActivityRegistrationOut, status_code=status.HTTP_201_CREATED)
async def register_for_activity(
    activity_id: str,
    payload: ActivityRegistrationCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Enroll a child (parent) or RSVP (parent/teacher) with optional digital parental authorization."""
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve aux membres d'un etablissement.")

    school_id = current_user.school_id
    act = (
        await db.execute(
            select(CampusActivity).where(
                CampusActivity.id == activity_id,
                CampusActivity.school_id == school_id,
                CampusActivity.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if not act:
        raise HTTPException(status_code=404, detail="Activite introuvable.")

    student_id = payload.student_id
    student_name: Optional[str] = None
    if current_user.role == UserRole.parent:
        enrolled_ids = await _parent_enrolled_student_ids(db, current_user)
        if not enrolled_ids:
            raise HTTPException(status_code=403, detail="Aucun enfant inscrit trouve dans cet etablissement.")
        if act.activity_type in ("club", "trip", "competition"):
            if student_id:
                if student_id not in enrolled_ids:
                    raise HTTPException(status_code=403, detail="Eleve non rattache a votre compte.")
            else:
                student_id = enrolled_ids[0]
        elif student_id and student_id not in enrolled_ids:
            raise HTTPException(status_code=403, detail="Eleve non rattache a votre compte.")

        if student_id:
            student_name = (
                await db.execute(select(Student.full_name).where(Student.id == student_id))
            ).scalar_one_or_none()

    if act.requires_consent and current_user.role == UserRole.parent and not payload.consent_granted:
        raise HTTPException(
            status_code=422,
            detail="L'autorisation parentale numerique est obligatoire pour cette sortie ou activite.",
        )

    dup_stmt = select(CampusActivityRegistration.id).where(
        CampusActivityRegistration.school_id == school_id,
        CampusActivityRegistration.activity_id == act.id,
        CampusActivityRegistration.user_id == current_user.id,
        CampusActivityRegistration.status != "cancelled",
    )
    if student_id:
        dup_stmt = dup_stmt.where(CampusActivityRegistration.student_id == student_id)
    else:
        dup_stmt = dup_stmt.where(CampusActivityRegistration.student_id.is_(None))
    if (await db.execute(dup_stmt)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Inscription deja enregistree.")

    if act.max_spots is not None:
        active_count = (
            await db.execute(
                select(func.count()).where(
                    CampusActivityRegistration.school_id == school_id,
                    CampusActivityRegistration.activity_id == act.id,
                    CampusActivityRegistration.status != "cancelled",
                )
            )
        ).scalar_one()
        if active_count >= act.max_spots:
            raise HTTPException(status_code=409, detail="Plus aucune place disponible pour cette activite.")

    now = datetime.now(timezone.utc)
    consent_granted = bool(payload.consent_granted)
    reg = CampusActivityRegistration(
        id=str(uuid.uuid4()),
        school_id=school_id,
        activity_id=act.id,
        user_id=current_user.id,
        student_id=student_id,
        status="registered",
        consent_granted=consent_granted,
        consented_at=now if consent_granted else None,
        consent_note=_clean_optional(payload.consent_note),
        created_at=now,
    )
    db.add(reg)

    admin_ids = await _school_admin_ids(db, school_id, exclude_user_id=current_user.id)
    consent_suffix = " (autorisation parentale signee)" if consent_granted else ""
    for aid in admin_ids:
        await create_notification(
            db,
            user_id=aid,
            title=f"Inscription activite : {act.title}",
            content=_excerpt(
                f"{current_user.full_name}"
                + (f" — Eleve : {student_name}" if student_name else "")
                + consent_suffix
            ),
            type="INFO",
            school_id=school_id,
        )
    await db.commit()
    return ActivityRegistrationOut(
        id=reg.id,
        activity_id=act.id,
        user_id=current_user.id,
        user_name=current_user.full_name,
        student_id=student_id,
        student_name=student_name,
        status=reg.status,
        consent_granted=reg.consent_granted,
        consented_at=reg.consented_at,
        consent_note=reg.consent_note,
        created_at=now,
    )


@router.delete("/activities/{activity_id}/register/{registration_id}")
async def cancel_activity_registration(
    activity_id: str,
    registration_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    _require_campus_access(current_user)
    if current_user.role == UserRole.system_admin or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Non autorise.")

    reg = (
        await db.execute(
            select(CampusActivityRegistration).where(
                CampusActivityRegistration.id == registration_id,
                CampusActivityRegistration.activity_id == activity_id,
                CampusActivityRegistration.school_id == current_user.school_id,
            )
        )
    ).scalar_one_or_none()
    if not reg:
        raise HTTPException(status_code=404, detail="Inscription introuvable.")
    if current_user.role not in SCHOOL_ADMIN_ROLES and reg.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Vous ne pouvez annuler que vos propres inscriptions.")
    reg.status = "cancelled"
    await db.commit()
    return {"status": "cancelled"}


@router.get("/activities/{activity_id}/registrations", response_model=list[ActivityRegistrationOut])
async def list_activity_registrations(
    activity_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    rows = (
        await db.execute(
            select(CampusActivityRegistration, User.full_name, Student.full_name)
            .outerjoin(User, User.id == CampusActivityRegistration.user_id)
            .outerjoin(Student, Student.id == CampusActivityRegistration.student_id)
            .where(
                CampusActivityRegistration.school_id == current_user.school_id,
                CampusActivityRegistration.activity_id == activity_id,
            )
            .order_by(CampusActivityRegistration.created_at.desc())
        )
    ).all()
    return [
        ActivityRegistrationOut(
            id=reg.id,
            activity_id=reg.activity_id,
            user_id=reg.user_id,
            user_name=user_name,
            student_id=reg.student_id,
            student_name=student_name,
            status=reg.status,
            consent_granted=reg.consent_granted,
            consented_at=reg.consented_at,
            consent_note=reg.consent_note,
            created_at=reg.created_at,
        )
        for reg, user_name, student_name in rows
    ]


@router.patch("/activities/registrations/{registration_id}", response_model=ActivityRegistrationOut)
async def update_activity_registration_status(
    registration_id: str,
    payload: ActivityRegistrationStatusUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role not in SCHOOL_ADMIN_ROLES or not current_user.school_id:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")

    rows = (
        await db.execute(
            select(CampusActivityRegistration, User.full_name, Student.full_name)
            .outerjoin(User, User.id == CampusActivityRegistration.user_id)
            .outerjoin(Student, Student.id == CampusActivityRegistration.student_id)
            .where(
                CampusActivityRegistration.id == registration_id,
                CampusActivityRegistration.school_id == current_user.school_id,
            )
        )
    ).all()
    if not rows:
        raise HTTPException(status_code=404, detail="Inscription introuvable.")

    reg, user_name, student_name = rows[0]
    reg.status = payload.status
    await db.commit()
    return ActivityRegistrationOut(
        id=reg.id,
        activity_id=reg.activity_id,
        user_id=reg.user_id,
        user_name=user_name,
        student_id=reg.student_id,
        student_name=student_name,
        status=reg.status,
        consent_granted=reg.consent_granted,
        consented_at=reg.consented_at,
        consent_note=reg.consent_note,
        created_at=reg.created_at,
    )
