import uuid
from app.modules.schools.calendar import algerian_trimesters, school_year_label
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.rls import set_auth_lookup_email, set_request_rls_context
from app.db.database import get_db
from app.models import School, User, UserRole, Course, Semester
from app.modules.schools.referral import new_referral_code
from app.schemas import SchoolRegistration, UserOut
from app.core.security import get_password_hash_async
from app.core.rate_limit import check_rate_limit
import hashlib

router = APIRouter(prefix="/onboarding", tags=["Onboarding"])
TERMS_VERSION = "privacy-terms-2026-10-24"

ALGERIAN_CORE_SUBJECTS = [
    "اللغة العربية (Arabic)", "الرياضيات (Mathematics)", "اللغة الفرنسية (French)",
    "اللغة الإنجليزية (English)", "فيزياء وكيمياء (Physics/Chemistry)",
    "علوم الطبيعة والحياة (Life Sciences)", "التاريخ والجغرافيا (History/Geography)",
    "التربية الإسلامية (Islamic Education)", "التربية البدنية (PE)",
    "المعلوماتية (Informatics)", "التربية الفنية (Arts)",
    "التربية المدنية (Civic Education)", "الفلسفة (Philosophy)"
]


@router.post("/register-school", status_code=status.HTTP_201_CREATED)
async def register_school(
    payload: SchoolRegistration,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """
    Self-serve onboarding for a new school.
    1. Check if email already exists.
    2. Create School (Inactive by default).
    3. Create Principal user.
    4. Seed Algerian subjects and trimesters.
    """
    ip_address = getattr(request.state, "ip_address", "unknown")
    await check_rate_limit(
        f"register_school:ip:{ip_address}",
        limit=5,
        window_seconds=3600,
    )
    await check_rate_limit(
        f"register_school:{ip_address}:{hashlib.sha256(str(payload.admin_email).lower().encode()).hexdigest()}",
        limit=3,
        window_seconds=3600,
    )

    # 1. Check existing user
    if not payload.terms_accepted:
        raise HTTPException(
            status_code=400,
            detail="Vous devez accepter la politique de confidentialite et les conditions d'utilisation.",
        )

    normalized_admin_email = str(payload.admin_email).strip().lower()
    await set_auth_lookup_email(db, normalized_admin_email)
    stmt = select(User).where(User.email == normalized_admin_email)
    res = await db.execute(stmt)
    if res.scalar_one_or_none():
        raise HTTPException(status_code=400, detail="Cet email est déjà utilisé.")

    sponsor_id = None
    if payload.referral_code and payload.referral_code.strip():
        code = payload.referral_code.strip().upper()
        sponsor_id = (await db.execute(select(School.id).where(School.referral_code == code))).scalar_one_or_none()
        if sponsor_id is None:
            raise HTTPException(status_code=400, detail="Code de parrainage inconnu. Verifiez-le ou laissez le champ vide.")

    # 2. Create School
    # Use first 3 letters of school name as ID prefix (e.g. "College El Amel" -> "COL")
    prefix = payload.school_name[:3].upper()
    school = School(
        name=payload.school_name,
        student_id_prefix=prefix,
        is_active=False,
        referral_code=new_referral_code(),
        referred_by=sponsor_id,
        tenant_config={
            "active": False,
            "activated_at": None, 
            "plan": "pro",
            "max_parents_per_student": 2,
            "offline_scope": "current_trimester"
        }
    )
    db.add(school)
    await db.flush()

    # Set RLS context for the current transaction so subsequent inserts pass the policy.
    await set_request_rls_context(db, school_id=school.id)

    # 3. Create Principal
    admin_user = User(
        id=str(uuid.uuid4()),
        email=normalized_admin_email,
        full_name=payload.admin_full_name,
        password_hash=await get_password_hash_async(payload.admin_password),
        role=UserRole.principal,
        school_id=school.id,
        terms_accepted_at=datetime.now(timezone.utc),
        terms_version=TERMS_VERSION,
    )
    db.add(admin_user)

    # 4. Seed Data
    for subject in ALGERIAN_CORE_SUBJECTS:
        db.add(Course(name=subject, school_id=school.id))

    year_label = school_year_label()
    for name, start_dt, end_dt, is_active in algerian_trimesters():
        db.add(Semester(
            name=name, academic_year=year_label, start_date=start_dt, end_date=end_dt,
            school_id=school.id, is_active=is_active,
        ))

    await db.commit()
    return {"status": "success", "message": "Établissement créé. En attente d'activation.", "school_id": school.id}
