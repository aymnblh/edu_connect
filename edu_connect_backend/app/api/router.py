from fastapi import APIRouter

# Import all module routers
from app.modules.auth.routers import auth, verification, onboarding
from app.modules.users.routers import users
from app.modules.schools.routers import admin, platform, system
from app.modules.academics.routers import classes, grades, homework, lessons
from app.modules.attendance.routers import attendance, remarks
from app.modules.messaging.routers import chat, dm
from app.modules.notifications.routers import notifications
from app.modules.schedule.routers import schedule
from app.modules.finance.routers import finance
from app.modules.core.routers import media, security
from app.modules.announcements.routers import announcements
from app.modules.reports.routers import report_cards
from app.modules.meetings.routers import meetings
from app.modules.health.routers import health
from app.modules.schools.routers import branding, director_views, setup
from app.modules.reports.routers import monthly
from app.modules.canteen.routers import canteen
from app.modules.transport.routers import transport
from app.modules.campus.routers import campus
from app.modules.documents.routers import documents
from app.modules.vacations.routers import vacations

api_router = APIRouter()

# Authentication & Onboarding
api_router.include_router(auth.router)
api_router.include_router(verification.router)
api_router.include_router(onboarding.router)

# Users
api_router.include_router(users.router)

# Schools
api_router.include_router(admin.router)
api_router.include_router(platform.router)
api_router.include_router(system.router)
api_router.include_router(director_views.router)
api_router.include_router(setup.router)
api_router.include_router(branding.router)
api_router.include_router(monthly.router)
api_router.include_router(health.router)

# Academics
api_router.include_router(classes.router)
api_router.include_router(grades.router)
api_router.include_router(report_cards.router)
api_router.include_router(report_cards.public_router)
api_router.include_router(homework.router)
api_router.include_router(lessons.router)

# Attendance
api_router.include_router(attendance.router)
api_router.include_router(remarks.router)

# Messaging
api_router.include_router(chat.router)
api_router.include_router(dm.router)

# Notifications & announcements
api_router.include_router(notifications.router)
api_router.include_router(announcements.router)
api_router.include_router(meetings.router)

# Schedule
api_router.include_router(schedule.router)

# Finance
api_router.include_router(finance.router)

# Official documents (1-click PDF + QR) & Teacher vacations
api_router.include_router(documents.router)
api_router.include_router(documents.public_router)
api_router.include_router(vacations.router)

# Optional modules (switched on per school)
api_router.include_router(canteen.router)
api_router.include_router(transport.router)
api_router.include_router(campus.router)

# Security & Audit
api_router.include_router(security.router)
api_router.include_router(media.router)
