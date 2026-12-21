import hashlib
import secrets
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .forms import OrganizationForm, OrganizationInvitationForm
from .models import (
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
)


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


def _workspace_list_context(request, form=None):
    organizations = list(_visible_organizations(request.user))
    for organization in organizations:
        organization.current_role = _role_for(organization, request.user)
    return {
        "organizations": organizations,
        "form": form or OrganizationForm(),
    }


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def workspace_list(request):
    if request.method == "POST":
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
    context = {
        "organization": organization,
        "role": role,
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
    OrganizationInvitation.objects.create(
        organization=organization,
        email=email,
        role=invited_role,
        token_hash=_token_hash(token),
        invited_by=request.user,
        expires_at=timezone.now() + INVITATION_LIFETIME,
    )
    invite_path = reverse("accept_workspace_invitation", kwargs={"token": token})
    request.session["workspace_invitation_url"] = request.build_absolute_uri(invite_path)
    request.session["workspace_invitation_organization_id"] = organization.pk
    messages.success(
        request,
        "Invitation created. Share the one-time link with the invited person.",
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
    can_accept = not is_expired and not is_used and email_matches

    if request.method == "POST":
        if is_expired:
            messages.error(request, "This invitation has expired. Ask a workspace admin for a new one.")
            return redirect("workspace_list")
        if is_used:
            messages.info(request, "This invitation has already been used.")
            return redirect("workspace_detail", pk=invitation.organization_id)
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
                },
                status=403,
            )

        with transaction.atomic():
            invitation = OrganizationInvitation.objects.select_for_update().get(
                pk=invitation.pk
            )
            if invitation.accepted_at is not None or invitation.expires_at <= timezone.now():
                messages.error(request, "This invitation is no longer available.")
                return redirect("workspace_list")

            default_role = (
                OrganizationMembership.Role.OWNER
                if invitation.organization.owner_id == request.user.pk
                else invitation.role
            )
            OrganizationMembership.objects.get_or_create(
                organization=invitation.organization,
                user=request.user,
                defaults={
                    "role": default_role,
                    "invited_by": invitation.invited_by,
                },
            )
            invitation.accepted_at = timezone.now()
            invitation.accepted_by = request.user
            invitation.save(update_fields=("accepted_at", "accepted_by"))

        messages.success(request, "You now have access to the workspace.")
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
        },
        status=410 if is_expired or is_used else 200,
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
