from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException

from app.models import School, UserRole
from app.modules.campus.models import (
    CampusActivity,
    CampusActivityRegistration,
    CampusCommunityInterest,
    CampusCommunityListing,
    CampusLostItem,
    CampusOffer,
    CampusOfferRequest,
)
from app.modules.campus.routers import campus as campus_router
from app.modules.campus.routers import campus_activities as activities_router
from app.modules.campus.routers import campus_community as community_router
from tests.test_access_control_boundaries import FakeDb, FakeResult, compiled_sql, make_request, make_user, run


def test_member_card_checks_parent_enrollment():
    parent = make_user("parent-a", UserRole.parent)
    db_enrolled = FakeDb(results=[FakeResult(["Ecole El-Nour"]), FakeResult(["student-1", "student-2"])])
    card = run(campus_router.get_member_card(current_user=parent, db=db_enrolled))
    assert card.eligible is True
    assert card.enrolled_children_count == 2
    assert card.school_name == "Ecole El-Nour"
    assert card.member_code.startswith("WASEL-")
    assert card.qr_payload.startswith("WASEL-CARD|v1|")

    db_not_enrolled = FakeDb(results=[FakeResult(["Ecole El-Nour"]), FakeResult([])])
    ineligible = run(campus_router.get_member_card(current_user=parent, db=db_not_enrolled))
    assert ineligible.eligible is False
    assert ineligible.enrolled_children_count == 0


