import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


def utc_now():
    return datetime.now(timezone.utc)


CAMPUS_OFFER_TYPES = ("partnership", "kit", "tutoring")
CAMPUS_REQUEST_STATUSES = ("pending", "confirmed", "completed", "cancelled")
CAMPUS_LOST_STATUSES = ("found", "claimed", "returned")
CAMPUS_ACTIVITY_TYPES = ("club", "trip", "competition", "conference", "solidarity")
CAMPUS_ACTIVITY_REG_STATUSES = ("registered", "confirmed", "cancelled")
CAMPUS_COMMUNITY_TYPES = ("books_uniforms", "carpool")
CAMPUS_MODERATION_STATUSES = ("pending", "approved", "rejected", "closed")


class CampusOffer(Base):
    """A school-local or network-wide partner offer, back-to-school kit, or tutoring offer."""

    __tablename__ = "campus_offers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    broadcast_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    is_network_wide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    offer_type: Mapped[str] = mapped_column(String(24), nullable=False, default="partnership")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    partner_name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    badge_label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    promo_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    price_dzd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    contact_info: Mapped[str | None] = mapped_column(String(200), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str | None] = mapped_column(String(128), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CampusOfferRequest(Base):
    """A parent or teacher order/claim for a campus offer or back-to-school kit."""

    __tablename__ = "campus_offer_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    offer_id: Mapped[str] = mapped_column(String(36), ForeignKey("campus_offers.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CampusLostItem(Base):
    """Lost & found item posted by school staff for parents and teachers of the school."""

    __tablename__ = "campus_lost_items"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    found_location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    found_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="found")
    claimed_by_user_id: Mapped[str | None] = mapped_column(String(128), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    claimed_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(128), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CampusActivity(Base):
    """Extracurricular club, field trip/camp, inter-school competition, parent conference, or solidarity drive."""

    __tablename__ = "campus_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    broadcast_group_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    is_network_wide: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    activity_type: Mapped[str] = mapped_column(String(24), nullable=False, default="club")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    organizer: Mapped[str | None] = mapped_column(String(160), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    starts_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    ends_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    schedule_text: Mapped[str | None] = mapped_column(String(160), nullable=True)
    price_dzd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_spots: Mapped[int | None] = mapped_column(Integer, nullable=True)
    requires_consent: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_by: Mapped[str | None] = mapped_column(String(128), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CampusActivityRegistration(Base):
    """Child or staff registration for a campus activity, with optional timestamped parental authorization."""

    __tablename__ = "campus_activity_registrations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    activity_id: Mapped[str] = mapped_column(String(36), ForeignKey("campus_activities.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    student_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("students.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="registered")
    consent_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    consent_note: Mapped[str | None] = mapped_column(String(400), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CampusCommunityListing(Base):
    """Moderated school-internal listing for second-hand books/uniforms or verified parent carpooling."""

    __tablename__ = "campus_community_listings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    listing_type: Mapped[str] = mapped_column(String(24), nullable=False, default="books_uniforms")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    # Books & uniforms fields
    grade_level: Mapped[str | None] = mapped_column(String(60), nullable=True)
    condition: Mapped[str | None] = mapped_column(String(30), nullable=True)
    is_free: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    price_dzd: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Carpool fields
    neighborhood: Mapped[str | None] = mapped_column(String(160), nullable=True)
    schedule_days: Mapped[str | None] = mapped_column(String(160), nullable=True)
    seats_available: Mapped[int | None] = mapped_column(Integer, nullable=True)
    direction: Mapped[str | None] = mapped_column(String(24), nullable=True)
    # Moderation & ownership
    moderation_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    moderation_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    moderated_by: Mapped[str | None] = mapped_column(String(128), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    moderated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    author_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)


class CampusCommunityInterest(Base):
    """Private in-app contact message from a verified school parent/member to a listing author."""

    __tablename__ = "campus_community_interests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    school_id: Mapped[str] = mapped_column(String(36), ForeignKey("schools.id", ondelete="CASCADE"), nullable=False, index=True)
    listing_id: Mapped[str] = mapped_column(String(36), ForeignKey("campus_community_listings.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(128), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

