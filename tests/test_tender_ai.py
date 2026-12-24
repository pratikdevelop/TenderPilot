import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import CompanyDocument, Organization, OrganizationMembership
from apps.tenders.ai import TenderAIError, _validate_result, analyze_workspace_tender
from apps.tenders.models import Tender, TenderWorkspaceAnalysis


def make_user(username, email):
    return get_user_model().objects.create_user(
        username=username,
        email=email,
        password="testing-password-123",
    )


def make_workspace(owner, name="AI workspace"):
    workspace = Organization.objects.create(
        name=name,
        legal_name="Example Supplies Private Limited",
        registered_city="Indore",
        registered_state="Madhya Pradesh",
        gstin="23ABCDE1234F1Z5",
        owner=owner,
    )
    OrganizationMembership.objects.create(
        organization=workspace,
        user=owner,
        role=OrganizationMembership.Role.OWNER,
    )
    return workspace


def make_tender(reference="AI-TENDER-001"):
    return Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference=reference,
        title="Supply of electrical equipment",
        authority="Central Procurement Authority",
        source_url="https://example.com/tender/ai",
        description=(
            "The bidder must hold a valid GST registration. The bidder must have "
            "completed similar supply work during the previous three financial years."
        ),
        submission_deadline=timezone.now() + timezone.timedelta(days=20),
    )


def sample_result():
    quote = "The bidder must hold a valid GST registration."
    return {
        "summary": "Supply of electrical equipment for the issuing authority.",
        "scope": "Supply and delivery of electrical equipment.",
        "readiness_note": "The evidence inventory needs human review.",
        "key_dates": [],
        "requirements": [{
            "category": "eligibility",
            "clause_reference": "3.1",
            "description": "The bidder must hold a valid GST registration.",
            "mandatory": True,
            "source_document": "Tender catalogue record",
            "source_page": 0,
            "source_quote": quote,
        }],
        "risks": [],
        "matches": [{
            "requirement_index": 0,
            "status": "missing_evidence",
            "explanation": "No GST certificate PDF was selected for this analysis.",
            "evidence_titles": [],
            "next_action": "Select a verified GST certificate and review its validity.",
        }],
    }


@pytest.mark.django_db
def test_workspace_tender_analysis_is_private_and_persisted(client, monkeypatch):
    owner = make_user("ai-owner", "ai-owner@example.com")
    outsider = make_user("ai-outsider", "ai-outsider@example.com")
    workspace = make_workspace(owner)
    tender = make_tender()

    def fake_generate(*args, **kwargs):
        return sample_result()

    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", fake_generate)
    client.force_login(owner)
    response = client.post(
        reverse("workspace_tender_ai_analyze", args=(workspace.pk, tender.pk)),
        {"confirm_ai_data_sharing": "on"},
    )

    assert response.status_code == 302
    report = TenderWorkspaceAnalysis.objects.get(organization=workspace, tender=tender)
    assert report.created_by == owner
    assert report.result["readiness_status"] == "insufficient_information"
    assert report.result["requirements"][0]["match"]["status"] == "missing_evidence"

    detail = client.get(
        reverse("workspace_tender_detail", args=(workspace.pk, tender.pk))
    )
    assert detail.status_code == 200
    assert b"AI Tender Brief & Eligibility Match" in detail.content
    assert b"missing_evidence" not in detail.content
    assert b"Evidence missing" in detail.content

    client.force_login(outsider)
    assert client.get(
        reverse("workspace_tender_detail", args=(workspace.pk, tender.pk))
    ).status_code == 404


@pytest.mark.django_db
def test_ai_analysis_requires_explicit_data_sharing_consent(client, monkeypatch):
    owner = make_user("ai-consent-owner", "ai-consent-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-CONSENT")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("AI provider must not be called without consent")

    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", fail_if_called)
    client.force_login(owner)
    response = client.post(
        reverse("workspace_tender_ai_analyze", args=(workspace.pk, tender.pk)),
        {},
    )

    assert response.status_code == 302
    assert not TenderWorkspaceAnalysis.objects.filter(organization=workspace).exists()


@pytest.mark.django_db
def test_viewer_cannot_send_workspace_evidence_to_ai(client, monkeypatch):
    owner = make_user("ai-view-owner", "ai-view-owner@example.com")
    viewer = make_user("ai-viewer", "ai-viewer@example.com")
    workspace = make_workspace(owner)
    OrganizationMembership.objects.create(
        organization=workspace,
        user=viewer,
        role=OrganizationMembership.Role.VIEWER,
    )
    tender = make_tender("AI-VIEWER")

    def fail_if_called(*args, **kwargs):
        raise AssertionError("AI provider must not be called by a viewer")

    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", fail_if_called)
    client.force_login(viewer)
    response = client.post(
        reverse("workspace_tender_ai_analyze", args=(workspace.pk, tender.pk)),
        {"confirm_ai_data_sharing": "on"},
    )
    assert response.status_code == 403


@pytest.mark.django_db
def test_analysis_reuses_existing_report_for_identical_inputs(monkeypatch):
    owner = make_user("ai-cache-owner", "ai-cache-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-CACHE")
    calls = []

    def fake_generate(*args, **kwargs):
        calls.append(1)
        return sample_result()

    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", fake_generate)
    first, reused_first = analyze_workspace_tender(tender, workspace, [], owner)
    second, reused_second = analyze_workspace_tender(tender, workspace, [], owner)

    assert first.pk == second.pk
    assert reused_first is False
    assert reused_second is True
    assert len(calls) == 1


@pytest.mark.django_db
def test_ai_citations_must_match_a_known_source_quote():
    result = sample_result()
    sources = [{
        "document": "Tender catalogue record",
        "page": 0,
        "text": "Tender description: The bidder must hold a valid GST registration.",
    }]
    result["requirements"][0]["source_quote"] = "The bidder must hold a valid bank guarantee."
    with pytest.raises(TenderAIError, match="quote"):
        _validate_result(result, sources, [])


@pytest.mark.django_db
def test_selected_company_evidence_must_belong_to_current_workspace(client):
    owner = make_user("ai-scope-owner", "ai-scope-owner@example.com")
    other_owner = make_user("ai-other-owner", "ai-other-owner@example.com")
    workspace = make_workspace(owner, "AI scope A")
    other_workspace = make_workspace(other_owner, "AI scope B")
    tender = make_tender("AI-SCOPE")
    foreign = CompanyDocument.objects.create(
        organization=other_workspace,
        document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
        original_filename="gst-certificate.pdf",
    )

    client.force_login(owner)
    response = client.post(
        reverse("workspace_tender_ai_analyze", args=(workspace.pk, tender.pk)),
        {
            "confirm_ai_data_sharing": "on",
            "evidence_document_ids": [str(foreign.pk)],
        },
    )
    assert response.status_code == 302
    assert not TenderWorkspaceAnalysis.objects.filter(organization=workspace).exists()
