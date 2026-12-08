from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.models import (
    OfficialDocument,
    School,
    Student,
    TuitionInvoice,
    TuitionPayment,
    UserRole,
)
from app.modules.documents.qr_pdf import generate_qr_matrix, render_official_document_pdf
from app.modules.documents.routers import documents as docs_router
from tests.test_access_control_boundaries import FakeDb, FakeResult, make_request, make_user, run


def _make_doc_request(path: str, method: str = "POST"):
    req = make_request(path, method=method)
    req.base_url = "https://waseledu.dz/"
    return req


def test_qr_matrix_and_official_pdf_generation():
    matrix = generate_qr_matrix("https://waseledu.dz/verify-document/AbCdEf123456")
    size = len(matrix)
    assert size in {21, 25, 29, 33, 37, 41, 45, 49, 53}
    assert all(len(row) == size for row in matrix)
    # Top-left 7x7 finder outer border must be dark
    assert all(matrix[0][c] for c in range(7))
    assert all(matrix[6][c] for c in range(7))
    # Dark center of top-left finder (3x3)
    assert all(matrix[r][c] for r in range(2, 5) for c in range(2, 5))

    for doc_type in ("attestation_inscription", "attestation_scolarite", "recu_paiement"):
        snap = {
            "document_type": doc_type,
            "reference_number": "ATT-SCO-20261206-A1B2C3",
            "verify_code": "AbCdEf123456",
            "school_name": "Institut Supérieur Privé El-Nour",
            "school_subtitle": "Établissement agréé par le MESRS",
            "school_city": "Alger",
            "student_name": "Yasmine Belkacem",
            "student_number": "2026-042",
            "class_name": "L3 Informatique",
            "academic_year": "2026-2027",
            "purpose": "Dossier bourse",
            "issued_at": "2026-12-06T09:00:00+00:00",
            "payment": {
                "receipt_number": "REC-20261201-ABCD1234",
                "invoice_label": "Frais d'inscription S1",
                "amount": 45000.0,
                "amount_due": 90000.0,
                "remaining_after": 45000.0,
                "payment_method": "ccp",
                "paid_at": "2026-12-01T10:30:00+00:00",
            },
        }
        pdf = render_official_document_pdf(snap, verify_url="https://waseledu.dz/verify-document/AbCdEf123456")
        assert pdf.startswith(b"%PDF-1.4")
        assert b"%%EOF" in pdf
        assert len(pdf) > 4000


def test_rbac_prevents_teacher_from_requesting_or_issuing_documents():
    teacher = make_user("teacher-1", UserRole.teacher)
    with pytest.raises(HTTPException) as exc1:
        run(
            docs_router.create_document_request(
                docs_router.DocumentRequestCreate(
                    student_id="stu-1",
                    document_type="attestation_scolarite",
                ),
                request=_make_doc_request("/documents/requests"),
                current_user=teacher,
                db=FakeDb(),
            )
        )
    assert exc1.value.status_code == 403

    with pytest.raises(HTTPException) as exc2:
        run(
            docs_router.issue_document_directly(
                docs_router.DirectIssueRequest(
                    student_id="stu-1",
                    document_type="attestation_scolarite",
                ),
                request=_make_doc_request("/documents/issue"),
                current_user=make_user("parent-1", UserRole.parent),
                db=FakeDb(),
            )
        )
    assert exc2.value.status_code == 403


def test_parent_request_then_secretary_one_click_issue_and_pdf_download(monkeypatch):
    notified = []

    async def fake_notif(*_args, **kwargs):
        notified.append(kwargs)

    monkeypatch.setattr(docs_router, "create_notification", fake_notif)

    parent = make_user("parent-1", UserRole.parent)
    secretary = make_user("sec-1", UserRole.secretary)
    school = School(id="school-a", name="Ecole Superieure Atlas", tenant_config={"official_docs": {"school_city": "Oran"}})
    student = Student(
        id="stu-1",
        school_id="school-a",
        student_id="ATL-2026-007",
        full_name="Amine Rahmani",
        created_at=datetime(2026, 9, 15, tzinfo=timezone.utc),
    )

    # 1. Parent submits request
    db_req = FakeDb(
        get_map={(Student, "stu-1"): student},
        results=[
            FakeResult(["stu-1"]),       # _assert_parent_child
            FakeResult(["2026-2027"]),   # _current_academic_year
            FakeResult(["M1 Finance"]),  # _student_class_name
            FakeResult(["sec-1"]),       # _school_admin_ids
            FakeResult(),                # record_audit_event -> set_audit_event_write_context
        ],
    )
    created = run(
        docs_router.create_document_request(
            docs_router.DocumentRequestCreate(
                student_id="stu-1",
                document_type="attestation_scolarite",
                purpose="CNAS",
            ),
            request=_make_doc_request("/documents/requests"),
            current_user=parent,
            db=db_req,
        )
    )
    assert created.status == "requested"
    assert created.document_type == "attestation_scolarite"
    assert created.purpose == "CNAS"
    assert [n["user_id"] for n in notified] == ["sec-1"]

    # 2. Secretary issues in 1 click
    pending_doc = next(obj for obj in db_req.added if isinstance(obj, OfficialDocument))
    notified.clear()
    db_issue = FakeDb(
        get_map={
            (OfficialDocument, pending_doc.id): pending_doc,
            (School, "school-a"): school,
            (Student, "stu-1"): student,
        },
        results=[
            FakeResult(["M1 Finance"]),  # _student_class_name inside _build_snapshot
            FakeResult(["parent-1"]),    # _student_parent_ids
            FakeResult(),                # record_audit_event
        ],
    )
    issued = run(
        docs_router.issue_pending_request(
            pending_doc.id,
            request=_make_doc_request(f"/documents/{pending_doc.id}/issue"),
            payload=None,
            current_user=secretary,
            db=db_issue,
        )
    )
    assert issued.status == "issued"
    assert issued.reference_number and issued.reference_number.startswith("ATT-SCO-")
    assert issued.verify_code and len(issued.verify_code) >= 12
    assert issued.snapshot["school_city"] == "Oran"
    assert issued.snapshot["student_name"] == "Amine Rahmani"
    assert [n["user_id"] for n in notified] == ["parent-1"]

    # 3. Download PDF
    db_pdf = FakeDb(get_map={(OfficialDocument, pending_doc.id): pending_doc})
    pdf_resp = run(
        docs_router.download_document_pdf(
            pending_doc.id,
            request=_make_doc_request(f"/documents/{pending_doc.id}/pdf", method="GET"),
            current_user=secretary,
            db=db_pdf,
        )
    )
    assert pdf_resp.media_type == "application/pdf"
    assert pdf_resp.body.startswith(b"%PDF-1.4")


