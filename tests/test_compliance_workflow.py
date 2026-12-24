from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.bids.models import Bid, BidActivity
from apps.compliance.models import ComplianceItem
from apps.organizations.models import (
    CompanyDocument,
    Organization,
    OrganizationMembership,
)
from apps.tenders.models import Tender, TenderRequirement


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password="testing-password-123",
    )


def make_workspace(owner, name):
    workspace = Organization.objects.create(name=name, owner=owner)
    OrganizationMembership.objects.create(
        organization=workspace,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    return workspace


def add_member(workspace, user, role=OrganizationMembership.Role.MEMBER):
    OrganizationMembership.objects.create(
        organization=workspace,
        user=user,
        role=role,
        invited_by=workspace.owner,
    )


def make_bid(workspace, user, reference="COMPLIANCE-001"):
    tender = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=reference,
        title=f"Procurement opportunity {reference}",
        source_url=f"https://example.com/tenders/{reference}",
        submission_deadline=timezone.now() + timedelta(days=15),
    )
    requirement = TenderRequirement.objects.create(
        tender=tender,
        category=TenderRequirement.Category.ELIGIBILITY,
        clause_reference="3.1",
        description="Bidder must hold a valid GST registration.",
    )
    bid = Bid.objects.create(
        organization=workspace,
        tender=tender,
        created_by=user,
    )
    return bid, requirement


@pytest.mark.django_db
def test_bid_detail_materializes_checklist_and_member_can_update_progress(client):
    owner = make_user("compliance-owner", "compliance-owner@example.com")
    member = make_user("compliance-member", "compliance-member@example.com")
    workspace = make_workspace(owner, "Compliance workspace")
    add_member(workspace, member)
    bid, requirement = make_bid(workspace, owner)

    client.force_login(member)
    detail_url = reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    response = client.get(detail_url)

    item = ComplianceItem.objects.get(bid=bid, requirement=requirement)
    assert response.status_code == 200
    assert b"Compliance checklist" in response.content
    assert b"Bidder must hold a valid GST registration." in response.content

    response = client.post(
        detail_url,
        {
            "form_kind": "compliance",
            "compliance_item_id": item.pk,
            "status": ComplianceItem.Status.SATISFIED,
            "evidence_document": "",
        },
    )

    assert response.status_code == 302
    item.refresh_from_db()
    assert item.status == ComplianceItem.Status.SATISFIED
    assert item.human_verified is False


@pytest.mark.django_db
def test_only_workspace_owner_or_admin_can_verify_and_edits_reopen_review(client):
    owner = make_user("review-owner", "review-owner@example.com")
    member = make_user("review-member", "review-member@example.com")
    workspace = make_workspace(owner, "Review workspace")
    add_member(workspace, member)
    bid, requirement = make_bid(workspace, owner, "COMPLIANCE-REVIEW")
    item = ComplianceItem.objects.create(
        bid=bid,
        requirement=requirement,
        status=ComplianceItem.Status.SATISFIED,
    )
    verify_url = reverse(
        "workspace_verify_compliance_item",
        args=(workspace.pk, bid.pk, item.pk),
    )

    client.force_login(member)
    assert client.post(verify_url).status_code == 403

    client.force_login(owner)
    assert client.post(verify_url).status_code == 302
    item.refresh_from_db()
    assert item.human_verified is True
    assert item.verified_by_id == owner.pk
    assert item.verified_at is not None

    client.post(
        reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)),
        {
            "form_kind": "compliance",
            "compliance_item_id": item.pk,
            "status": ComplianceItem.Status.IN_PROGRESS,
            "evidence_document": "",
        },
    )
    item.refresh_from_db()
    assert item.status == ComplianceItem.Status.IN_PROGRESS
    assert item.human_verified is False
    assert item.verified_by is None
    assert item.verified_at is None


@pytest.mark.django_db
def test_company_evidence_upload_is_admin_only_and_download_is_workspace_scoped(
    client, tmp_path
):
    owner = make_user("evidence-owner", "evidence-owner@example.com")
    member = make_user("evidence-member", "evidence-member@example.com")
    outsider = make_user("evidence-outsider", "evidence-outsider@example.com")
    workspace = make_workspace(owner, "Evidence workspace")
    add_member(workspace, member)
    bid, _requirement = make_bid(workspace, owner, "COMPLIANCE-EVIDENCE")
    detail_url = reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    upload_data = {
        "form_kind": "document_upload",
        "document_type": CompanyDocument.DocumentType.GST_CERTIFICATE,
        "issued_on": "",
        "expires_on": "",
    }

    with override_settings(MEDIA_ROOT=tmp_path):
        client.force_login(member)
        member_response = client.post(
            detail_url,
            {
                **upload_data,
                "file": SimpleUploadedFile(
                    "gst-certificate.pdf",
                    b"%PDF-1.7\nprivate workspace evidence",
                    content_type="application/pdf",
                ),
            },
        )
        assert member_response.status_code == 403

        client.force_login(owner)
        upload_response = client.post(
            detail_url,
            {
                **upload_data,
                "file": SimpleUploadedFile(
                    "gst-certificate.pdf",
                    b"%PDF-1.7\nprivate workspace evidence",
                    content_type="application/pdf",
                ),
            },
        )
        assert upload_response.status_code == 302

        document = CompanyDocument.objects.get(organization=workspace)
        download_url = reverse(
            "workspace_document_download",
            args=(workspace.pk, document.pk),
        )
        client.force_login(member)
        download_response = client.get(download_url)
        assert download_response.status_code == 200
        assert download_response["Content-Disposition"].startswith("attachment;")
        downloaded_content = b"".join(download_response.streaming_content)
        assert b"private workspace evidence" in downloaded_content
        assert "/media/" not in download_response["Content-Disposition"]

        client.force_login(outsider)
        assert client.get(download_url).status_code == 404


