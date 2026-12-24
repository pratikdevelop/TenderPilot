from .access import (
    WORKSPACE_ADMIN_ROLES,
    WORKSPACE_VIEW_ROLES,
    filter_by_user_workspaces,
    organizations_for_user,
    user_has_workspace_role,
)


class WorkspaceScopedAdminMixin:
    """Apply organization membership checks to an organization-owned admin model."""

    workspace_lookup = "organization"
    view_roles = WORKSPACE_VIEW_ROLES
    add_roles = ()
    change_roles = ()
    delete_roles = ()
    organization_fk_name = "organization"
    queryset_roles = None

    def _workspace_for_object(self, obj):
        if obj is None:
            return None
        if self.workspace_lookup == "__self__":
            return obj
        workspace = obj
        for part in self.workspace_lookup.split("__"):
            workspace = getattr(workspace, part, None)
            if workspace is None:
                return None
        return workspace

    @staticmethod
    def _is_staff(request):
        return request.user.is_active and request.user.is_staff

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if self.workspace_lookup == "__self__":
            return queryset.filter(
                pk__in=organizations_for_user(
                    request.user, roles=self.queryset_roles
                ).values("pk")
            )
        return filter_by_user_workspaces(
            queryset, request.user, self.workspace_lookup, roles=self.queryset_roles
        )

    def has_module_permission(self, request):
        return (
            self._is_staff(request)
            and organizations_for_user(request.user, self.view_roles).exists()
        )

    def has_view_permission(self, request, obj=None):
        if not self._is_staff(request):
            return False
        if obj is None:
            return organizations_for_user(request.user, self.view_roles).exists()
        return user_has_workspace_role(
            request.user, self._workspace_for_object(obj), self.view_roles
        )

    def has_add_permission(self, request):
        return (
            self._is_staff(request)
            and bool(self.add_roles)
            and organizations_for_user(request.user, self.add_roles).exists()
        )

    def has_change_permission(self, request, obj=None):
        if not self._is_staff(request) or not self.change_roles:
            return False
        if obj is None:
            return organizations_for_user(request.user, self.change_roles).exists()
        return user_has_workspace_role(
            request.user, self._workspace_for_object(obj), self.change_roles
        )

    def has_delete_permission(self, request, obj=None):
        if not self._is_staff(request) or not self.delete_roles:
            return False
        if obj is None:
            return organizations_for_user(request.user, self.delete_roles).exists()
        return user_has_workspace_role(
            request.user, self._workspace_for_object(obj), self.delete_roles
        )

    def formfield_for_foreignkey(self, db_field, request, **kwargs):
        if db_field.name == self.organization_fk_name:
            kwargs["queryset"] = organizations_for_user(
                request.user,
                self.add_roles or WORKSPACE_ADMIN_ROLES,
            )
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
