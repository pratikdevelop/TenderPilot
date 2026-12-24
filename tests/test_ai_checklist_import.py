from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.bids.models import Bid
from apps.compliance.models import ComplianceItem
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.ai import build_source_versions
from apps.tenders.models import (
    Tender,
    TenderRequirement,
    TenderWorkspaceAnalysis,
    WorkspaceTenderRequirement,
)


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


def make_tender(reference):
    return Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=reference,
        title=f"Procurement opportunity {reference}",
        source_url=f"https://example.com/tenders/{reference}",
        submission_deadline=timezone.now() + timedelta(days=20),
        description="Supply and installation of industrial equipment under government procurement.",
    )


def make_analysis(tender, workspace, owner, *, stale=False):
    versions = {} if stale else build_source_versions(tender, workspace, [])
    return TenderWorkspaceAnalysis.objects.create(
        organization=workspace,
        tender=tender,
        created_by=owner,
        result={
            "requirements": [
                {
                    "category": "eligibility",
                    "clause_reference": "3.1",
                    "description": "The bidder must hold a valid GST registration.",
                    "mandatory": True,
                    "source_document": "Tender document #1",
                    "source_page": 4,
                    "source_quote": "The bidder shall hold a valid GST registration.",
                },
                {
                    "category": "financial",
                    "clause_reference": "4.2",
                    "description": "The bidder must provide audited turnover statements.",
                    "mandatory": True,
                    "source_document": "Tender document #1",
                    "source_page": 7,
                    "source_quote": "Audited turnover statements must be submitted.",
                },
            ],
        },
        model_name="test-model",
        source_fingerprint=("a" * 64),
        evidence_document_ids=[],
        source_versions=versions,
        consented_at=timezone.now(),
        generated_at=timezone.now(),
    )


@pytest.mark.django_db
def test_owner_can_import_ai_requirements_into_private_bid_checklist_idempotently(client):
    owner = make_user("ai-checklist-owner", "ai-checklist-owner@example.com")
    workspace = make_workspace(owner, "AI checklist workspace")
    tender = make_tender("AI-CHECKLIST-IMPORT")
    bid = Bid.objects.create(organization=workspace, tender=tender, created_by=owner)
    analysis = make_analysis(tender, workspace, owner)
    url = reverse("workspace_import_ai_requirements", args=(workspace.pk, bid.pk))
    client.force_login(owner)

    response = client.post(url)
    assert response.status_code == 302
    assert response.url == reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    assert WorkspaceTenderRequirement.objects.filter(analysis=analysis).count() == 2
    assert ComplianceItem.objects.filter(bid=bid, workspace_requirement__analysis=analysis).count() == 2
    assert not TenderRequirement.objects.filter(tender=tender).exists()

    response = client.post(url)
    assert response.status_code == 302
    assert WorkspaceTenderRequirement.objects.filter(analysis=analysis).count() == 2
    assert ComplianceItem.objects.filter(bid=bid, workspace_requirement__analysis=analysis).count() == 2

    detail = client.get(reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)))
    assert detail.status_code == 200
    assert b"The bidder must hold a valid GST registration." in detail.content
    assert b"AI extracted" in detail.content


@pytest.mark.django_db
def test_ai_requirement_import_is_workspace_scoped_and_viewer_read_only(client):
    owner_a = make_user("ai-checklist-owner-a", "ai-checklist-owner-a@example.com")
    owner_b = make_user("ai-checklist-owner-b", "ai-checklist-owner-b@example.com")
    viewer = make_user("ai-checklist-viewer", "ai-checklist-viewer@example.com")
    workspace_a = make_workspace(owner_a, "AI workspace A")
    workspace_b = make_workspace(owner_b, "AI workspace B")
    tender = make_tender("AI-CHECKLIST-SCOPE")
    bid_a = Bid.objects.create(organization=workspace_a, tender=tender, created_by=owner_a)
    bid_b = Bid.objects.create(organization=workspace_b, tender=tender, created_by=owner_b)
    make_analysis(tender, workspace_a, owner_a)
    OrganizationMembership.objects.create(
        organization=workspace_a,
        user=viewer,
        role=OrganizationMembership.Role.VIEWER,
    )

    client.force_login(owner_b)
    foreign_url = reverse("workspace_import_ai_requirements", args=(workspace_b.pk, bid_b.pk))
    assert client.post(foreign_url).status_code == 404
    assert not ComplianceItem.objects.filter(bid=bid_b).exists()

    client.force_login(viewer)
    viewer_url = reverse("workspace_import_ai_requirements", args=(workspace_a.pk, bid_a.pk))
    assert client.post(viewer_url).status_code == 403
    assert not ComplianceItem.objects.filter(bid=bid_a).exists()


