from django.urls import path

from . import views


urlpatterns = [
    path("", views.workspace_list, name="workspace_list"),
    path("<int:pk>/", views.workspace_detail, name="workspace_detail"),
    path("<int:pk>/invite/", views.invite_member, name="workspace_invite"),
    path(
        "<int:pk>/members/<int:membership_id>/role/",
        views.change_member_role,
        name="workspace_change_member_role",
    ),
    path(
        "<int:pk>/members/<int:membership_id>/remove/",
        views.remove_member,
        name="workspace_remove_member",
    ),
    path(
        "<int:pk>/invitations/<int:invitation_id>/cancel/",
        views.cancel_invitation,
        name="workspace_cancel_invitation",
    ),
    path(
        "invitations/<str:token>/accept/",
        views.accept_invitation,
        name="accept_workspace_invitation",
    ),
]
