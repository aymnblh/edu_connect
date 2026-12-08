"""Official student documents router: 1-click PDF generation with QR verification.

Supports:
- Attestation d'inscription (`attestation_inscription`)
- Attestation de scolarite (`attestation_scolarite`)
- Recu de paiement officiel (`recu_paiement`)

Workflow:
1. Parent/student submits a request (or administration issues directly in 1 click).
2. Secretary / Director clicks "Generer PDF (1 clic)" -> assigns official reference
   number, cryptographic QR verification code, immutable snapshot, notifies parent,
   and serves a direct downloadable PDF with embedded vector QR code.
3. Anyone scanning the QR code verifies authenticity on `/public/documents/{code}`
   without an account (protected by PostgreSQL RLS + IP rate limit).
"""
from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.audit import record_audit_event
from app.core.config import settings
from app.core.rate_limit import check_rate_limit
from app.core.rls import set_official_document_verify_code
from app.core.security import get_current_user
from app.db.database import get_db
from app.models import (
    Class,
    ClassMember,
    School,
    Semester,
    Student,
    StudentParent,
    TuitionInvoice,
    TuitionPayment,
    User,
    UserRole,
)
from app.modules.documents.models import OfficialDocument
from app.modules.documents.qr_pdf import render_official_document_pdf
from app.modules.finance.fees import dec, money
from app.modules.schools.calendar import ALGERIA_TZ, school_year_label
from app.utils.notifications import create_notification

router = APIRouter(prefix="/documents", tags=["Official Documents"])
public_router = APIRouter(prefix="/public/documents", tags=["Official Documents"])

ADMIN_ROLES = {UserRole.principal, UserRole.secretary}
DocumentType = Literal["attestation_inscription", "attestation_scolarite", "recu_paiement"]

_REF_PREFIX = {
    "attestation_inscription": "ATT-INS",
    "attestation_scolarite": "ATT-SCO",
    "recu_paiement": "REC-OFF",
}

_DOC_LABELS_FR = {
    "attestation_inscription": "Attestation d'inscription",
    "attestation_scolarite": "Attestation de scolarite",
    "recu_paiement": "Recu de paiement officiel",
}