def test_direct_receipt_issue_and_public_qr_verify_plus_revocation(monkeypatch):
    async def fake_notif(*_args, **_kwargs):
        return None

    async def fake_rl(*_args, **_kwargs):
        return None

    monkeypatch.setattr(docs_router, "create_notification", fake_notif)
    monkeypatch.setattr(docs_router, "check_rate_limit", fake_rl)

    principal = make_user("dir-1", UserRole.principal)
    school = School(id="school-a", name="Institut Sup Alger")
    student = Student(id="stu-2", school_id="school-a", student_id="ISA-009", full_name="Sara Haddad")
    paid_at = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    invoice = TuitionInvoice(
        id="inv-1",
        school_id="school-a",
        student_id="stu-2",
        label="Tranche 1 Licence",
        amount_due=Decimal("80000.00"),
        amount_paid=Decimal("50000.00"),
    )
    payment = TuitionPayment(
        id="pay-1",
        school_id="school-a",
        invoice_id="inv-1",
        student_id="stu-2",
        amount=Decimal("50000.00"),
        payment_method="bank_transfer",
        receipt_number="REC-20261120-99AA11BB",
        paid_at=paid_at,
    )
    payment.invoice = invoice
    invoice.payments = [payment]

    db_direct = FakeDb(
        get_map={(School, "school-a"): school, (Student, "stu-2"): student},
        results=[
            FakeResult([payment]),      # _load_payment_snapshot
            FakeResult(["2026-2027"]),  # _current_academic_year
            FakeResult(["L2 Gestion"]), # _student_class_name
            FakeResult([]),             # _student_parent_ids
            FakeResult(),               # record_audit_event
        ],
    )
    issued = run(
        docs_router.issue_document_directly(
            docs_router.DirectIssueRequest(
                student_id="stu-2",
                document_type="recu_paiement",
                payment_id="pay-1",
            ),
            request=_make_doc_request("/documents/issue"),
            current_user=principal,
            db=db_direct,
        )
    )
    assert issued.status == "issued"
    assert issued.reference_number.startswith("REC-OFF-")
    assert issued.snapshot["payment"]["amount"] == 50000.0
    assert issued.snapshot["payment"]["remaining_after"] == 30000.0

    # Public QR verification returns authentic
    stored_doc = next(obj for obj in db_direct.added if isinstance(obj, OfficialDocument))
    db_verify = FakeDb(results=[FakeResult(), FakeResult([stored_doc])])
    verified = run(
        docs_router.verify_official_document(
            stored_doc.verify_code,
            request=_make_doc_request(f"/public/documents/{stored_doc.verify_code}", method="GET"),
            db=db_verify,
        )
    )
    assert verified["valid"] is True
    assert verified["status"] == "issued"
    assert verified["payment"]["amount"] == 50000.0

    # Revoke and re-verify via QR
    db_revoke = FakeDb(get_map={(OfficialDocument, stored_doc.id): stored_doc}, results=[FakeResult()])
    revoked = run(
        docs_router.revoke_issued_document(
            stored_doc.id,
            payload=docs_router.ReasonPayload(reason="Paiement annule par erreur"),
            request=_make_doc_request(f"/documents/{stored_doc.id}/revoke"),
            current_user=principal,
            db=db_revoke,
        )
    )
    assert revoked.status == "revoked"

    db_verify_revoked = FakeDb(results=[FakeResult(), FakeResult([stored_doc])])
    verified_after = run(
        docs_router.verify_official_document(
            stored_doc.verify_code,
            request=_make_doc_request(f"/public/documents/{stored_doc.verify_code}", method="GET"),
            db=db_verify_revoked,
        )
    )
    assert verified_after["valid"] is False
    assert verified_after["status"] == "revoked"
    assert verified_after["revoked_reason"] == "Paiement annule par erreur"
