import hashlib
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .forms import (
    CompanyDocumentUploadForm,
    OrganizationForm,
    OrganizationInvitationForm,
)
from .models import (
    CompanyDocument,
    Organization,
    OrganizationActivity,
    OrganizationInvitation,
    OrganizationMembership,
)

logger = logging.getLogger(__name__)

INVITATION_LIFETIME = timedelta(days=7)


def _token_hash(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _normalized_email(value):
    return (value or "").strip().casefold()


def _visible_organizations(user):
    return (
        Organization.objects.filter(
            Q(owner=user) | Q(memberships__user=user)
        )
        .select_related("owner")
        .distinct()
    )


def _role_for(organization, user):
    if organization.owner_id == user.pk:
        return OrganizationMembership.Role.OWNER
    membership = OrganizationMembership.objects.filter(
        organization=organization, user=user
    ).only("role").first()
    return membership.role if membership else None


def _can_manage(role):
    return role in {
        OrganizationMembership.Role.OWNER,
        OrganizationMembership.Role.ADMIN,
    }


def _can_create_workspace(user):
    """In the invite-only pilot, only configured bootstrap owners create workspaces."""
    if not settings.SUPABASE_REQUIRE_PILOT_INVITATION:
        return True
    approved_emails = {
        _normalized_email(email)
        for email in settings.SUPABASE_PILOT_OWNER_EMAILS
    }
    return _normalized_email(user.email) in approved_emails


def _record_workspace_activity(organization, actor, event_type, summary, details=None):
    return OrganizationActivity.objects.create(
        organization=organization,
        actor=actor,
        event_type=event_type,
        summary=summary[:300],
        details=details or {},
    )


def _workspace_list_context(request, form=None):
    organizations = list(_visible_organizations(request.user))
    for organization in organizations:
        organization.current_role = _role_for(organization, request.user)
    return {
        "organizations": organizations,
        "form": form or OrganizationForm(),
        "can_create_workspace": _can_create_workspace(request.user),
        "active_nav": "workspaces",
    }


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def workspace_list(request):
    if request.method == "POST":
        if not _can_create_workspace(request.user):
            messages.error(
                request,
                "Workspace creation is limited to designated pilot owners. "
                "Use the secure invitation link sent to your work email to join a workspace.",
            )
            return render(
                request,
                "organizations/list.html",
                _workspace_list_context(request),
                status=403,
            )
        form = OrganizationForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                organization = form.save(commit=False)
                organization.owner = request.user
                organization.save()
                OrganizationMembership.objects.create(
                    organization=organization,
                    user=request.user,
                    role=OrganizationMembership.Role.OWNER,
                )
            messages.success(request, "Your workspace has been created.")
            return redirect("workspace_detail", pk=organization.pk)
        return render(
            request,
            "organizations/list.html",
            _workspace_list_context(request, form),
        )

    return render(
        request,
        "organizations/list.html",
        _workspace_list_context(request),
    )


@login_required(login_url="auth_login")
def workspace_detail(request, pk):
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    role = _role_for(organization, request.user)
    if role is None:
        raise Http404

    can_manage = _can_manage(role)
    invitation_form = (
        OrganizationInvitationForm(allow_admin=role == OrganizationMembership.Role.OWNER)
        if can_manage
        else None
    )
    invitation_url = None
    if request.session.get("workspace_invitation_organization_id") == organization.pk:
        invitation_url = request.session.pop("workspace_invitation_url", None)
        request.session.pop("workspace_invitation_organization_id", None)

    joined_success = (
        request.session.get("workspace_joined_organization_id") == organization.pk
    )
    if joined_success:
        request.session.pop("workspace_joined_organization_id", None)

    context = {
        "organization": organization,
        "workspace": organization,
        "role": role,
        "active_nav": "workspace",
        "bid_count": organization.bids.count(),
        "active_bid_count": organization.bids.filter(
            status__in=("draft", "in_progress", "internal_review", "approved")
        ).count(),
        "member_count": organization.memberships.count(),
        "pending_invitation_count": organization.invitations.filter(
            accepted_at__isnull=True, expires_at__gt=timezone.now()
        ).count(),
        "can_manage": can_manage,
        "memberships": organization.memberships.select_related("user", "invited_by"),
        "invitations": (
            organization.invitations.filter(
                accepted_at__isnull=True, expires_at__gt=timezone.now()
            ).select_related("invited_by")
            if can_manage
            else ()
        ),
        "invitation_form": invitation_form,
        "invitation_url": invitation_url,
        "joined_success": joined_success,
    }
    return render(request, "organizations/detail.html", context)


@login_required(login_url="auth_login")
@require_POST
def invite_member(request, pk):
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    role = _role_for(organization, request.user)
    if not _can_manage(role):
        raise PermissionDenied

    form = OrganizationInvitationForm(
        request.POST,
        allow_admin=role == OrganizationMembership.Role.OWNER,
    )
    if not form.is_valid():
        messages.error(request, "Enter a valid email address and workspace role.")
        return redirect("workspace_detail", pk=organization.pk)

    email = form.cleaned_data["email"]
    invited_role = form.cleaned_data["role"]

    if email == _normalized_email(request.user.email):
        messages.error(request, "You already have access to this workspace.")
        return redirect("workspace_detail", pk=organization.pk)

    existing_member = OrganizationMembership.objects.filter(
        organization=organization, user__email__iexact=email
    ).exists()
    if existing_member:
        messages.error(request, "That email address is already a workspace member.")
        return redirect("workspace_detail", pk=organization.pk)

    active_invitation = OrganizationInvitation.objects.filter(
        organization=organization,
        email__iexact=email,
        accepted_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()
    if active_invitation:
        messages.error(request, "There is already an active invitation for that email.")
        return redirect("workspace_detail", pk=organization.pk)

    token = secrets.token_urlsafe(32)
    invitation = OrganizationInvitation.objects.create(
        organization=organization,
        email=email,
        role=invited_role,
        token_hash=_token_hash(token),
        invited_by=request.user,
        expires_at=timezone.now() + INVITATION_LIFETIME,
    )
    invite_path = reverse("accept_workspace_invitation", kwargs={"token": token})
    invitation_url = request.build_absolute_uri(invite_path)
    request.session["workspace_invitation_url"] = invitation_url
    request.session["workspace_invitation_organization_id"] = organization.pk

    email_backend = settings.EMAIL_BACKEND
    email_ready = bool(settings.EMAIL_HOST and settings.DEFAULT_FROM_EMAIL) or (
        email_backend.endswith(
            (
                "django.core.mail.backends.console.EmailBackend",
                "django.core.mail.backends.locmem.EmailBackend",
            )
        )
    )
    if not email_ready:
        messages.warning(
            request,
            "The invitation was saved, but email is not configured. "
            "Set the SMTP settings in .env, then copy and share the invitation link below.",
        )
    else:
        inviter_name = (
            request.user.get_full_name()
            or request.user.email
            or request.user.get_username()
        )
        subject = f"You're invited to join {organization.name} on TenderPilot"
        body = render_to_string(
            "organizations/invitation_email.txt",
            {
                "organization": organization,
                "invitation": invitation,
                "inviter_name": inviter_name,
                "invitation_url": invitation_url,
            },
        )
        try:
            sent_count = send_mail(
                subject,
                body,
                settings.DEFAULT_FROM_EMAIL,
                [email],
                fail_silently=False,
            )
        except Exception:
            logger.exception(
                "Could not send workspace invitation %s for organization %s",
                invitation.pk,
                organization.pk,
            )
            sent_count = 0

        if sent_count == 1:
            messages.success(
                request,
                f"Invitation email sent to {email}. You can also copy the link below.",
            )
        else:
            messages.warning(
                request,
                "The invitation was saved, but the email could not be sent. "
                "Check your SMTP settings and share the link below manually.",
            )

    return redirect("workspace_detail", pk=organization.pk)


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def accept_invitation(request, token):
    if len(token) > 128:
        raise Http404
    invitation = get_object_or_404(
        OrganizationInvitation.objects.select_related("organization", "invited_by"),
        token_hash=_token_hash(token),
    )
    now = timezone.now()
    is_expired = invitation.expires_at <= now
    is_used = invitation.accepted_at is not None
    email_matches = (
        _normalized_email(request.user.email) == _normalized_email(invitation.email)
    )
    already_joined = (
        is_used and invitation.accepted_by_id == request.user.pk and email_matches
    )
    can_accept = not is_expired and not is_used and email_matches

    if request.method == "POST":
        if is_expired:
            messages.error(
                request,
                "This invitation has expired. Ask a workspace admin for a new one.",
            )
            return redirect("workspace_list")
        if is_used:
            if already_joined:
                request.session["workspace_joined_organization_id"] = (
                    invitation.organization_id
                )
                messages.success(request, "You have already joined this workspace.")
                return redirect("workspace_detail", pk=invitation.organization_id)
            messages.info(request, "This invitation has already been used.")
            return redirect("workspace_list")
        if not email_matches:
            messages.error(
                request,
                "Sign in with the email address that received this invitation.",
            )
            return render(
                request,
                "organizations/accept_invite.html",
                {
                    "invitation": invitation,
                    "email_matches": False,
                    "is_expired": False,
                    "is_used": False,
                    "already_joined": False,
                },
                status=403,
            )

        joined_now = False
        expired_during_submit = False
        already_accepted_by_user = False
        with transaction.atomic():
            locked_invitation = OrganizationInvitation.objects.select_for_update().get(
                pk=invitation.pk
            )
            if locked_invitation.accepted_at is not None:
                already_accepted_by_user = (
                    locked_invitation.accepted_by_id == request.user.pk
                )
            elif locked_invitation.expires_at <= timezone.now():
                expired_during_submit = True
            else:
                default_role = (
                    OrganizationMembership.Role.OWNER
                    if invitation.organization.owner_id == request.user.pk
                    else locked_invitation.role
                )
                OrganizationMembership.objects.get_or_create(
                    organization=invitation.organization,
                    user=request.user,
                    defaults={
                        "role": default_role,
                        "invited_by": locked_invitation.invited_by,
                    },
                )
                locked_invitation.accepted_at = timezone.now()
                locked_invitation.accepted_by = request.user
                locked_invitation.save(
                    update_fields=("accepted_at", "accepted_by")
                )
                joined_now = True

        if expired_during_submit:
            messages.error(
                request,
                "This invitation has expired. Ask a workspace admin for a new one.",
            )
            return redirect("workspace_list")
        if not joined_now and not already_accepted_by_user:
            messages.info(request, "This invitation has already been used.")
            return redirect("workspace_list")

        request.session["workspace_joined_organization_id"] = invitation.organization_id
        messages.success(
            request,
            "You're now a member of this workspace."
            if joined_now
            else "You have already joined this workspace.",
        )
        return redirect("workspace_detail", pk=invitation.organization_id)

    return render(
        request,
        "organizations/accept_invite.html",
        {
            "invitation": invitation,
            "email_matches": email_matches,
            "is_expired": is_expired,
            "is_used": is_used,
            "can_accept": can_accept,
            "already_joined": already_joined,
        },
        status=410 if is_expired or (is_used and not already_joined) else 200,
    )


@login_required(login_url="auth_login")
@require_POST
def change_member_role(request, pk, membership_id):
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    actor_role = _role_for(organization, request.user)
    if not _can_manage(actor_role):
        raise PermissionDenied

    membership = get_object_or_404(
        organization.memberships.select_related("user"), pk=membership_id
    )
    new_role = request.POST.get("role", "")
    allowed_roles = {
        OrganizationMembership.Role.MEMBER,
        OrganizationMembership.Role.VIEWER,
    }
    if actor_role == OrganizationMembership.Role.OWNER:
        allowed_roles.add(OrganizationMembership.Role.ADMIN)

    if membership.role == OrganizationMembership.Role.OWNER:
        messages.error(request, "The workspace owner role cannot be changed.")
    elif membership.user_id == request.user.pk:
        messages.error(request, "You cannot change your own workspace role.")
    elif actor_role != OrganizationMembership.Role.OWNER and membership.role == OrganizationMembership.Role.ADMIN:
        messages.error(request, "Only the workspace owner can manage an admin.")
    elif new_role not in allowed_roles:
        messages.error(request, "That role change is not permitted.")
    else:
        membership.role = new_role
        membership.save(update_fields=("role",))
        messages.success(request, "Workspace member role updated.")

    return redirect("workspace_detail", pk=organization.pk)


@login_required(login_url="auth_login")
@require_POST
def remove_member(request, pk, membership_id):
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    actor_role = _role_for(organization, request.user)
    if not _can_manage(actor_role):
        raise PermissionDenied

    membership = get_object_or_404(organization.memberships, pk=membership_id)
    if membership.role == OrganizationMembership.Role.OWNER:
        messages.error(request, "The workspace owner cannot be removed.")
    elif membership.user_id == request.user.pk:
        messages.error(request, "You cannot remove yourself from this workspace.")
    elif actor_role != OrganizationMembership.Role.OWNER and membership.role == OrganizationMembership.Role.ADMIN:
        messages.error(request, "Only the workspace owner can remove an admin.")
    else:
        membership.delete()
        messages.success(request, "Workspace member removed.")

    return redirect("workspace_detail", pk=organization.pk)


@login_required(login_url="auth_login")
@require_POST
def cancel_invitation(request, pk, invitation_id):
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    actor_role = _role_for(organization, request.user)
    if not _can_manage(actor_role):
        raise PermissionDenied

    invitation = get_object_or_404(organization.invitations, pk=invitation_id)
    if (
        actor_role != OrganizationMembership.Role.OWNER
        and invitation.role == OrganizationMembership.Role.ADMIN
    ):
        raise PermissionDenied

    invitation.delete()
    messages.success(request, "Invitation cancelled.")
    return redirect("workspace_detail", pk=organization.pk)



@login_required(login_url="auth_login")
@require_GET
def download_company_document(request, pk, document_id):
    """Stream a private company document after checking workspace membership."""
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    document = get_object_or_404(
        CompanyDocument.objects.filter(organization=organization),
        pk=document_id,
    )
    if not document.file:
        raise Http404

    try:
        file_handle = document.file.open("rb")
    except (OSError, ValueError) as exc:
        raise Http404 from exc

    stored_name = document.file.name.rsplit("/", 1)[-1]
    filename = document.original_filename or stored_name or "company-document"
    extension = stored_name.rsplit(".", 1)[-1].lower() if "." in stored_name else ""
    content_type = {
        "pdf": "application/pdf",
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
    }.get(extension, "application/octet-stream")
    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=filename,
        content_type=content_type,
    )
    response["Cache-Control"] = "private, no-store"
    return response


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def workspace_settings(request, pk):
    """Manage a company's profile and evidence without requiring an existing bid."""
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    role = _role_for(organization, request.user)
    if role is None and not request.user.is_superuser:
        raise Http404
    can_manage = _can_manage(role) or request.user.is_superuser

    profile_form = OrganizationForm(instance=organization)
    document_upload_form = CompanyDocumentUploadForm()
    if request.method == "POST":
        if not can_manage:
            raise PermissionDenied
        form_kind = request.POST.get("form_kind")
        if form_kind == "profile":
            profile_form = OrganizationForm(request.POST, instance=organization)
            if profile_form.is_valid():
                changed_fields = list(profile_form.changed_data)
                profile_form.save()
                if changed_fields:
                    _record_workspace_activity(
                        organization,
                        request.user,
                        OrganizationActivity.EventType.PROFILE_UPDATED,
                        "Updated the company profile.",
                        {"changed_fields": changed_fields},
                    )
                    messages.success(request, "Company profile updated.")
                else:
                    messages.info(request, "No company profile changes to save.")
                return redirect("workspace_settings", pk=organization.pk)
        elif form_kind == "document_upload":
            document_upload_form = CompanyDocumentUploadForm(request.POST, request.FILES)
            if document_upload_form.is_valid():
                document = document_upload_form.save(commit=False)
                document.organization = organization
                document.original_filename = document_upload_form.cleaned_data["file"].name
                document.save()
                _record_workspace_activity(
                    organization,
                    request.user,
                    OrganizationActivity.EventType.EVIDENCE_UPLOADED,
                    f"Uploaded {document.get_document_type_display()} to the company evidence library.",
                    {"document_id": document.pk, "document_type": document.document_type},
                )
                messages.success(request, "Company evidence added to the workspace library.")
                return redirect("workspace_settings", pk=organization.pk)

    documents = list(
        organization.documents.select_related("verified_by").order_by("-created_at")[:50]
    )
    today = timezone.localdate()
    for document in documents:
        document.is_expired = bool(document.expires_on and document.expires_on < today)

    activity_page_obj = Paginator(
        organization.activities.select_related("actor").all(), 10
    ).get_page(request.GET.get("activity_page"))
    return render(
        request,
        "organizations/settings.html",
        {
            "workspace": organization,
            "organization": organization,
            "role": role or "owner",
            "active_nav": "settings",
            "can_manage": can_manage,
            "profile_form": profile_form,
            "document_upload_form": document_upload_form,
            "company_documents": documents,
            "activity_page_obj": activity_page_obj,
        },
    )


@login_required(login_url="auth_login")
@require_POST
def verify_workspace_company_document(request, pk, document_id):
    """Verify or reopen company evidence from the workspace-level library."""
    organization = get_object_or_404(_visible_organizations(request.user), pk=pk)
    role = _role_for(organization, request.user)
    if not (_can_manage(role) or request.user.is_superuser):
        raise PermissionDenied
    document = get_object_or_404(
        CompanyDocument.objects.filter(organization=organization), pk=document_id
    )
    if document.is_verified:
        document.is_verified = False
        document.verified_by = None
        document.verified_at = None
        event_type = OrganizationActivity.EventType.EVIDENCE_REOPENED
        summary = f"Reopened verification for {document.get_document_type_display()} evidence."
        success_message = "Company evidence verification reopened."
    else:
        if not document.file:
            messages.error(request, "Upload a file before verifying this evidence.")
            return redirect("workspace_settings", pk=organization.pk)
        if document.expires_on and document.expires_on < timezone.localdate():
            messages.error(request, "Expired company evidence cannot be verified.")
            return redirect("workspace_settings", pk=organization.pk)
        document.is_verified = True
        document.verified_by = request.user
        document.verified_at = timezone.now()
        event_type = OrganizationActivity.EventType.EVIDENCE_VERIFIED
        summary = f"Verified {document.get_document_type_display()} company evidence."
        success_message = "Company evidence marked as workspace verified."
    document.save(update_fields=("is_verified", "verified_by", "verified_at", "updated_at"))
    _record_workspace_activity(
        organization,
        request.user,
        event_type,
        summary,
        {"document_id": document.pk, "document_type": document.document_type},
    )
    messages.success(request, success_message)
    return redirect("workspace_settings", pk=organization.pk)