def _clean_optional(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    return cleaned or None


def _require_admin(user: User) -> str:
    if user.role not in ADMIN_ROLES:
        raise HTTPException(status_code=403, detail="Reserve a la direction et au secretariat.")
    if not user.school_id:
        raise HTTPException(status_code=400, detail="Utilisateur non assigne a un etablissement.")
    return user.school_id


def _new_reference_number(doc_type: str, now: datetime) -> str:
    prefix = _REF_PREFIX.get(doc_type, "DOC")
    stamp = now.astimezone(ALGERIA_TZ).strftime("%Y%m%d")
    return f"{prefix}-{stamp}-{secrets.token_hex(3).upper()}"


def _resolve_verify_url(request: Request, verify_code: str) -> str:
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    allowed = [o.rstrip("/") for o in settings.allowed_cors_origins]
    if origin and (origin in allowed or (not settings.is_production and origin.startswith(("http://localhost", "http://127.0.0.1")))):
        base = origin
    elif allowed:
        base = allowed[0]
    else:
        base = str(request.base_url).rstrip("/")
    return f"{base}/verify-document/{verify_code}"


def _official_docs_settings(school: School | None) -> dict:
    raw = ((school.tenant_config or {}).get("official_docs") or {}) if school else {}
    return {
        "ministry_name": raw.get("ministry_name") or "",
        "education_directorate": raw.get("education_directorate") or "",
        "school_subtitle": raw.get("school_subtitle") or "",
        "school_city": raw.get("school_city") or "Alger",
        "school_address": raw.get("school_address") or "",
        "school_phone": raw.get("school_phone") or "",
        "registration_number": raw.get("registration_number") or "",
        "director_title": raw.get("director_title") or "Le Directeur",
        "director_name": raw.get("director_name") or "",
    }


async def _school_admin_ids(db: AsyncSession, school_id: str) -> list[str]:
    res = await db.execute(
        select(User.id).where(
            User.school_id == school_id,
            User.role.in_([UserRole.principal, UserRole.secretary]),
            User.deactivated_at.is_(None),
        )
    )
    return list(res.scalars().all())


async def _student_parent_ids(db: AsyncSession, school_id: str, student_id: str) -> list[str]:
    res = await db.execute(
        select(StudentParent.parent_id).where(
            StudentParent.school_id == school_id,
            StudentParent.student_id == student_id,
        )
    )
    return list(res.scalars().all())


async def _assert_parent_child(db: AsyncSession, user: User, student_id: str) -> Student:
    if not user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")
    linked = (
        await db.execute(
            select(StudentParent.student_id).where(
                StudentParent.school_id == user.school_id,
                StudentParent.parent_id == user.id,
                StudentParent.student_id == student_id,
            )
        )
    ).scalar_one_or_none()
    if linked is None:
        raise HTTPException(status_code=403, detail="Etudiant non rattache a votre compte.")
    student = await db.get(Student, student_id)
    if student is None or student.school_id != user.school_id:
        raise HTTPException(status_code=404, detail="Etudiant introuvable.")
    return student


async def _current_academic_year(db: AsyncSession, school_id: str) -> str:
    sem = (
        await db.execute(
            select(Semester.academic_year)
            .where(Semester.school_id == school_id, Semester.is_active.is_(True))
            .limit(1)
        )
    ).scalar_one_or_none()
    return sem or school_year_label()


async def _student_class_name(db: AsyncSession, school_id: str, student_id: str) -> Optional[str]:
    row = (
        await db.execute(
            select(Class.name)
            .join(ClassMember, ClassMember.class_id == Class.id)
            .where(
                ClassMember.school_id == school_id,
                ClassMember.student_id == student_id,
                Class.archived_at.is_(None),
            )
            .order_by(Class.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row:
        return row
    return (
        await db.execute(
            select(Class.name)
            .join(ClassMember, ClassMember.class_id == Class.id)
            .where(ClassMember.school_id == school_id, ClassMember.student_id == student_id)
            .order_by(Class.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _load_payment_snapshot(
    db: AsyncSession,
    *,
    school_id: str,
    student_id: str,
    payment_id: str,
) -> tuple[TuitionPayment, dict]:
    payment = (
        await db.execute(
            select(TuitionPayment)
            .options(selectinload(TuitionPayment.invoice).selectinload(TuitionInvoice.payments))
            .where(
                TuitionPayment.id == payment_id,
                TuitionPayment.school_id == school_id,
                TuitionPayment.student_id == student_id,
            )
        )
    ).scalar_one_or_none()
    if payment is None:
        raise HTTPException(status_code=404, detail="Paiement introuvable pour cet etudiant.")
    invoice = payment.invoice
    paid_up_to = Decimal("0")
    if invoice is not None:
        for item in invoice.payments or []:
            if item.paid_at <= payment.paid_at:
                paid_up_to += dec(item.amount)
        if paid_up_to == 0:
            paid_up_to = dec(payment.amount)
        remaining_after = max(dec(invoice.amount_due) - paid_up_to, Decimal("0"))
        amount_due = money(invoice.amount_due)
        invoice_label = invoice.label
    else:
        remaining_after = Decimal("0")
        amount_due = money(payment.amount)
        invoice_label = "Frais de scolarite"
    return payment, {
        "payment_id": payment.id,
        "receipt_number": payment.receipt_number,
        "invoice_label": invoice_label,
        "amount": money(payment.amount),
        "amount_due": amount_due,
        "remaining_after": money(remaining_after),
        "payment_method": payment.payment_method,
        "paid_at": payment.paid_at.isoformat() if payment.paid_at else None,
        "notes": payment.notes,
    }


async def _build_snapshot(
    db: AsyncSession,
    *,
    school: School,
    student: Student,
    document_type: str,
    reference_number: str,
    verify_code: str,
    academic_year: str,
    purpose: Optional[str],
    issued_by: User,
    issued_at: datetime,
    payment_snapshot: Optional[dict] = None,
) -> dict:
    class_name = await _student_class_name(db, school.id, student.id)
    cfg = _official_docs_settings(school)
    snapshot = {
        "document_type": document_type,
        "reference_number": reference_number,
        "verify_code": verify_code,
        "school_name": school.name,
        "ministry_name": cfg["ministry_name"],
        "education_directorate": cfg["education_directorate"],
        "school_subtitle": cfg["school_subtitle"],
        "school_city": cfg["school_city"],
        "school_address": cfg["school_address"],
        "school_phone": cfg["school_phone"],
        "registration_number": cfg["registration_number"],
        "director_title": cfg["director_title"],
        "director_name": cfg["director_name"],
        "student_id": student.id,
        "student_name": student.full_name,
        "student_number": student.student_id,
        "class_name": class_name,
        "academic_year": academic_year,
        "enrolled_at": student.created_at.isoformat() if student.created_at else None,
        "purpose": purpose,
        "issued_by_name": issued_by.full_name,
        "issued_at": issued_at.isoformat(),
    }
    if payment_snapshot is not None:
        snapshot["payment"] = payment_snapshot
    return snapshot


# ── Pydantic Schemas ─────────────────────────────────────────────────────────


class OfficialDocumentSettingsPayload(BaseModel):
    ministry_name: Optional[str] = Field(default=None, max_length=200)
    education_directorate: Optional[str] = Field(default=None, max_length=200)
    school_subtitle: Optional[str] = Field(default=None, max_length=200)
    school_city: Optional[str] = Field(default=None, max_length=100)
    school_address: Optional[str] = Field(default=None, max_length=240)
    school_phone: Optional[str] = Field(default=None, max_length=60)
    registration_number: Optional[str] = Field(default=None, max_length=120)
    director_title: Optional[str] = Field(default=None, max_length=120)
    director_name: Optional[str] = Field(default=None, max_length=160)


class DocumentRequestCreate(BaseModel):
    student_id: str = Field(min_length=1, max_length=36)
    document_type: DocumentType
    payment_id: Optional[str] = Field(default=None, max_length=36)
    purpose: Optional[str] = Field(default=None, max_length=200)
    request_note: Optional[str] = Field(default=None, max_length=500)


class DirectIssueRequest(BaseModel):
    student_id: str = Field(min_length=1, max_length=36)
    document_type: DocumentType
    payment_id: Optional[str] = Field(default=None, max_length=36)
    academic_year: Optional[str] = Field(default=None, max_length=16)
    purpose: Optional[str] = Field(default=None, max_length=200)


class IssuePendingPayload(BaseModel):
    payment_id: Optional[str] = Field(default=None, max_length=36)
    academic_year: Optional[str] = Field(default=None, max_length=16)
    purpose: Optional[str] = Field(default=None, max_length=200)


class ReasonPayload(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


class OfficialDocumentOut(BaseModel):
    id: str
    student_id: str
    student_name: str
    student_number: Optional[str] = None
    class_name: Optional[str] = None
    payment_id: Optional[str] = None
    document_type: str
    status: str
    reference_number: Optional[str] = None
    verify_code: Optional[str] = None
    academic_year: Optional[str] = None
    purpose: Optional[str] = None
    request_note: Optional[str] = None
    rejection_reason: Optional[str] = None
    revoked_reason: Optional[str] = None
    snapshot: dict
    requested_by_name: Optional[str] = None
    requested_at: datetime
    issued_by_name: Optional[str] = None
    issued_at: Optional[datetime] = None
    revoked_at: Optional[datetime] = None


def _doc_out(
    doc: OfficialDocument,
    *,
    student_map: dict[str, tuple[str, Optional[str]]] | None = None,
    class_map: dict[str, str] | None = None,
    user_map: dict[str, str] | None = None,
) -> OfficialDocumentOut:
    snap = doc.snapshot or {}
    st_name, st_num = (student_map or {}).get(doc.student_id, (snap.get("student_name") or "", snap.get("student_number")))
    cls_name = snap.get("class_name") or (class_map or {}).get(doc.student_id)
    req_name = (user_map or {}).get(doc.requested_by or "")
    iss_name = snap.get("issued_by_name") or (user_map or {}).get(doc.issued_by or "")
    return OfficialDocumentOut(
        id=doc.id,
        student_id=doc.student_id,
        student_name=snap.get("student_name") or st_name,
        student_number=snap.get("student_number") or st_num,
        class_name=cls_name,
        payment_id=doc.payment_id,
        document_type=doc.document_type,
        status=doc.status,
        reference_number=doc.reference_number,
        verify_code=doc.verify_code,
        academic_year=doc.academic_year or snap.get("academic_year"),
        purpose=doc.purpose or snap.get("purpose"),
        request_note=doc.request_note,
        rejection_reason=doc.rejection_reason,
        revoked_reason=doc.revoked_reason,
        snapshot=snap,
        requested_by_name=req_name,
        requested_at=doc.requested_at,
        issued_by_name=iss_name,
        issued_at=doc.issued_at,
        revoked_at=doc.revoked_at,
    )


# ── Settings Endpoints ───────────────────────────────────────────────────────


@router.get("/settings")
async def get_document_settings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    school = await db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="Etablissement introuvable.")
    return {"school_name": school.name, **_official_docs_settings(school)}


@router.put("/settings")
async def update_document_settings(
    payload: OfficialDocumentSettingsPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    school = await db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="Etablissement introuvable.")

    current_cfg = _official_docs_settings(school)
    updates = payload.model_dump(exclude_unset=True)
    for key, val in updates.items():
        current_cfg[key] = _clean_optional(val) or ""
    if not current_cfg["school_city"]:
        current_cfg["school_city"] = "Alger"
    if not current_cfg["director_title"]:
        current_cfg["director_title"] = "Le Directeur"

    school.tenant_config = {**(school.tenant_config or {}), "official_docs": current_cfg}
    await record_audit_event(
        db,
        action="documents.settings_updated",
        actor=current_user,
        school_id=school_id,
        resource_type="school",
        resource_id=school_id,
        method=request.method,
        path=request.url.path,
        metadata={"fields": sorted(updates.keys())},
    )
    await db.commit()
    return {"school_name": school.name, **current_cfg}


# ── Student Payments Lookup (for 1-click official receipts) ──────────────────


@router.get("/student/{student_id}/payments")
async def list_student_payments_for_receipt(
    student_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if current_user.role in ADMIN_ROLES:
        school_id = _require_admin(current_user)
        student = await db.get(Student, student_id)
        if student is None or student.school_id != school_id:
            raise HTTPException(status_code=404, detail="Etudiant introuvable.")
    elif current_user.role == UserRole.parent:
        student = await _assert_parent_child(db, current_user, student_id)
        school_id = student.school_id
    else:
        raise HTTPException(status_code=403, detail="Acces non autorise.")

    rows = (
        await db.execute(
            select(TuitionPayment)
            .options(selectinload(TuitionPayment.invoice))
            .where(TuitionPayment.school_id == school_id, TuitionPayment.student_id == student_id)
            .order_by(TuitionPayment.paid_at.desc())
            .limit(100)
        )
    ).scalars().all()
    return [
        {
            "id": p.id,
            "receipt_number": p.receipt_number,
            "invoice_label": p.invoice.label if p.invoice else "Frais de scolarite",
            "amount": money(p.amount),
            "payment_method": p.payment_method,
            "paid_at": p.paid_at,
        }
        for p in rows
    ]


# ── List & Detail Endpoints ──────────────────────────────────────────────────


@router.get("/", response_model=list[OfficialDocumentOut])
async def list_documents(
    status_filter: Optional[Literal["requested", "issued", "rejected", "revoked"]] = Query(default=None, alias="status"),
    document_type: Optional[DocumentType] = Query(default=None),
    student_id: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Utilisateur non assigne a un etablissement.")
    school_id = current_user.school_id

    stmt = select(OfficialDocument).where(OfficialDocument.school_id == school_id)
    if current_user.role in ADMIN_ROLES:
        if student_id:
            stmt = stmt.where(OfficialDocument.student_id == student_id)
    elif current_user.role == UserRole.parent:
        child_ids = list(
            (
                await db.execute(
                    select(StudentParent.student_id).where(
                        StudentParent.school_id == school_id,
                        StudentParent.parent_id == current_user.id,
                    )
                )
            ).scalars().all()
        )
        if not child_ids:
            return []
        if student_id and student_id not in child_ids:
            raise HTTPException(status_code=403, detail="Etudiant non rattache a votre compte.")
        stmt = stmt.where(OfficialDocument.student_id.in_([student_id] if student_id else child_ids))
    else:
        raise HTTPException(status_code=403, detail="Acces non autorise.")

    if status_filter:
        stmt = stmt.where(OfficialDocument.status == status_filter)
    if document_type:
        stmt = stmt.where(OfficialDocument.document_type == document_type)

    docs = (await db.execute(stmt.order_by(OfficialDocument.created_at.desc()).limit(300))).scalars().all()
    if not docs:
        return []

    st_ids = list({d.student_id for d in docs})
    user_ids = list({uid for d in docs for uid in (d.requested_by, d.issued_by) if uid})

    student_map = {
        row[0]: (row[1], row[2])
        for row in (
            await db.execute(
                select(Student.id, Student.full_name, Student.student_id).where(
                    Student.school_id == school_id, Student.id.in_(st_ids)
                )
            )
        ).all()
    }
    class_map: dict[str, str] = {}
    for sid, cname in (
        await db.execute(
            select(ClassMember.student_id, Class.name)
            .join(Class, Class.id == ClassMember.class_id)
            .where(ClassMember.school_id == school_id, ClassMember.student_id.in_(st_ids))
        )
    ).all():
        class_map.setdefault(sid, cname)

    user_map: dict[str, str] = {}
    if user_ids:
        user_map = dict(
            (
                await db.execute(
                    select(User.id, User.full_name).where(User.school_id == school_id, User.id.in_(user_ids))
                )
            ).all()
        )

    return [_doc_out(doc, student_map=student_map, class_map=class_map, user_map=user_map) for doc in docs]


# ── Parent / Student Document Request ────────────────────────────────────────


@router.post("/requests", response_model=OfficialDocumentOut, status_code=status.HTTP_201_CREATED)
async def create_document_request(
    payload: DocumentRequestCreate,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Parent submits a request for an official attestation or payment receipt."""
    if current_user.role != UserRole.parent:
        raise HTTPException(status_code=403, detail="Reserve aux comptes parents / etudiants.")
    student = await _assert_parent_child(db, current_user, payload.student_id)
    school_id = student.school_id

    payment_id = _clean_optional(payload.payment_id)
    if payload.document_type == "recu_paiement" and payment_id:
        await _load_payment_snapshot(db, school_id=school_id, student_id=student.id, payment_id=payment_id)
    elif payload.document_type != "recu_paiement":
        payment_id = None

    academic_year = await _current_academic_year(db, school_id)
    class_name = await _student_class_name(db, school_id, student.id)
    now = datetime.now(timezone.utc)
    doc = OfficialDocument(
        id=str(uuid.uuid4()),
        school_id=school_id,
        student_id=student.id,
        payment_id=payment_id,
        document_type=payload.document_type,
        status="requested",
        academic_year=academic_year,
        purpose=_clean_optional(payload.purpose),
        request_note=_clean_optional(payload.request_note),
        snapshot={
            "student_name": student.full_name,
            "student_number": student.student_id,
            "class_name": class_name,
            "academic_year": academic_year,
        },
        requested_by=current_user.id,
        requested_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(doc)

    doc_label = _DOC_LABELS_FR.get(payload.document_type, "Document officiel")
    for admin_id in await _school_admin_ids(db, school_id):
        await create_notification(
            db,
            user_id=admin_id,
            title=f"Nouvelle demande : {doc_label}",
            content=f"{current_user.full_name} demande une {doc_label.lower()} pour {student.full_name}. Generez le PDF en 1 clic.",
            type="INFO",
            school_id=school_id,
        )

    await record_audit_event(
        db,
        action="documents.requested",
        actor=current_user,
        school_id=school_id,
        resource_type="official_document",
        resource_id=doc.id,
        method=request.method,
        path=request.url.path,
        metadata={"student_id": student.id, "document_type": payload.document_type},
    )
    await db.commit()
    return _doc_out(
        doc,
        student_map={student.id: (student.full_name, student.student_id)},
        class_map={student.id: class_name} if class_name else {},
        user_map={current_user.id: current_user.full_name},
    )


# ── 1-Click Direct Issuance (Secretary / Principal) ──────────────────────────


@router.post("/issue", response_model=OfficialDocumentOut, status_code=status.HTTP_201_CREATED)
async def issue_document_directly(
    payload: DirectIssueRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Secretary / Director generates an official QR-verifiable document in 1 click."""
    school_id = _require_admin(current_user)
    school = await db.get(School, school_id)
    student = await db.get(Student, payload.student_id)
    if school is None:
        raise HTTPException(status_code=404, detail="Etablissement introuvable.")
    if student is None or student.school_id != school_id:
        raise HTTPException(status_code=404, detail="Etudiant introuvable.")

    payment_snapshot = None
    payment_id = _clean_optional(payload.payment_id)
    if payload.document_type == "recu_paiement":
        if not payment_id:
            raise HTTPException(status_code=400, detail="Selectionnez un paiement pour emettre un recu officiel.")
        _, payment_snapshot = await _load_payment_snapshot(
            db, school_id=school_id, student_id=student.id, payment_id=payment_id
        )
    else:
        payment_id = None

    now = datetime.now(timezone.utc)
    academic_year = _clean_optional(payload.academic_year) or await _current_academic_year(db, school_id)
    purpose = _clean_optional(payload.purpose)
    ref_number = _new_reference_number(payload.document_type, now)
    verify_code = secrets.token_urlsafe(12)

    snapshot = await _build_snapshot(
        db,
        school=school,
        student=student,
        document_type=payload.document_type,
        reference_number=ref_number,
        verify_code=verify_code,
        academic_year=academic_year,
        purpose=purpose,
        issued_by=current_user,
        issued_at=now,
        payment_snapshot=payment_snapshot,
    )

    doc = OfficialDocument(
        id=str(uuid.uuid4()),
        school_id=school_id,
        student_id=student.id,
        payment_id=payment_id,
        document_type=payload.document_type,
        status="issued",
        reference_number=ref_number,
        verify_code=verify_code,
        academic_year=academic_year,
        purpose=purpose,
        snapshot=snapshot,
        requested_by=current_user.id,
        requested_at=now,
        issued_by=current_user.id,
        issued_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(doc)

    doc_label = _DOC_LABELS_FR.get(payload.document_type, "Document officiel")
    for parent_id in await _student_parent_ids(db, school_id, student.id):
        await create_notification(
            db,
            user_id=parent_id,
            title=f"{doc_label} disponible",
            content=f"{doc_label} de {student.full_name} (Ref. {ref_number}) est prete en PDF avec QR code.",
            type="INFO",
            school_id=school_id,
        )

    await record_audit_event(
        db,
        action="documents.issued",
        actor=current_user,
        school_id=school_id,
        resource_type="official_document",
        resource_id=doc.id,
        method=request.method,
        path=request.url.path,
        metadata={"student_id": student.id, "document_type": payload.document_type, "reference_number": ref_number},
    )
    await db.commit()
    return _doc_out(
        doc,
        student_map={student.id: (student.full_name, student.student_id)},
        user_map={current_user.id: current_user.full_name},
    )


# ── 1-Click Issue From Pending Request ───────────────────────────────────────


@router.post("/{document_id}/issue", response_model=OfficialDocumentOut)
async def issue_pending_request(
    document_id: str,
    request: Request,
    payload: IssuePendingPayload | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Secretary clicks once on a pending student/parent request -> official QR PDF ready in 2s."""
    school_id = _require_admin(current_user)
    doc = await db.get(OfficialDocument, document_id)
    if doc is None or doc.school_id != school_id:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    if doc.status != "requested":
        raise HTTPException(status_code=400, detail="Cette demande a deja ete traitee.")

    school = await db.get(School, school_id)
    student = await db.get(Student, doc.student_id)
    if school is None or student is None:
        raise HTTPException(status_code=404, detail="Etablissement ou etudiant introuvable.")

    payment_id = _clean_optional(payload.payment_id) if payload and payload.payment_id else doc.payment_id
    payment_snapshot = None
    if doc.document_type == "recu_paiement":
        if not payment_id:
            raise HTTPException(status_code=400, detail="Selectionnez un paiement associe pour generer le recu.")
        _, payment_snapshot = await _load_payment_snapshot(
            db, school_id=school_id, student_id=student.id, payment_id=payment_id
        )
        doc.payment_id = payment_id

    now = datetime.now(timezone.utc)
    academic_year = (
        (_clean_optional(payload.academic_year) if payload else None)
        or doc.academic_year
        or await _current_academic_year(db, school_id)
    )
    purpose = (_clean_optional(payload.purpose) if payload and payload.purpose is not None else None) or doc.purpose
    ref_number = _new_reference_number(doc.document_type, now)
    verify_code = secrets.token_urlsafe(12)

    snapshot = await _build_snapshot(
        db,
        school=school,
        student=student,
        document_type=doc.document_type,
        reference_number=ref_number,
        verify_code=verify_code,
        academic_year=academic_year,
        purpose=purpose,
        issued_by=current_user,
        issued_at=now,
        payment_snapshot=payment_snapshot,
    )

    doc.status = "issued"
    doc.reference_number = ref_number
    doc.verify_code = verify_code
    doc.academic_year = academic_year
    doc.purpose = purpose
    doc.snapshot = snapshot
    doc.issued_by = current_user.id
    doc.issued_at = now
    doc.updated_at = now

    doc_label = _DOC_LABELS_FR.get(doc.document_type, "Document officiel")
    recipients = set(await _student_parent_ids(db, school_id, student.id))
    if doc.requested_by and doc.requested_by != current_user.id:
        recipients.add(doc.requested_by)
    for recipient_id in recipients:
        await create_notification(
            db,
            user_id=recipient_id,
            title=f"{doc_label} prete !",
            content=f"Votre demande de {doc_label.lower()} pour {student.full_name} (Ref. {ref_number}) est validee et disponible en PDF.",
            type="INFO",
            school_id=school_id,
        )

    await record_audit_event(
        db,
        action="documents.request_issued",
        actor=current_user,
        school_id=school_id,
        resource_type="official_document",
        resource_id=doc.id,
        method=request.method,
        path=request.url.path,
        metadata={"student_id": student.id, "document_type": doc.document_type, "reference_number": ref_number},
    )
    await db.commit()
    return _doc_out(
        doc,
        student_map={student.id: (student.full_name, student.student_id)},
        user_map={current_user.id: current_user.full_name},
    )


# ── Reject Request / Revoke Issued Document ──────────────────────────────────


@router.post("/{document_id}/reject", response_model=OfficialDocumentOut)
async def reject_document_request(
    document_id: str,
    payload: ReasonPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    school_id = _require_admin(current_user)
    doc = await db.get(OfficialDocument, document_id)
    if doc is None or doc.school_id != school_id:
        raise HTTPException(status_code=404, detail="Demande introuvable.")
    if doc.status != "requested":
        raise HTTPException(status_code=400, detail="Seule une demande en attente peut etre refusee.")

    reason = payload.reason.strip()
    doc.status = "rejected"
    doc.rejection_reason = reason
    doc.updated_at = datetime.now(timezone.utc)

    if doc.requested_by:
        doc_label = _DOC_LABELS_FR.get(doc.document_type, "Document officiel")
        await create_notification(
            db,
            user_id=doc.requested_by,
            title=f"Demande refusee : {doc_label}",
            content=f"Motif du secretariat : {reason}",
            type="WARNING",
            school_id=school_id,
        )

    await record_audit_event(
        db,
        action="documents.request_rejected",
        actor=current_user,
        school_id=school_id,
        resource_type="official_document",
        resource_id=doc.id,
        method=request.method,
        path=request.url.path,
        metadata={"reason": reason},
    )
    await db.commit()
    return _doc_out(doc)


@router.post("/{document_id}/revoke", response_model=OfficialDocumentOut)
async def revoke_issued_document(
    document_id: str,
    payload: ReasonPayload,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke a previously issued document so scanning its QR immediately flags it."""
    school_id = _require_admin(current_user)
    doc = await db.get(OfficialDocument, document_id)
    if doc is None or doc.school_id != school_id:
        raise HTTPException(status_code=404, detail="Document introuvable.")
    if doc.status != "issued":
        raise HTTPException(status_code=400, detail="Seul un document delivre peut etre revoque.")

    now = datetime.now(timezone.utc)
    reason = payload.reason.strip()
    doc.status = "revoked"
    doc.revoked_reason = reason
    doc.revoked_by = current_user.id
    doc.revoked_at = now
    doc.updated_at = now

    await record_audit_event(
        db,
        action="documents.revoked",
        actor=current_user,
        school_id=school_id,
        resource_type="official_document",
        resource_id=doc.id,
        method=request.method,
        path=request.url.path,
        metadata={"reference_number": doc.reference_number, "reason": reason},
    )
    await db.commit()
    return _doc_out(doc)


# ── Single Document & Direct PDF Download ────────────────────────────────────


async def _load_authorized_document(
    db: AsyncSession,
    document_id: str,
    current_user: User,
) -> OfficialDocument:
    if not current_user.school_id:
        raise HTTPException(status_code=403, detail="Acces refuse.")
    doc = await db.get(OfficialDocument, document_id)
    if doc is None or doc.school_id != current_user.school_id:
        raise HTTPException(status_code=404, detail="Document introuvable.")
    if current_user.role in ADMIN_ROLES:
        return doc
    if current_user.role == UserRole.parent:
        await _assert_parent_child(db, current_user, doc.student_id)
        return doc
    raise HTTPException(status_code=403, detail="Acces non autorise.")


@router.get("/{document_id}", response_model=OfficialDocumentOut)
async def get_document(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = await _load_authorized_document(db, document_id, current_user)
    return _doc_out(doc)


@router.get("/{document_id}/pdf")
async def download_document_pdf(
    document_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Download a genuine A4 PDF with embedded vector QR code in 1 click."""
    doc = await _load_authorized_document(db, document_id, current_user)
    if doc.status != "issued" or not doc.verify_code:
        raise HTTPException(status_code=400, detail="Ce document n'est pas disponible en PDF officiel.")

    verify_url = _resolve_verify_url(request, doc.verify_code)
    pdf_bytes = render_official_document_pdf(doc.snapshot or {}, verify_url=verify_url)
    safe_ref = (doc.reference_number or doc.id).replace("/", "_")
    filename = f"{doc.document_type}_{safe_ref}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


# ── Public QR Verification (no login required, RLS scoped by verify_code) ───


@public_router.get("/{code}")
async def verify_official_document(
    code: str,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """Public verification endpoint behind the QR code printed on every official attestation."""
    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(f"official_doc_verify:{ip_address}", limit=60, window_seconds=3600)
    if not 8 <= len(code) <= 32:
        raise HTTPException(status_code=404, detail="Document introuvable.")

    await set_official_document_verify_code(db, code)
    doc = (
        await db.execute(select(OfficialDocument).where(OfficialDocument.verify_code == code))
    ).scalar_one_or_none()
    if doc is None or doc.status not in {"issued", "revoked"}:
        raise HTTPException(status_code=404, detail="Document introuvable ou non valide.")

    snap = doc.snapshot or {}
    payment = snap.get("payment")
    return {
        "valid": doc.status == "issued",
        "status": doc.status,
        "document_type": doc.document_type,
        "reference_number": doc.reference_number,
        "school_name": snap.get("school_name"),
        "school_subtitle": snap.get("school_subtitle"),
        "student_name": snap.get("student_name"),
        "student_number": snap.get("student_number"),
        "class_name": snap.get("class_name"),
        "academic_year": doc.academic_year or snap.get("academic_year"),
        "purpose": doc.purpose or snap.get("purpose"),
        "issued_by_name": snap.get("issued_by_name"),
        "issued_at": doc.issued_at,
        "revoked_at": doc.revoked_at,
        "revoked_reason": doc.revoked_reason if doc.status == "revoked" else None,
        "payment": (
            {
                "receipt_number": payment.get("receipt_number"),
                "invoice_label": payment.get("invoice_label"),
                "amount": payment.get("amount"),
                "payment_method": payment.get("payment_method"),
                "paid_at": payment.get("paid_at"),
            }
            if isinstance(payment, dict)
            else None
        ),
    }
