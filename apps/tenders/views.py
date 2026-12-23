from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_GET

from apps.bids.models import Bid
from apps.organizations.access import WORKSPACE_VIEW_ROLES, organizations_for_user, role_for_user
from apps.organizations.models import OrganizationMembership

from .models import Tender


def _workspace_for_request(user, workspace_id):
    return get_object_or_404(
        organizations_for_user(user, WORKSPACE_VIEW_ROLES).select_related("owner"),
        pk=workspace_id,
    )


def _workspace_role(user, workspace):
    return role_for_user(user, workspace)


@login_required(login_url="auth_login")
@require_GET
def tender_list(request, pk):
    workspace = _workspace_for_request(request.user, pk)
    query = request.GET.get("q", "").strip()[:160]
    source = request.GET.get("source", "")
    status = request.GET.get("status", "")
    deadline = request.GET.get("deadline", "")
    now = timezone.now()

    tenders = Tender.objects.all()
    if query:
        tenders = tenders.filter(
            Q(title__icontains=query)
            | Q(source_reference__icontains=query)
            | Q(authority__icontains=query)
            | Q(department__icontains=query)
            | Q(location__icontains=query)
        )
    valid_sources = {value for value, _label in Tender.Source.choices}
    valid_statuses = {value for value, _label in Tender.Status.choices}
    if source in valid_sources:
        tenders = tenders.filter(source=source)
    else:
        source = ""
    if status in valid_statuses:
        tenders = tenders.filter(status=status)
    else:
        status = ""
    if deadline == "closing_soon":
        tenders = tenders.filter(
            submission_deadline__gt=now,
            submission_deadline__lte=now + timedelta(days=14),
            status__in=(Tender.Status.DISCOVERED, Tender.Status.UNDER_REVIEW, Tender.Status.ACTIVE),
        )
    elif deadline == "open":
        tenders = tenders.filter(
            Q(submission_deadline__isnull=True) | Q(submission_deadline__gt=now),
            status__in=(Tender.Status.DISCOVERED, Tender.Status.UNDER_REVIEW, Tender.Status.ACTIVE),
        )
    else:
        deadline = ""

    tenders = tenders.order_by("submission_deadline", "-created_at")
    paginator = Paginator(tenders, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "workspace": workspace,
        "organization": workspace,
        "role": _workspace_role(request.user, workspace),
        "active_nav": "tenders",
        "page_obj": page_obj,
        "query": query,
        "source_filter": source,
        "status_filter": status,
        "deadline_filter": deadline,
        "source_choices": Tender.Source.choices,
        "status_choices": Tender.Status.choices,
        "total_tenders": paginator.count,
        "open_count": Tender.objects.filter(
            status__in=(Tender.Status.DISCOVERED, Tender.Status.UNDER_REVIEW, Tender.Status.ACTIVE)
        ).filter(
            Q(submission_deadline__isnull=True) | Q(submission_deadline__gt=now)
        ).count(),
    }
    return render(request, "tenders/list.html", context)


@login_required(login_url="auth_login")
@require_GET
def tender_detail(request, pk, tender_id):
    workspace = _workspace_for_request(request.user, pk)
    tender = get_object_or_404(
        Tender.objects.prefetch_related("documents", "requirements"),
        pk=tender_id,
    )
    existing_bid = Bid.objects.filter(
        organization=workspace, tender=tender
    ).first()
    role = _workspace_role(request.user, workspace)
    can_start_bid = (
        role in (
            OrganizationMembership.Role.OWNER,
            OrganizationMembership.Role.ADMIN,
            OrganizationMembership.Role.MEMBER,
        )
        or request.user.is_superuser
    )
    now = timezone.now()
    tender_is_open = (
        tender.status not in (Tender.Status.CLOSED, Tender.Status.CANCELLED)
        and (tender.submission_deadline is None or tender.submission_deadline > now)
    )
    return render(
        request,
        "tenders/detail.html",
        {
            "workspace": workspace,
            "organization": workspace,
            "role": role,
            "active_nav": "tenders",
            "tender": tender,
            "existing_bid": existing_bid,
            "can_start_bid": can_start_bid,
            "tender_is_open": tender_is_open,
            "requirements": tender.requirements.all(),
            "documents": tender.documents.all(),
        },
    )
