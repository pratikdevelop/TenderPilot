import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import CompanyDocument, Organization, OrganizationMembership
from apps.tenders.ai import (
    TenderAIError,
    TenderAIQuotaExceeded,
    _redact_obvious_identifiers,
    _validate_result,
    analyze_workspace_tender,
)
from apps.tenders.models import (
    Tender,
    TenderAIUsage,
    TenderDocument,
    TenderRequirement,
    TenderWorkspaceAnalysis,
)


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
    monkeypatch.setattr(
        "apps.tenders.ai.generate_structured_completion",
        lambda *args, **kwargs: sample_result(),
    )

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

    detail = client.get(reverse("workspace_tender_detail", args=(workspace.pk, tender.pk)))
    assert detail.status_code == 200
    assert b"AI Tender Brief & Eligibility Match" in detail.content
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
def test_viewer_cannot_run_tender_ai_analysis(client, monkeypatch):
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
        calls.append(True)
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
    owner = make_user("ai-scope-owner", "scope-owner@example.com")
    other_owner = make_user("ai-other-owner", "other-owner@example.com")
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


def test_sensitive_identifiers_are_masked_before_company_text_is_sent():
    source = (
        "GSTIN 23ABCDE1234F1Z5 PAN ABCDE1234F "
        "Aadhaar 1234 5678 9012 email owner@example.com phone 9876543210"
    )
    redacted = _redact_obvious_identifiers(source)
    for value in (
        "23ABCDE1234F1Z5", "ABCDE1234F", "1234 5678 9012",
        "owner@example.com", "9876543210",
    ):
        assert value not in redacted


@pytest.mark.django_db
def test_unverified_company_evidence_cannot_produce_supported_match(
    monkeypatch, tmp_path
):
    owner = make_user("ai-evidence-owner", "ai-evidence-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-EVIDENCE")
    generated = []

    with override_settings(MEDIA_ROOT=tmp_path):
        document = CompanyDocument.objects.create(
            organization=workspace,
            document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
            original_filename="gst-certificate.pdf",
            file=SimpleUploadedFile(
                "gst-certificate.pdf",
                b"%PDF-1.7\nplaceholder",
                content_type="application/pdf",
            ),
        )
        evidence_title = f"Evidence #{document.pk} — GST certificate"
        monkeypatch.setattr(
            "apps.tenders.ai.extract_pdf_pages",
            lambda *args, **kwargs: [{
                "page": 1,
                "text": "GST certificate for Example Supplies Private Limited",
            }],
        )

        def fake_generate(messages, **kwargs):
            assert "23ABCDE1234F1Z5" not in messages[1]["content"]
            generated.append(True)
            result = sample_result()
            result["matches"][0]["status"] = "supported"
            result["matches"][0]["evidence_titles"] = [evidence_title]
            return result

        monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", fake_generate)
        record, reused = analyze_workspace_tender(tender, workspace, [document], owner)

    assert generated
    assert reused is False
    assert record.result["requirements"][0]["match"]["status"] == "unclear"


@pytest.mark.django_db
def test_ai_analysis_never_marks_curated_requirement_human_verified(monkeypatch):
    owner = make_user("ai-no-verify-owner", "ai-no-verify@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-NO-VERIFY")
    requirement = TenderRequirement.objects.create(
        tender=tender,
        category=TenderRequirement.Category.ELIGIBILITY,
        description="The bidder must hold a valid GST registration.",
        source_page=0,
        source_quote="The bidder must hold a valid GST registration.",
        human_verified=False,
    )
    monkeypatch.setattr(
        "apps.tenders.ai.generate_structured_completion",
        lambda *args, **kwargs: sample_result(),
    )
    analyze_workspace_tender(tender, workspace, [], owner)
    requirement.refresh_from_db()
    assert requirement.human_verified is False


@pytest.mark.django_db
def test_tender_document_download_requires_workspace_access(client, tmp_path):
    owner = make_user("ai-download-owner", "ai-download-owner@example.com")
    outsider = make_user("ai-download-outsider", "ai-download-outsider@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-DOWNLOAD")

    with override_settings(MEDIA_ROOT=tmp_path):
        document = TenderDocument.objects.create(
            tender=tender,
            title="Tender notice",
            file=SimpleUploadedFile(
                "notice.pdf",
                b"%PDF-1.7\npublic tender content",
                content_type="application/pdf",
            ),
        )
        url = reverse(
            "workspace_tender_document_download",
            args=(workspace.pk, tender.pk, document.pk),
        )
        client.force_login(owner)
        response = client.get(url)
        assert response.status_code == 200
        assert response["Content-Disposition"].startswith("attachment;")
        assert response["Cache-Control"] == "private, no-store"
        assert b"public tender content" in b"".join(response.streaming_content)

        client.force_login(outsider)
        assert client.get(url).status_code == 404

@pytest.mark.django_db
def test_ai_report_is_marked_stale_after_company_profile_changes(monkeypatch):
    from apps.tenders.ai import analysis_is_stale

    owner = make_user("ai-stale-owner", "ai-stale-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-STALE-PROFILE")
    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", lambda *args, **kwargs: sample_result())
    report, _ = analyze_workspace_tender(tender, workspace, [], owner)
    assert not analysis_is_stale(report, tender, workspace, [])
    workspace.legal_name = "Changed Supplies Private Limited"
    workspace.save()
    assert analysis_is_stale(report, tender, workspace, [])