def test_only_admins_or_superadmin_can_create_offers(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(campus_router, "create_notification", fake_notification)

    payload = campus_router.CampusOfferCreate(
        offer_type="partnership",
        title="Librairie Atlas -20%",
        partner_name="Librairie Atlas",
        description="Remise sur les fournitures scolaires.",
        badge_label="-20%",
        promo_code="WASEL20",
    )

    with pytest.raises(HTTPException) as exc:
        run(
            campus_router.create_campus_offer(
                payload,
                request=make_request("/campus/offers"),
                current_user=make_user("teacher-a", UserRole.teacher),
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    db_school = FakeDb(results=[FakeResult(["teacher-a", "parent-enrolled"]), FakeResult()])
    out = run(
        campus_router.create_campus_offer(
            payload,
            request=make_request("/campus/offers"),
            current_user=make_user("secretary-a", UserRole.secretary),
            db=db_school,
        )
    )
    assert out.is_network_wide is False
    assert out.promo_code == "WASEL20"
    assert [n["user_id"] for n in notified] == ["teacher-a", "parent-enrolled"]
    recipients_sql = compiled_sql(db_school.executed[0])
    assert "student_parents" in recipients_sql
    assert "class_members" in recipients_sql


def test_superadmin_broadcasts_campus_offer_to_all_active_schools(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(campus_router, "create_notification", fake_notification)

    schools = [
        School(id="school-1", name="Ecole 1", is_active=True),
        School(id="school-2", name="Ecole 2", is_active=True),
    ]
    db = FakeDb(
        results=[
            FakeResult(schools),
            FakeResult(["t1", "p1"]),
            FakeResult(["t2"]),
            FakeResult(),
            FakeResult(),
        ]
    )
    payload = campus_router.CampusOfferCreate(
        offer_type="kit",
        title="Kit Rentree Primaire",
        partner_name="Papeterie Centrale",
        description="Cahiers + trousse complete.",
        price_dzd=3500,
    )
    out = run(
        campus_router.create_campus_offer(
            payload,
            request=make_request("/campus/offers"),
            current_user=make_user("super-1", UserRole.system_admin, school_id=None),
            db=db,
        )
    )
    assert out.is_network_wide is True
    assert out.schools_count == 2
    saved_offers = [item for item in db.added if isinstance(item, CampusOffer)]
    assert len(saved_offers) == 2
    assert {o.school_id for o in saved_offers} == {"school-1", "school-2"}
    assert len({o.broadcast_group_id for o in saved_offers}) == 1
    assert len(notified) == 3


def test_parent_without_enrolled_children_hides_partnerships():
    db = FakeDb(results=[FakeResult([]), FakeResult([])])
    out = run(
        campus_router.list_campus_offers(
            offer_type=None,
            current_user=make_user("parent-no-child", UserRole.parent),
            db=db,
        )
    )
    assert out == []
    sql = compiled_sql(db.executed[1])
    assert "campus_offers.offer_type != 'partnership'" in sql


def test_lost_item_create_and_parent_claim(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(campus_router, "create_notification", fake_notification)

    with pytest.raises(HTTPException) as exc:
        run(
            campus_router.create_lost_item(
                campus_router.LostItemCreate(title="Veste bleue", description="Trouvee dans la cour."),
                current_user=make_user("parent-a", UserRole.parent),
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    item = CampusLostItem(
        id="lost-1",
        school_id="school-a",
        title="Veste bleue",
        description="Taille 8 ans",
        found_location="Cour",
        found_date=date(2026, 12, 4),
        status="found",
        created_at=datetime.now(timezone.utc),
    )
    db_claim = FakeDb(results=[FakeResult(["student-1"]), FakeResult([item]), FakeResult(["secretary-a"])])
    claimed = run(
        campus_router.claim_lost_item(
            "lost-1",
            campus_router.LostItemClaimCreate(note="C'est celle de Yanis en 3AP"),
            current_user=make_user("parent-a", UserRole.parent),
            db=db_claim,
        )
    )
    assert claimed.status == "claimed"
    assert claimed.claimed_by_user_id == "parent-a"
    assert [n["user_id"] for n in notified] == ["secretary-a"]


def test_offer_request_records_order_and_notifies_school_admin(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(campus_router, "create_notification", fake_notification)

    offer = CampusOffer(
        id="offer-1",
        school_id="school-a",
        is_network_wide=False,
        offer_type="kit",
        title="Kit Rentree 1AM",
        partner_name="Ecole El-Nour",
        description="Pack complet",
        price_dzd=4200,
        is_active=True,
    )
    db = FakeDb(
        results=[
            FakeResult([offer]),
            FakeResult(["student-1"]),
            FakeResult(["Yanis Benali"]),
            FakeResult(["principal-a"]),
        ]
    )
    req = run(
        campus_router.request_campus_offer(
            "offer-1",
            campus_router.CampusOfferRequestCreate(quantity=2, note="Avec tablier taille M"),
            current_user=make_user("parent-a", UserRole.parent),
            db=db,
        )
    )
    assert req.quantity == 2
    assert req.student_name == "Yanis Benali"
    assert req.status == "pending"
    assert any(isinstance(x, CampusOfferRequest) for x in db.added)
    assert [n["user_id"] for n in notified] == ["principal-a"]


def test_trip_enforces_digital_parental_consent_and_capacity(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(activities_router, "create_notification", fake_notification)

    # Teacher cannot create activity
    with pytest.raises(HTTPException) as exc:
        run(
            activities_router.create_campus_activity(
                activities_router.CampusActivityCreate(
                    activity_type="trip",
                    title="Sortie Musee",
                    description="Visite guidee du musee.",
                ),
                request=make_request("/campus/activities"),
                current_user=make_user("teacher-a", UserRole.teacher),
                db=FakeDb(),
            )
        )
    assert exc.value.status_code == 403

    # Principal creating a trip forces requires_consent=True even if False in payload
    db_create = FakeDb(results=[FakeResult(["parent-a"]), FakeResult()])
    created = run(
        activities_router.create_campus_activity(
            activities_router.CampusActivityCreate(
                activity_type="trip",
                title="Sortie Musee",
                description="Visite guidee du musee.",
                max_spots=2,
                requires_consent=False,
            ),
            request=make_request("/campus/activities"),
            current_user=make_user("principal-a", UserRole.principal),
            db=db_create,
        )
    )
    assert created.requires_consent is True
    assert created.spots_left == 2

    trip = CampusActivity(
        id="trip-1",
        school_id="school-a",
        is_network_wide=False,
        activity_type="trip",
        title="Sortie Musee",
        description="Visite guidee",
        max_spots=2,
        requires_consent=True,
        is_active=True,
    )

    # Parent without consent_granted -> 422
    db_no_consent = FakeDb(results=[FakeResult([trip]), FakeResult(["student-1"]), FakeResult(["Lina"])])
    with pytest.raises(HTTPException) as exc_consent:
        run(
            activities_router.register_for_activity(
                "trip-1",
                activities_router.ActivityRegistrationCreate(student_id="student-1", consent_granted=False),
                current_user=make_user("parent-a", UserRole.parent),
                db=db_no_consent,
            )
        )
    assert exc_consent.value.status_code == 422

    # Capacity full -> 409
    db_full = FakeDb(
        results=[
            FakeResult([trip]),
            FakeResult(["student-1"]),
            FakeResult(["Lina"]),
            FakeResult([]),   # no duplicate
            FakeResult([2]),  # active_count == max_spots
        ]
    )
    with pytest.raises(HTTPException) as exc_full:
        run(
            activities_router.register_for_activity(
                "trip-1",
                activities_router.ActivityRegistrationCreate(student_id="student-1", consent_granted=True),
                current_user=make_user("parent-a", UserRole.parent),
                db=db_full,
            )
        )
    assert exc_full.value.status_code == 409

    # Valid registration with signed consent
    db_ok = FakeDb(
        results=[
            FakeResult([trip]),
            FakeResult(["student-1"]),
            FakeResult(["Lina"]),
            FakeResult([]),   # no duplicate
            FakeResult([1]),  # 1 of 2 spots taken
            FakeResult(["principal-a"]),
        ]
    )
    reg = run(
        activities_router.register_for_activity(
            "trip-1",
            activities_router.ActivityRegistrationCreate(
                student_id="student-1",
                consent_granted=True,
                consent_note="Pas d'allergies",
            ),
            current_user=make_user("parent-a", UserRole.parent),
            db=db_ok,
        )
    )
    assert reg.consent_granted is True
    assert reg.consented_at is not None
    assert reg.student_name == "Lina"
    assert any(isinstance(x, CampusActivityRegistration) for x in db_ok.added)


def test_superadmin_broadcasts_inter_school_competition(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(activities_router, "create_notification", fake_notification)

    schools = [
        School(id="school-1", name="Ecole 1", is_active=True),
        School(id="school-2", name="Ecole 2", is_active=True),
    ]
    db = FakeDb(
        results=[
            FakeResult(schools),
            FakeResult(["t1", "p1"]),
            FakeResult(["p2"]),
            FakeResult(),
            FakeResult(),
        ]
    )
    out = run(
        activities_router.create_campus_activity(
            activities_router.CampusActivityCreate(
                activity_type="competition",
                title="Olympiades de Maths Wasel Edu",
                description="Concours national inter-ecoles.",
                starts_on=date(2027, 2, 15),
            ),
            request=make_request("/campus/activities"),
            current_user=make_user("super-1", UserRole.system_admin, school_id=None),
            db=db,
        )
    )
    assert out.is_network_wide is True
    assert out.schools_count == 2
    saved = [x for x in db.added if isinstance(x, CampusActivity)]
    assert len(saved) == 2
    assert {a.school_id for a in saved} == {"school-1", "school-2"}
    assert len(notified) == 3


def test_community_books_and_carpool_moderation_and_privacy(monkeypatch):
    notified = []

    async def fake_notification(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(community_router, "create_notification", fake_notification)

    # Parent without enrolled child cannot post
    with pytest.raises(HTTPException) as exc_no_child:
        run(
            community_router.create_community_listing(
                community_router.CommunityListingCreate(
                    listing_type="books_uniforms",
                    title="Manuels 3AM",
                    description="Lot complet",
                ),
                request=make_request("/campus/community"),
                current_user=make_user("parent-no-child", UserRole.parent),
                db=FakeDb(results=[FakeResult([])]),
            )
        )
    assert exc_no_child.value.status_code == 403

    # Teacher cannot post carpool
    with pytest.raises(HTTPException) as exc_teacher:
        run(
            community_router.create_community_listing(
                community_router.CommunityListingCreate(
                    listing_type="carpool",
                    title="Trajet Hydra",
                    description="2 places dispo",
                    neighborhood="Hydra",
                ),
                request=make_request("/campus/community"),
                current_user=make_user("teacher-a", UserRole.teacher),
                db=FakeDb(),
            )
        )
    assert exc_teacher.value.status_code == 403

    # Enrolled parent creates books listing -> pending moderation + notifies secretary
    db_create = FakeDb(results=[FakeResult(["student-1"]), FakeResult(["secretary-a"]), FakeResult()])
    created = run(
        community_router.create_community_listing(
            community_router.CommunityListingCreate(
                listing_type="books_uniforms",
                title="Manuels 3AM + Tablier",
                description="Tres bon etat, don gratuit.",
                grade_level="3AM",
                condition="good",
                is_free=True,
            ),
            request=make_request("/campus/community"),
            current_user=make_user("parent-a", UserRole.parent),
            db=db_create,
        )
    )
    assert created.moderation_status == "pending"
    assert [n["user_id"] for n in notified] == ["secretary-a"]

    # Secretary approves listing -> notifies author
    listing = CampusCommunityListing(
        id="list-1",
        school_id="school-a",
        listing_type="carpool",
        title="Covoiturage Hydra -> Ecole",
        description="Dim-Jeu 07h30",
        is_free=True,
        neighborhood="Hydra",
        seats_available=2,
        moderation_status="pending",
        author_id="parent-a",
        created_at=datetime.now(timezone.utc),
    )
    db_mod = FakeDb(results=[FakeResult([(listing, "Parent A")]), FakeResult()])
    approved = run(
        community_router.moderate_community_listing(
            "list-1",
            community_router.CommunityListingModerate(moderation_status="approved"),
            request=make_request("/campus/community/list-1/moderate", method="PATCH"),
            current_user=make_user("secretary-a", UserRole.secretary),
            db=db_mod,
        )
    )
    assert approved.moderation_status == "approved"
    assert notified[-1]["user_id"] == "parent-a"

    # Another enrolled parent sends private interest message -> notifies author
    db_interest = FakeDb(results=[FakeResult([listing]), FakeResult(["student-2"])])
    reply = run(
        community_router.send_community_interest(
            "list-1",
            community_router.CommunityInterestCreate(message="Bonjour, interesse pour 1 place."),
            current_user=make_user("parent-b", UserRole.parent),
            db=db_interest,
        )
    )
    assert reply.sender_name == "Parent B"
    assert any(isinstance(x, CampusCommunityInterest) for x in db_interest.added)
    assert notified[-1]["user_id"] == "parent-a"

    # Third party parent cannot read private interest messages (403)
    with pytest.raises(HTTPException) as exc_priv:
        run(
            community_router.list_community_interests(
                "list-1",
                current_user=make_user("parent-c", UserRole.parent),
                db=FakeDb(results=[FakeResult([listing])]),
            )
        )
    assert exc_priv.value.status_code == 403


