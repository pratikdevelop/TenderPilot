import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone

from apps.organizations.models import (
    CompanyDocument,
    Organization,
    OrganizationActivity,
    OrganizationMembership,
)


def make_user(username, email):
    return get_user_model().objects.create_user(username=username, email=email, password="testing-password-123")


def make_workspace(owner):
    workspace = Organization.objects.create(name="Evidence workspace", legal_name="Example Supplies Private Limited", owner=owner)
    OrganizationMembership.objects.create(organization=workspace, user=owner, role=OrganizationMembership.Role.OWNER)
    return workspace


def profile_payload(**overrides):
    values = {
        "form_kind": "profile",
        "name": "Example Supplies",
        "legal_name": "Example Supplies Private Limited",
        "gstin": "23ABCDE1234F1Z5",
        "pan": "ABCDE1234F",
        "registered_state": "Madhya Pradesh",
        "registered_city": "Indore",
        "website": "https://example.com",
    }
    values.update(overrides)
    return values


@pytest.mark.django_db
def test_owner_can_edit_company_profile_and_change_is_audited(client):
    owner = make_user("profile-owner", "profile-owner@example.com")
    workspace = make_workspace(owner)
    client.force_login(owner)
    response = client.post(reverse("workspace_settings", args=(workspace.pk,)), profile_payload(name="Example Infrastructure"))
    workspace.refresh_from_db()
    assert response.status_code == 302
    assert workspace.name == "Example Infrastructure"
    event = OrganizationActivity.objects.get(organization=workspace, event_type=OrganizationActivity.EventType.PROFILE_UPDATED)
    assert event.actor_id == owner.pk
    assert event.details["changed_fields"] == ["name", "gstin", "pan", "registered_state", "registered_city", "website"]


@pytest.mark.django_db
@pytest.mark.parametrize(("gstin", "pan"), [
    ("invalid", ""), ("23ABCDE1234F1Z5", "AAAAA0000A"), ("", "INVALID"),
])
def test_company_profile_rejects_invalid_or_mismatched_tax_ids(client, gstin, pan):
    owner = make_user("tax-owner-" + str(abs(hash((gstin, pan)))), "tax-owner@example.com")
    workspace = make_workspace(owner)
    client.force_login(owner)
    response = client.post(reverse("workspace_settings", args=(workspace.pk,)), profile_payload(gstin=gstin, pan=pan))
    workspace.refresh_from_db()
    assert response.status_code == 200
    assert workspace.gstin == ""
    assert workspace.pan == ""
    assert not OrganizationActivity.objects.filter(organization=workspace, event_type=OrganizationActivity.EventType.PROFILE_UPDATED).exists()


@pytest.mark.django_db
def test_workspace_evidence_can_be_uploaded_verified_and_downloaded_without_a_bid(client, tmp_path, settings):
    owner = make_user("library-owner", "library-owner@example.com")
    outsider = make_user("library-outsider", "library-outsider@example.com")
    workspace = make_workspace(owner)
    settings.MEDIA_ROOT = tmp_path
    client.force_login(owner)
    upload = client.post(reverse("workspace_settings", args=(workspace.pk,)), {
        "form_kind": "document_upload",
        "document_type": CompanyDocument.DocumentType.GST_CERTIFICATE,
        "issued_on": "", "expires_on": "",
        "file": SimpleUploadedFile("gst-certificate.pdf", b"%PDF-1.7\nworkspace evidence", content_type="application/pdf"),
    })
    document = CompanyDocument.objects.get(organization=workspace)
    assert upload.status_code == 302 and document.file
    assert OrganizationActivity.objects.filter(organization=workspace, event_type=OrganizationActivity.EventType.EVIDENCE_UPLOADED).exists()
    verify_url = reverse("workspace_verify_company_document", args=(workspace.pk, document.pk))
    assert client.post(verify_url).status_code == 302
    document.refresh_from_db()
    assert document.is_verified and document.verified_by_id == owner.pk and document.verified_at
    assert OrganizationActivity.objects.filter(organization=workspace, event_type=OrganizationActivity.EventType.EVIDENCE_VERIFIED).exists()
    download_url = reverse("workspace_document_download", args=(workspace.pk, document.pk))
    response = client.get(download_url)
    assert response.status_code == 200
    assert response["Content-Disposition"].startswith("attachment;")
    assert response["Cache-Control"] == "private, no-store"
    assert b"workspace evidence" in b"".join(response.streaming_content)
    client.force_login(outsider)
    assert client.get(download_url).status_code == 404


@pytest.mark.django_db
def test_member_can_view_but_cannot_edit_profile_upload_or_verify_evidence(client):
    owner = make_user("library-admin-owner", "library-admin-owner@example.com")
    member = make_user("library-member", "library-member@example.com")
    workspace = make_workspace(owner)
    OrganizationMembership.objects.create(organization=workspace, user=member, role=OrganizationMembership.Role.MEMBER)
    document = CompanyDocument.objects.create(organization=workspace, document_type=CompanyDocument.DocumentType.GST_CERTIFICATE, original_filename="gst-certificate.pdf")
    client.force_login(member)
    assert client.get(reverse("workspace_settings", args=(workspace.pk,))).status_code == 200
    assert client.post(reverse("workspace_settings", args=(workspace.pk,)), profile_payload(name="Not allowed")).status_code == 403
    assert client.post(reverse("workspace_verify_company_document", args=(workspace.pk, document.pk))).status_code == 403


@pytest.mark.django_db
def test_expired_company_evidence_cannot_be_verified_from_workspace_library(client, tmp_path, settings):
    owner = make_user("expired-library-owner", "expired-library-owner@example.com")
    workspace = make_workspace(owner)
    document = CompanyDocument.objects.create(
        organization=workspace, document_type=CompanyDocument.DocumentType.GST_CERTIFICATE,
        original_filename="expired.pdf", expires_on=timezone.localdate() - timezone.timedelta(days=1),
        file=SimpleUploadedFile("expired.pdf", b"%PDF-1.7\nexpired evidence", content_type="application/pdf"),
    )
    settings.MEDIA_ROOT = tmp_path
    client.force_login(owner)
    response = client.post(reverse("workspace_verify_company_document", args=(workspace.pk, document.pk)), follow=True)
    document.refresh_from_db()
    assert response.status_code == 200 and not document.is_verified
    assert b"Expired company evidence cannot be verified" in response.content
