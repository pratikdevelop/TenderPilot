from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.organizations.access import (
    BID_WRITE_ROLES,
    WORKSPACE_VIEW_ROLES,
    filter_by_user_workspaces,
    organizations_for_user,
    role_for_user,
    user_has_workspace_role,
)
from apps.tenders.models import Tender

from .forms import BidUpdateForm
from .models import Bid


def _workspace(user, workspace_id):
    return get_object_or_404(
        organizations_for_user(user, WORKSPACE_VIEW_ROLES).select_related("owner"),
        pk=workspace_id,
    )


@login_required(login_url="auth_login")
@require_GET
def bid_list(request, pk):
    workspace = _workspace(request.user, pk)
    query = request.GET.get("q", "").strip()[:160]
    status = request.GET.get("status", "")
    decision = request.GET.get("decision", "")

    bids = Bid.objects.filter(organization=workspace).select_related(
        "tender", "created_by"
    )
    if query:
        bids = bids.filter(
            Q(tender__title__icontains=query)
            | Q(tender__source_reference__icontains=query)
            | Q(internal_reference__icontains=query)
        )
    valid_statuses = {value for value, _label in Bid.Status.choices}
    valid_decisions = {value for value, _label in Bid.Decision.choices}
    if status in valid_statuses:
        bids = bids.filter(status=status)
    else:
        status = ""
    if decision in valid_decisions:
        bids = bids.filter(decision=decision)
    else:
        decision = ""

    paginator = Paginator(bids, 12)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(
        request,
        "bids/list.html",
        {
            "workspace": workspace,
            "organization": workspace,
            "role": role_for_user(request.user, workspace),
            "active_nav": "bids",
            "page_obj": page_obj,
            "query": query,
            "status_filter": status,
            "decision_filter": decision,
            "status_choices": Bid.Status.choices,
            "decision_choices": Bid.Decision.choices,
            "total_bids": paginator.count,
            "can_edit": user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES),
        },
    )


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def bid_detail(request, pk, bid_id):
    workspace = _workspace(request.user, pk)
    bid = get_object_or_404(
        filter_by_user_workspaces(
            Bid.objects.select_related("tender", "created_by"),
            request.user,
            roles=WORKSPACE_VIEW_ROLES,
        ).filter(organization=workspace),
        pk=bid_id,
    )
    can_edit = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    if request.method == "POST" and not can_edit:
        raise PermissionDenied

    form = BidUpdateForm(request.POST or None, instance=bid)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Bid workspace updated.")
        return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)

    return render(
        request,
        "bids/detail.html",
        {
            "workspace": workspace,
            "organization": workspace,
            "role": role_for_user(request.user, workspace),
            "active_nav": "bids",
            "bid": bid,
            "form": form,
            "can_edit": can_edit,
            "requirements": bid.tender.requirements.all(),
            "compliance_items": bid.compliance_items.select_related("requirement").all(),
        },
        status=400 if request.method == "POST" and form.errors else 200,
    )


@login_required(login_url="auth_login")
@require_POST
def start_bid(request, pk, tender_id):
    workspace = _workspace(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES):
        raise PermissionDenied

    tender = get_object_or_404(Tender, pk=tender_id)
    now = timezone.now()
    if tender.status in (Tender.Status.CLOSED, Tender.Status.CANCELLED) or (
        tender.submission_deadline and tender.submission_deadline <= now
    ):
        messages.error(request, "This tender is closed or past its submission deadline.")
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)

    try:
        with transaction.atomic():
            bid, created = Bid.objects.get_or_create(
                organization=workspace,
                tender=tender,
                defaults={"created_by": request.user},
            )
    except IntegrityError:
        bid = get_object_or_404(Bid, organization=workspace, tender=tender)
        created = False

    if created:
        messages.success(request, "Your bid workspace is ready. Add a decision and internal reference to get started.")
    else:
        messages.info(request, "A bid workspace for this tender already exists.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
