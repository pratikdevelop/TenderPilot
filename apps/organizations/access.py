from django.db.models import Q

from .models import Organization, OrganizationMembership


WORKSPACE_VIEW_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.ADMIN,
    OrganizationMembership.Role.MEMBER,
    OrganizationMembership.Role.VIEWER,
)
WORKSPACE_ADMIN_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.ADMIN,
)
BID_WRITE_ROLES = (
    OrganizationMembership.Role.OWNER,
    OrganizationMembership.Role.ADMIN,
    OrganizationMembership.Role.MEMBER,
)
DOCUMENT_WRITE_ROLES = WORKSPACE_ADMIN_ROLES


def organizations_for_user(user, roles=None):
    """Return only the organizations a user is allowed to access.

    Superusers are treated as platform operators in Django admin. Normal users
    must be the organization owner or have an OrganizationMembership row.
    When *roles* is supplied, the result is further restricted to those roles.
    """
    queryset = Organization.objects.all()
    if not getattr(user, "is_authenticated", False):
        return queryset.none()
    if user.is_superuser:
        return queryset
    if roles is None:
        return queryset.filter(
            Q(owner_id=user.pk) | Q(memberships__user_id=user.pk)
        ).distinct()

    allowed_roles = set(roles)
    if not allowed_roles:
        return queryset.none()

    conditions = []
    if OrganizationMembership.Role.OWNER in allowed_roles:
        conditions.append(Q(owner_id=user.pk))

    membership_roles = allowed_roles - {OrganizationMembership.Role.OWNER}
    if membership_roles:
        conditions.append(
            Q(
                memberships__user_id=user.pk,
                memberships__role__in=membership_roles,
            )
        )

    if not conditions:
        return queryset.none()

    combined = conditions[0]
    for condition in conditions[1:]:
        combined |= condition
    return queryset.filter(combined).distinct()


def role_for_user(user, organization):
    """Return the user's effective role in an organization, or None."""
    if not getattr(user, "is_authenticated", False) or organization is None:
        return None
    if organization.owner_id == user.pk:
        return OrganizationMembership.Role.OWNER
    return (
        OrganizationMembership.objects.filter(
            organization=organization,
            user=user,
        )
        .values_list("role", flat=True)
        .first()
    )


def user_has_workspace_role(user, organization, roles):
    """Check a role against one organization; superusers are platform operators."""
    if not getattr(user, "is_authenticated", False) or organization is None:
        return False
    if user.is_superuser:
        return True
    return role_for_user(user, organization) in tuple(roles)


def filter_by_user_workspaces(queryset, user, organization_lookup="organization", roles=None):
    """Scope a model queryset by a direct or nested organization relation.

    Examples:
        filter_by_user_workspaces(Bid.objects.all(), request.user)
        filter_by_user_workspaces(
            ComplianceItem.objects.all(), request.user, "bid__organization"
        )
    """
    lookup = "{}__in".format(organization_lookup)
    return queryset.filter(**{lookup: organizations_for_user(user, roles=roles)})
