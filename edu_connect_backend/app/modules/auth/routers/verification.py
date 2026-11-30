from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.db.database import get_db
from app.models import User, Student, VerificationRequest, VerificationStatus, StudentParent, PendingLink, School
from app.schemas import VerificationRequestOut, LinkStudentRequest, LinkByQrRequest
from app.core.rate_limit import CODE_LOOKUP_WINDOW_SECONDS, STUDENT_PIN_ATTEMPT_LIMIT, check_rate_limit, rate_key_part
from app.core.security import get_current_user
from fastapi import Request

router = APIRouter(prefix="/verification", tags=["Verification"])

@router.post("/request", status_code=status.HTTP_201_CREATED)
async def request_student_link(
    payload: LinkStudentRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role.value != "parent":
        raise HTTPException(status_code=403, detail="Only parents can request student links")
    if not current_user.school_id:
        raise HTTPException(status_code=400, detail="Parent is not assigned to a school")
    # Throttle PIN guesses per parent and per targeted student.
    await check_rate_limit(
        f"link_request:parent:{current_user.id}",
        limit=STUDENT_PIN_ATTEMPT_LIMIT,
        window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
    )
    await check_rate_limit(
        f"link_request:student:{rate_key_part(payload.student_id)}",
        limit=STUDENT_PIN_ATTEMPT_LIMIT,
        window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
    )

    # Find the student by human-readable ID and PIN
    stmt = select(Student).where(
        Student.school_id == current_user.school_id,
        Student.student_id == payload.student_id,
        Student.linking_pin == payload.linking_pin
    )
    result = await db.execute(stmt)
    student = result.scalar_one_or_none()
    
    if not student:
        raise HTTPException(status_code=404, detail="Student not found or incorrect PIN")

    # Check if already linked without triggering async lazy loading.
    linked_res = await db.execute(
        select(StudentParent).where(
            StudentParent.school_id == student.school_id,
            StudentParent.student_id == student.id,
            StudentParent.parent_id == current_user.id,
        )
    )
    if linked_res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already linked to this student")

    # Check if a pending request already exists
    stmt = select(VerificationRequest).where(
        VerificationRequest.parent_id == current_user.id,
        VerificationRequest.school_id == student.school_id,
        VerificationRequest.student_id == student.id,
        VerificationRequest.status == VerificationStatus.pending
    )
    existing = await db.execute(stmt)
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Request already pending")

    # Create request
    new_request = VerificationRequest(
        school_id=student.school_id,
        student_id=student.id,
        parent_id=current_user.id
    )
    db.add(new_request)
    await db.commit()
    return {"status": "success", "message": "Verification request sent to school administration"}

@router.post("/link-by-qr")
async def link_student_by_qr(
    request: Request,
    payload: LinkByQrRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Link a parent to a student using a temporary QR token.
    Uses SELECT FOR UPDATE to prevent race conditions (double-scanning).
    """
    if current_user.role.value != "parent":
        raise HTTPException(status_code=403, detail="Only parents can link via QR")

    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(
        f"link_by_qr:user:{current_user.id}",
        limit=20,
        window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
    )
    await check_rate_limit(
        f"link_by_qr:ip:{ip_address}",
        limit=30,
        window_seconds=CODE_LOOKUP_WINDOW_SECONDS,
    )

    # 1. Lock the token for update to prevent simultaneous scans
    stmt = select(PendingLink).where(PendingLink.token == payload.token).with_for_update()
    result = await db.execute(stmt)
    pending_link = result.scalar_one_or_none()

    if not pending_link:
        raise HTTPException(status_code=404, detail="Invalid QR Code")
    if current_user.school_id and pending_link.school_id != current_user.school_id:
        raise HTTPException(status_code=403, detail="Access denied")

    # 2. Check if already used or revoked
    if pending_link.status != "pending" or pending_link.revoked_at is not None:
        raise HTTPException(status_code=400, detail="QR Code already used or revoked")

    # 3. Check token expiration
    from datetime import datetime, timezone
    if pending_link.expires_at < datetime.now(timezone.utc):
        pending_link.status = "expired"
        await db.commit()
        raise HTTPException(status_code=400, detail="QR Code expired")

    # 3b. Ensure the target student exists and is not archived
    student_res = await db.execute(
        select(Student).where(
            Student.school_id == pending_link.school_id,
            Student.id == pending_link.student_id,
            Student.archived_at.is_(None),
        )
    )
    if not student_res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Ce lien n'est plus actif.")

    # 4. Check if parent is already linked to this student
    # Note: RLS might block this check if not handled correctly, 
    # but here we have the pending_link.student_id
    stmt = select(StudentParent).where(
        StudentParent.school_id == pending_link.school_id,
        StudentParent.student_id == pending_link.student_id,
        StudentParent.parent_id == current_user.id
    )
    existing = await db.execute(stmt)
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Already linked to this student")

    # 5. Check Tenant Parental Limit
    # Load school to get config
    res_school = await db.execute(select(School).where(School.id == pending_link.school_id))
    school = res_school.scalar_one()
    max_parents = int((school.tenant_config or {}).get("max_parents_per_student", 2))
    
    # Count current active links for this student
    cnt_stmt = select(func.count()).select_from(StudentParent).where(
        StudentParent.school_id == pending_link.school_id,
        StudentParent.student_id == pending_link.student_id,
    )
    cnt_res = await db.execute(cnt_stmt)
    current_count = cnt_res.scalar()
    
    if current_count >= max_parents:
        raise HTTPException(
            status_code=403, 
            detail=f"Limite de parents atteinte ({max_parents}). Contactez l'administration."
        )

    # 6. Finalize the link with Audit Info
    pending_link.status = "used"
    pending_link.scanned_at = datetime.now(timezone.utc)
    pending_link.used_at = datetime.now(timezone.utc)
    
    # Audit trail (captured by middleware)
    pending_link.device_fingerprint = getattr(request.state, "device_fingerprint", "unknown")
    pending_link.device_platform = getattr(request.state, "device_platform", "unknown")
    pending_link.ip_address = getattr(request.state, "ip_address", "unknown")
    pending_link.parent_id = current_user.id
    pending_link.label = payload.label if hasattr(payload, "label") else f"Parent {current_user.full_name}"
    
    # Create the link
    new_link = StudentParent(
        school_id=pending_link.school_id,
        student_id=pending_link.student_id,
        parent_id=current_user.id
    )
    db.add(new_link)
    
    await db.commit()
    return {"status": "success", "message": "Élève lié avec succès. Bienvenue !"}

@router.get("/pending", response_model=list[VerificationRequestOut])
async def list_pending_requests(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")
    
    # We want to join with Student and User to get names
    stmt = select(VerificationRequest, Student.full_name, User.full_name).join(
        Student, VerificationRequest.student_id == Student.id
    ).join(
        User, VerificationRequest.parent_id == User.id
    ).where(
        VerificationRequest.school_id == current_user.school_id,
        VerificationRequest.status == VerificationStatus.pending
    )
    
    result = await db.execute(stmt)
    out = []
    for row in result.all():
        req, s_name, p_name = row
        out.append(VerificationRequestOut(
            id=req.id,
            school_id=req.school_id,
            student_id=req.student_id,
            parent_id=req.parent_id,
            status=req.status,
            created_at=req.created_at,
            student_name=s_name,
            parent_name=p_name
        ))
    return out

@router.post("/{request_id}/approve")
async def approve_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    stmt = (
        select(VerificationRequest)
        .where(
            VerificationRequest.id == request_id,
            VerificationRequest.school_id == current_user.school_id,
        )
        .with_for_update()
    )
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()

    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    if req.status != VerificationStatus.pending:
        raise HTTPException(status_code=400, detail="Request already processed")

    existing_link = (
        await db.execute(
            select(StudentParent).where(
                StudentParent.school_id == req.school_id,
                StudentParent.student_id == req.student_id,
                StudentParent.parent_id == req.parent_id,
            )
        )
    ).scalar_one_or_none()
    if existing_link:
        req.status = VerificationStatus.approved
        await db.commit()
        return {"status": "success", "message": "Parent successfully linked to student"}

    school = await db.get(School, req.school_id)
    max_parents = int((school.tenant_config or {}).get("max_parents_per_student", 2)) if school else 2
    current_count = int(
        (
            await db.execute(
                select(func.count())
                .select_from(StudentParent)
                .where(
                    StudentParent.school_id == req.school_id,
                    StudentParent.student_id == req.student_id,
                )
            )
        ).scalar()
        or 0
    )
    if current_count >= max_parents:
        raise HTTPException(
            status_code=403,
            detail=f"Limite de parents atteinte ({max_parents}). Contactez l'administration.",
        )

    # Approve and link
    req.status = VerificationStatus.approved

    # Explicitly create the StudentParent relationship
    student_parent = StudentParent(
        school_id=req.school_id,
        student_id=req.student_id,
        parent_id=req.parent_id,
    )
    db.add(student_parent)

    await db.commit()
    return {"status": "success", "message": "Parent successfully linked to student"}

@router.post("/{request_id}/reject")
async def reject_request(
    request_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    if current_user.role.value not in ["principal", "secretary"]:
        raise HTTPException(status_code=403, detail="Unprivileged")

    stmt = select(VerificationRequest).where(
        VerificationRequest.id == request_id, 
        VerificationRequest.school_id == current_user.school_id
    )
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    
    req.status = VerificationStatus.rejected
    await db.commit()
    return {"status": "success", "message": "Request rejected"}
