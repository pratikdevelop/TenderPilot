from datetime import timedelta

import pytest
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from apps.bids.models import Bid, BidActivity
from apps.organizations.models import Organization, OrganizationMembership
from apps.tenders.admin import TenderAdmin, TenderDocumentAdmin
from apps.tenders.models import Tender, TenderDocument


def make_user(username):
    return get_user_model().objects.create_user(
        username=username,
        email=f"{username}@example.com",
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


def pdf_upload(name="notice.pdf", content=None):
    if content is None:
        content = b"%PDF-1.4\\nSynthetic tender notice.\\n%%EOF"
    return SimpleUploadedFile(name, content, content_type="application/pdf")


def make_private_tender(workspace, uploader, reference, *, with_document=True):
    tender = Tender.objects.create(
        source=Tender.Source.WORKSPACE_UPLOAD,
        source_reference=reference,
        organization=workspace,
        uploaded_by=uploader,
        title=f"Private tender {reference}",
        submission_deadline=timezone.now() + timedelta(days=14),
        source_url="",
        status=Tender.Status.ACTIVE,
    )
    document = None
    if with_document:
        document = TenderDocument.objects.create(
            tender=tender,
            title="notice.pdf",
            file=pdf_upload(),
        )
    return tender, document


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role",
    [
        OrganizationMembership.Role.OWNER,
        OrganizationMembership.Role.ADMIN,
        OrganizationMembership.Role.MEMBER,
    ],
)
def test_workspace_owners_admins_and_members_can_upload_private_tenders(client, role):
    owner = make_user(f"upload-owner-{role}")
    workspace = make_workspace(owner, f"Upload workspace {role}")
    if role == OrganizationMembership.Role.OWNER:
        actor = owner
    else:
        actor = make_user(f"upload-actor-{role}")
        add_member(workspace, actor, role)

    client.force_login(actor)
    response = client.post(
        reverse("workspace_tender_upload", args=(workspace.pk,)),
        {
            "title": "Road maintenance and resurfacing",
            "submission_deadline": "2030-04-20T16:30",
            "file": pdf_upload(),
        },
    )

    assert response.status_code == 302
    tender = Tender.objects.get(
        organization=workspace,
        source=Tender.Source.WORKSPACE_UPLOAD,
        title="Road maintenance and resurfacing",
    )
    assert tender.uploaded_by == actor
    assert tender.submission_deadline is not None
    assert tender.source_url == ""
    document = tender.documents.get()
    assert document.file.name.endswith(".pdf")
    assert document.sha256


@pytest.mark.django_db
def test_viewers_can_review_private_tenders_but_cannot_upload_or_start_bids(client):
    owner = make_user("private-viewer-owner")
    viewer = make_user("private-viewer")
    workspace = make_workspace(owner, "Viewer workspace")
    add_member(workspace, viewer, OrganizationMembership.Role.VIEWER)
    tender, _document = make_private_tender(workspace, owner, "VIEWER-UPLOAD")

    client.force_login(viewer)
    page = client.get(
        reverse("workspace_tender_detail", args=(workspace.pk, tender.pk))
    )
    assert page.status_code == 200

    upload_page = client.get(reverse("workspace_tender_upload", args=(workspace.pk,)))
    assert upload_page.status_code == 403
    upload_post = client.post(
        reverse("workspace_tender_upload", args=(workspace.pk,)),
        {
            "title": "Not allowed",
            "submission_deadline": "2030-04-20T16:30",
            "file": pdf_upload(),
        },
    )
    assert upload_post.status_code == 403

    start_bid = client.post(
        reverse("workspace_start_bid", args=(workspace.pk, tender.pk))
    )
    assert start_bid.status_code == 403
    remove = client.post(
        reverse("workspace_tender_remove", args=(workspace.pk, tender.pk))
    )
    assert remove.status_code == 403