@pytest.mark.django_db
def test_evidence_form_rejects_foreign_workspace_documents(client):
    owner = make_user("evidence-scope-owner", "scope-owner@example.com")
    other_owner = make_user("evidence-other-owner", "other-owner@example.com")
    workspace = make_workspace(owner, "Evidence scope A")
    other_workspace = make_workspace(other_owner, "Evidence scope B")
    bid, requirement = make_bid(workspace, owner, "COMPLIANCE-SCOPE")
    item = ComplianceItem.objects.create(bid=bid, requirement=requirement)
    foreign_document = CompanyDocument.objects.create(
        organization=other_workspace,
        document_type=CompanyDocument.DocumentType.OTHER,
        original_filename="foreign.pdf",
    )

    client.force_login(owner)
    response = client.post(
        reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)),
        {
            "form_kind": "compliance",
            "compliance_item_id": item.pk,
            "status": ComplianceItem.Status.SATISFIED,
            "evidence_document": foreign_document.pk,
        },
    )

    assert response.status_code == 400
    item.refresh_from_db()
    assert item.evidence_document is None


@pytest.mark.django_db
def test_document_upload_rejects_mismatched_file_signature(client, tmp_path):
    owner = make_user("signature-owner", "signature-owner@example.com")
    workspace = make_workspace(owner, "Signature workspace")
    bid, _requirement = make_bid(workspace, owner, "COMPLIANCE-SIGNATURE")

    with override_settings(MEDIA_ROOT=tmp_path):
        client.force_login(owner)
        response = client.post(
            reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)),
            {
                "form_kind": "document_upload",
                "document_type": CompanyDocument.DocumentType.OTHER,
                "issued_on": "",
                "expires_on": "",
                "file": SimpleUploadedFile(
                    "not-a-pdf.pdf",
                    b"<html>not really a PDF</html>",
                    content_type="application/pdf",
                ),
            },
        )

    assert response.status_code == 400
    assert not CompanyDocument.objects.filter(organization=workspace).exists()



@pytest.mark.django_db
def test_workspace_admin_can_verify_and_reopen_company_evidence(client, tmp_path):
    owner = make_user("evidence-verify-owner", "evidence-verify-owner@example.com")
    member = make_user("evidence-verify-member", "evidence-verify-member@example.com")
    outsider = make_user("evidence-verify-outsider", "evidence-verify-outsider@example.com")
    workspace = make_workspace(owner, "Evidence verification workspace")
    add_member(workspace, member)
    bid, _requirement = make_bid(workspace, owner, "EVIDENCE-VERIFY")

    with override_settings(MEDIA_ROOT=tmp_path):
        document = CompanyDocument.objects.create(
            organization=workspace,
            document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
            original_filename="gst-certificate.pdf",
            file=SimpleUploadedFile(
                "gst-certificate.pdf",
                b"%PDF-1.7\\nprivate evidence",
                content_type="application/pdf",
            ),
        )
        verify_url = reverse(
            "workspace_verify_company_document",
            args=(workspace.pk, bid.pk, document.pk),
        )

        client.force_login(member)
        assert client.post(verify_url).status_code == 403

        client.force_login(owner)
        assert client.post(verify_url).status_code == 302
        document.refresh_from_db()
        assert document.is_verified is True
        assert document.verified_by_id == owner.pk
        assert document.verified_at is not None
        assert bid.activities.filter(
            event_type=BidActivity.EventType.EVIDENCE_VERIFIED,
            actor=owner,
        ).exists()

        detail = client.get(reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)))
        assert b"Workspace verified by" in detail.content
        assert b"Reopen verification" in detail.content

        assert client.post(verify_url).status_code == 302
        document.refresh_from_db()
        assert document.is_verified is False
        assert document.verified_by is None
        assert document.verified_at is None
        assert bid.activities.filter(
            event_type=BidActivity.EventType.EVIDENCE_REOPENED,
            actor=owner,
        ).exists()

        client.force_login(outsider)
        assert client.post(verify_url).status_code == 404


@pytest.mark.django_db
def test_expired_or_missing_company_evidence_cannot_be_verified(client, tmp_path):
    owner = make_user("evidence-expiry-owner", "evidence-expiry-owner@example.com")
    workspace = make_workspace(owner, "Evidence expiry workspace")
    bid, _requirement = make_bid(workspace, owner, "EVIDENCE-EXPIRY")

    with override_settings(MEDIA_ROOT=tmp_path):
        expired = CompanyDocument.objects.create(
            organization=workspace,
            document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
            original_filename="expired.pdf",
            expires_on=timezone.localdate() - timedelta(days=1),
            file=SimpleUploadedFile(
                "expired.pdf",
                b"%PDF-1.7\\nexpired evidence",
                content_type="application/pdf",
            ),
        )
        no_file = CompanyDocument.objects.create(
            organization=workspace,
            document_type=CompanyDocument.DocumentType.OTHER,
            original_filename="missing.pdf",
        )
        client.force_login(owner)
        expired_url = reverse(
            "workspace_verify_company_document",
            args=(workspace.pk, bid.pk, expired.pk),
        )
        no_file_url = reverse(
            "workspace_verify_company_document",
            args=(workspace.pk, bid.pk, no_file.pk),
        )
        assert client.post(expired_url).status_code == 302
        assert client.post(no_file_url).status_code == 302
        expired.refresh_from_db()
        no_file.refresh_from_db()
        assert expired.is_verified is False
        assert no_file.is_verified is False