@pytest.mark.django_db
def test_ai_report_is_marked_stale_after_selected_evidence_verification_changes(monkeypatch, tmp_path):
    from apps.tenders.ai import analysis_is_stale

    owner = make_user("ai-stale-evidence-owner", "ai-stale-evidence@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-STALE-EVIDENCE")
    with override_settings(MEDIA_ROOT=tmp_path):
        document = CompanyDocument.objects.create(
            organization=workspace, document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
            original_filename="gst.pdf",
            file=SimpleUploadedFile("gst.pdf", b"%PDF-1.7\\nevidence", content_type="application/pdf"),
        )
        monkeypatch.setattr("apps.tenders.ai.extract_pdf_pages", lambda *args, **kwargs: [{"page": 1, "text": "GST certificate for example company"}])
        monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", lambda *args, **kwargs: sample_result())
        report, _ = analyze_workspace_tender(tender, workspace, [document], owner)
        assert not analysis_is_stale(report, tender, workspace, [document])
        document.is_verified = True
        document.verified_by = owner
        document.verified_at = timezone.now()
        document.save()
        assert analysis_is_stale(report, tender, workspace, [document])


@pytest.mark.django_db
def test_ai_report_is_marked_stale_when_a_tender_document_is_added(monkeypatch):
    from apps.tenders.ai import analysis_is_stale

    owner = make_user("ai-stale-tender-owner", "ai-stale-tender@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-STALE-TENDER-DOC")
    monkeypatch.setattr("apps.tenders.ai.generate_structured_completion", lambda *args, **kwargs: sample_result())
    report, _ = analyze_workspace_tender(tender, workspace, [], owner)
    TenderDocument.objects.create(tender=tender, title="Revised tender terms", extracted_text="Revised clause 2.1 applies.")
    assert analysis_is_stale(report, tender, workspace, [])

@pytest.mark.django_db
def test_tender_source_identifiers_are_redacted_before_ai_provider_input():
    from apps.tenders.ai import _source_pages

    tender = make_tender("AI-TENDER-REDACTION")
    tender.description = (
        "Vendor details: PAN ABCDE1234F, GSTIN 23ABCDE1234F1Z5, "
        "Aadhaar 1234 5678 9012, email supplier@example.com, phone 9876543210."
    )
    tender.save()
    source_text = "\\n".join(item["text"] for item in _source_pages(tender))
    for identifier in (
        "ABCDE1234F",
        "23ABCDE1234F1Z5",
        "1234 5678 9012",
        "supplier@example.com",
        "9876543210",
    ):
        assert identifier not in source_text
    assert "[REDACTED PAN]" in source_text
    assert "[REDACTED GSTIN]" in source_text
    assert "[REDACTED EMAIL]" in source_text


@pytest.mark.django_db
def test_successful_ai_analysis_records_completed_usage(monkeypatch):
    owner = make_user("ai-usage-owner", "ai-usage-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-USAGE-SUCCESS")
    monkeypatch.setattr(
        "apps.tenders.ai.generate_structured_completion",
        lambda *args, **kwargs: sample_result(),
    )

    report, reused = analyze_workspace_tender(tender, workspace, [], owner)

    usage = TenderAIUsage.objects.get(organization=workspace, tender=tender)
    assert report.organization_id == workspace.pk
    assert reused is False
    assert usage.user_id == owner.pk
    assert usage.status == TenderAIUsage.Status.SUCCEEDED
    assert usage.finished_at is not None


@pytest.mark.django_db
def test_workspace_ai_usage_limit_blocks_provider_call(monkeypatch):
    owner = make_user("ai-usage-limit-owner", "ai-usage-limit-owner@example.com")
    workspace = make_workspace(owner)
    tender = make_tender("AI-USAGE-LIMIT")
    for _ in range(12):
        TenderAIUsage.objects.create(
            organization=workspace,
            tender=tender,
            user=owner,
            source_fingerprint="a" * 64,
            status=TenderAIUsage.Status.SUCCEEDED,
        )

    def provider_must_not_be_called(*args, **kwargs):
        raise AssertionError("Provider must not be called after quota is reached.")

    monkeypatch.setattr(
        "apps.tenders.ai.generate_structured_completion",
        provider_must_not_be_called,
    )
    with pytest.raises(TenderAIQuotaExceeded, match="workspace has reached"):
        analyze_workspace_tender(tender, workspace, [], owner)
    assert TenderAIUsage.objects.filter(organization=workspace).count() == 12


@pytest.mark.django_db
def test_user_ai_usage_limit_applies_across_workspaces(monkeypatch):
    owner = make_user("ai-user-limit-owner", "ai-user-limit-owner@example.com")
    workspace = make_workspace(owner, "Target workspace")
    other_workspace = Organization.objects.create(name="Second workspace", owner=owner)
    other_tender = make_tender("AI-USER-LIMIT-OTHER")
    target_tender = make_tender("AI-USER-LIMIT-TARGET")
    for _ in range(5):
        TenderAIUsage.objects.create(
            organization=other_workspace,
            tender=other_tender,
            user=owner,
            source_fingerprint="b" * 64,
            status=TenderAIUsage.Status.SUCCEEDED,
        )
    monkeypatch.setattr(
        "apps.tenders.ai.generate_structured_completion",
        lambda *args, **kwargs: sample_result(),
    )
    with pytest.raises(TenderAIQuotaExceeded, match="You have reached"):
        analyze_workspace_tender(target_tender, workspace, [], owner)
    assert not TenderAIUsage.objects.filter(organization=workspace).exists()