@pytest.mark.django_db
def test_private_tender_routes_are_scoped_to_the_exact_workspace(client):
    owner_a = make_user("private-scope-owner-a")
    owner_b = make_user("private-scope-owner-b")
    workspace_a = make_workspace(owner_a, "Workspace A")
    workspace_b = make_workspace(owner_b, "Workspace B")
    private_a, _ = make_private_tender(workspace_a, owner_a, "PRIVATE-A")
    private_b, document_b = make_private_tender(workspace_b, owner_b, "PRIVATE-B")
    shared = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="SHARED-SOURCE",
        title="Shared catalogue opportunity",
        source_url="https://example.com/shared",
    )

    client.force_login(owner_a)
    listing = client.get(reverse("workspace_tender_list", args=(workspace_a.pk,)))
    assert listing.status_code == 200
    assert private_a.title.encode() in listing.content
    assert shared.title.encode() in listing.content
    assert private_b.title.encode() not in listing.content

    foreign_detail = client.get(
        reverse("workspace_tender_detail", args=(workspace_a.pk, private_b.pk))
    )
    foreign_analysis = client.post(
        reverse("workspace_tender_ai_analyze", args=(workspace_a.pk, private_b.pk)),
        {"confirm_ai_data_sharing": "on"},
    )
    foreign_download = client.get(
        reverse(
            "workspace_tender_document_download",
            args=(workspace_a.pk, private_b.pk, document_b.pk),
        )
    )
    foreign_start_bid = client.post(
        reverse("workspace_start_bid", args=(workspace_a.pk, private_b.pk))
    )
    assert foreign_detail.status_code == 404
    assert foreign_analysis.status_code == 404
    assert foreign_download.status_code == 404
    assert foreign_start_bid.status_code == 404

    client.force_login(owner_b)
    own_workspace_listing = client.get(
        reverse("workspace_tender_list", args=(workspace_b.pk,))
    )
    assert private_b.title.encode() in own_workspace_listing.content


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("filename", "content", "message"),
    [
        ("notice.pdf", b"not a PDF", b"valid PDF"),
        ("notice.txt", b"%PDF-1.4", b"valid PDF"),
        ("notice.pdf", b"%PDF-" + (b"x" * (10 * 1024 * 1024)), b"10 MB"),
    ],
)
def test_upload_rejects_invalid_or_oversized_pdf_files(client, filename, content, message):
    username = f"invalid-{filename.replace('.', '-')}-{len(content)}-{content[:4].hex()}"
    owner = make_user(username)
    workspace = make_workspace(owner, "Invalid upload workspace")
    client.force_login(owner)

    response = client.post(
        reverse("workspace_tender_upload", args=(workspace.pk,)),
        {
            "title": "Invalid tender",
            "submission_deadline": "2030-04-20T16:30",
            "file": pdf_upload(filename, content),
        },
    )

    assert response.status_code == 400
    assert message.lower() in response.content.lower()
    assert not Tender.objects.filter(organization=workspace).exists()


@pytest.mark.django_db
def test_delete_permanently_removes_upload_when_no_bid_exists(client):
    owner = make_user("delete-private-tender")
    workspace = make_workspace(owner, "Delete workspace")
    tender, document = make_private_tender(workspace, owner, "DELETE-NO-BID")
    stored_name = document.file.name
    assert document.file.storage.exists(stored_name)

    client.force_login(owner)
    response = client.post(
        reverse("workspace_tender_remove", args=(workspace.pk, tender.pk))
    )

    assert response.status_code == 302
    assert not Tender.objects.filter(pk=tender.pk).exists()
    assert not document.file.storage.exists(stored_name)


@pytest.mark.django_db
def test_delete_archives_and_removes_pdf_but_preserves_existing_bid_history(client):
    owner = make_user("archive-private-tender")
    workspace = make_workspace(owner, "Archive workspace")
    tender, document = make_private_tender(workspace, owner, "ARCHIVE-WITH-BID")
    stored_name = document.file.name
    bid = Bid.objects.create(
        organization=workspace,
        tender=tender,
        created_by=owner,
    )
    activity = BidActivity.objects.create(
        bid=bid,
        actor=owner,
        event_type=BidActivity.EventType.BID_CREATED,
        summary="Created the bid workspace.",
    )

    client.force_login(owner)
    response = client.post(
        reverse("workspace_tender_remove", args=(workspace.pk, tender.pk))
    )

    assert response.status_code == 302
    tender.refresh_from_db()
    assert tender.archived_at is not None
    assert not tender.documents.exists()
    assert not document.file.storage.exists(stored_name)
    assert Bid.objects.filter(pk=bid.pk).exists()
    assert BidActivity.objects.filter(pk=activity.pk).exists()

    listing = client.get(reverse("workspace_tender_list", args=(workspace.pk,)))
    visible_tender_ids = set(
        listing.context["page_obj"].object_list.values_list("pk", flat=True)
    )
    assert tender.pk not in visible_tender_ids
    assert client.get(
        reverse("workspace_tender_detail", args=(workspace.pk, tender.pk))
    ).status_code == 404
    bid_page = client.get(
        reverse("workspace_bid_detail", args=(workspace.pk, bid.pk))
    )
    assert bid_page.status_code == 200
    assert b"original private tender pdf was removed" in bid_page.content.lower()