@pytest.mark.django_db
def test_stale_ai_report_cannot_be_imported_into_compliance_checklist(client):
    owner = make_user("ai-checklist-stale-owner", "ai-checklist-stale-owner@example.com")
    workspace = make_workspace(owner, "AI stale workspace")
    tender = make_tender("AI-CHECKLIST-STALE")
    bid = Bid.objects.create(organization=workspace, tender=tender, created_by=owner)
    make_analysis(tender, workspace, owner, stale=True)
    client.force_login(owner)

    response = client.post(
        reverse("workspace_import_ai_requirements", args=(workspace.pk, bid.pk)),
        follow=True,
    )

    assert response.status_code == 200
    assert not WorkspaceTenderRequirement.objects.exists()
    assert not ComplianceItem.objects.filter(bid=bid).exists()
    assert b"out of date" in response.content



@pytest.mark.django_db
def test_new_bid_checklist_uses_only_current_ai_requirement_version(client):
    owner = make_user("ai-version-owner", "ai-version-owner@example.com")
    workspace = make_workspace(owner, "AI version workspace")
    tender = make_tender("AI-CHECKLIST-VERSION")
    bid = Bid.objects.create(organization=workspace, tender=tender, created_by=owner)
    analysis = make_analysis(tender, workspace, owner)

    old_requirement = WorkspaceTenderRequirement.objects.create(
        analysis=analysis,
        source_fingerprint="c" * 64,
        source_index=0,
        description="Old source: submit the previous turnover format.",
        source_document="Old tender document",
        source_page=5,
        source_quote="Previous turnover format must be submitted.",
    )
    analysis.source_fingerprint = "d" * 64
    analysis.save(update_fields=("source_fingerprint", "updated_at"))
    current_requirement = WorkspaceTenderRequirement.objects.create(
        analysis=analysis,
        source_fingerprint=analysis.source_fingerprint,
        source_index=0,
        description="Current source: submit audited turnover statements.",
        source_document="Revised tender document",
        source_page=8,
        source_quote="Audited turnover statements must be submitted.",
    )

    client.force_login(owner)
    response = client.get(reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)))

    assert response.status_code == 200
    assert ComplianceItem.objects.filter(
        bid=bid, workspace_requirement=old_requirement
    ).count() == 0
    assert ComplianceItem.objects.filter(
        bid=bid, workspace_requirement=current_requirement
    ).count() == 1
    assert b"Current source: submit audited turnover statements." in response.content


@pytest.mark.django_db
def test_stale_ai_requirements_are_not_auto_materialized_into_new_bids(client):
    owner = make_user("ai-stale-auto-owner", "ai-stale-auto-owner@example.com")
    workspace = make_workspace(owner, "AI stale auto workspace")
    tender = make_tender("AI-STALE-AUTO-MATERIALIZE")
    bid = Bid.objects.create(organization=workspace, tender=tender, created_by=owner)
    analysis = make_analysis(tender, workspace, owner)
    stale_requirement = WorkspaceTenderRequirement.objects.create(
        analysis=analysis,
        source_fingerprint=analysis.source_fingerprint,
        source_index=0,
        description="Old AI clause must not be copied to a new bid.",
        source_document="Old tender document",
        source_page=3,
        source_quote="The old clause from the tender document.",
    )
    workspace.legal_name = "Updated Supplies Private Limited"
    workspace.save(update_fields=("legal_name", "updated_at"))
    client.force_login(owner)

    response = client.get(reverse("workspace_bid_detail", args=(workspace.pk, bid.pk)))

    assert response.status_code == 200
    assert b"out of date" in response.content
    assert not ComplianceItem.objects.filter(
        bid=bid, workspace_requirement=stale_requirement
    ).exists()
