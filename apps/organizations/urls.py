from django.urls import path

from apps.bids import views as bid_views
from apps.tenders import views as tender_views

from . import views

urlpatterns = [
    path("", views.workspace_list, name="workspace_list"),
    path("<int:pk>/", views.workspace_detail, name="workspace_detail"),
    path("<int:pk>/settings/", views.workspace_settings, name="workspace_settings"),
    path("<int:pk>/documents/<int:document_id>/verify/", views.verify_workspace_company_document, name="workspace_verify_company_document"),
    path("<int:pk>/tenders/", tender_views.tender_list, name="workspace_tender_list"),
    path("<int:pk>/tenders/upload/", tender_views.upload_tender, name="workspace_tender_upload"),
    path("<int:pk>/tenders/<int:tender_id>/", tender_views.tender_detail, name="workspace_tender_detail"),
    path("<int:pk>/tenders/<int:tender_id>/remove/", tender_views.delete_workspace_tender, name="workspace_tender_remove"),
    path("<int:pk>/tenders/<int:tender_id>/ai-analyze/", tender_views.analyze_tender, name="workspace_tender_ai_analyze"),
    path("<int:pk>/tenders/<int:tender_id>/documents/<int:document_id>/download/", tender_views.download_tender_document, name="workspace_tender_document_download"),
    path("<int:pk>/tenders/<int:tender_id>/start-bid/", bid_views.start_bid, name="workspace_start_bid"),
    path("<int:pk>/bids/", bid_views.bid_list, name="workspace_bid_list"),
    path("<int:pk>/bids/<int:bid_id>/", bid_views.bid_detail, name="workspace_bid_detail"),
    path("<int:pk>/bids/<int:bid_id>/ai-requirements/import/", bid_views.import_ai_requirements, name="workspace_import_ai_requirements"),
    path("<int:pk>/bids/<int:bid_id>/documents/<int:document_id>/verify/", bid_views.verify_company_document, name="workspace_verify_company_document"),
    path(
        "<int:pk>/bids/<int:bid_id>/compliance/<int:item_id>/verify/",
        bid_views.verify_compliance_item,
        name="workspace_verify_compliance_item",
    ),
    path(
        "<int:pk>/bids/<int:bid_id>/compliance/<int:item_id>/assign/",
        bid_views.assign_compliance_reviewer,
        name="workspace_assign_compliance_reviewer",
    ),
    path("<int:pk>/documents/<int:document_id>/download/", views.download_company_document, name="workspace_document_download"),
    path("<int:pk>/invite/", views.invite_member, name="workspace_invite"),
    path("<int:pk>/members/<int:membership_id>/role/", views.change_member_role, name="workspace_change_member_role"),
    path("<int:pk>/members/<int:membership_id>/remove/", views.remove_member, name="workspace_remove_member"),
    path("<int:pk>/invitations/<int:invitation_id>/cancel/", views.cancel_invitation, name="workspace_cancel_invitation"),
    path("invitations/<str:token>/accept/", views.accept_invitation, name="accept_workspace_invitation"),
]