@pytest.mark.django_db
def test_bid_model_rejects_a_tender_owned_by_another_workspace():
    owner_a = make_user("bid-scope-owner-a")
    owner_b = make_user("bid-scope-owner-b")
    workspace_a = make_workspace(owner_a, "Bid workspace A")
    workspace_b = make_workspace(owner_b, "Bid workspace B")
    private_tender, _ = make_private_tender(workspace_a, owner_a, "BID-SCOPE-PRIVATE")

    bid = Bid(
        organization=workspace_b,
        tender=private_tender,
        created_by=owner_b,
    )
    with pytest.raises(ValidationError) as error:
        bid.full_clean()
    assert "tender" in error.value.message_dict

    with pytest.raises(ValidationError):
        bid.save()


@pytest.mark.django_db
def test_dashboard_only_shows_shared_tenders_not_workspace_uploads(client):
    owner = make_user("dashboard-private-owner")
    workspace = make_workspace(owner, "Dashboard workspace")
    private_tender, _ = make_private_tender(workspace, owner, "DASHBOARD-PRIVATE")
    shared = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="DASHBOARD-SHARED",
        title="Shared dashboard tender",
        source_url="https://example.com/dashboard-shared",
        submission_deadline=timezone.now() + timedelta(days=10),
    )

    client.force_login(owner)
    response = client.get(reverse("dashboard"))

    assert response.status_code == 200
    assert shared.title.encode() in response.content
    assert private_tender.title.encode() not in response.content


@pytest.mark.django_db
def test_tender_and_document_admin_querysets_are_workspace_scoped():
    owner_a = make_user("admin-private-owner-a")
    owner_b = make_user("admin-private-owner-b")
    staff_member = make_user("admin-private-member")
    workspace_a = make_workspace(owner_a, "Admin workspace A")
    workspace_b = make_workspace(owner_b, "Admin workspace B")
    add_member(workspace_a, staff_member)
    private_a, doc_a = make_private_tender(workspace_a, owner_a, "ADMIN-PRIVATE-A")
    private_b, _doc_b = make_private_tender(workspace_b, owner_b, "ADMIN-PRIVATE-B")
    shared = Tender.objects.create(
        source=Tender.Source.CPPP,
        source_reference="ADMIN-SHARED",
        title="Public tender",
        source_url="https://example.com/public",
    )

    staff_member.is_staff = True
    request = RequestFactory().get("/admin/")
    request.user = staff_member
    tender_admin = TenderAdmin(Tender, admin.site)
    document_admin = TenderDocumentAdmin(TenderDocument, admin.site)

    visible_ids = set(tender_admin.get_queryset(request).values_list("pk", flat=True))
    visible_document_ids = set(
        document_admin.get_queryset(request).values_list("pk", flat=True)
    )
    assert private_a.pk in visible_ids
    assert shared.pk in visible_ids
    assert private_b.pk not in visible_ids
    assert doc_a.pk in visible_document_ids
    assert tender_admin.has_view_permission(request)
    assert document_admin.has_view_permission(request)
    assert tender_admin.has_view_permission(request, private_a)
    assert not tender_admin.has_view_permission(request, private_b)
    assert not tender_admin.has_delete_permission(request, private_a)


@pytest.mark.django_db
def test_private_tender_database_constraint_requires_workspace_owner():
    owner = make_user("db-constraint-private")
    make_workspace(owner, "Constraint workspace")
    with pytest.raises(IntegrityError), transaction.atomic():
        Tender.objects.create(
            source=Tender.Source.WORKSPACE_UPLOAD,
            source_reference="PRIVATE-WITHOUT-ORG",
            title="Invalid private tender",
            submission_deadline=timezone.now() + timedelta(days=1),
            source_url="",
        )
    assert not Tender.objects.filter(source_reference="PRIVATE-WITHOUT-ORG").exists()
