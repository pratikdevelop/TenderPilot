from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.compliance.forms import ComplianceItemUpdateForm
from apps.compliance.models import ComplianceItem
from apps.organizations.access import (
    BID_WRITE_ROLES,
    DOCUMENT_WRITE_ROLES,
    WORKSPACE_ADMIN_ROLES,
    WORKSPACE_VIEW_ROLES,
    filter_by_user_workspaces,
    organizations_for_user,
    role_for_user,
    user_has_workspace_role,
)
from apps.organizations.forms import CompanyDocumentUploadForm
from apps.tenders.models import Tender

from .forms import BidUpdateForm
from .models import Bid


def _workspace(user, workspace_id):
    return get_object_or_404(
        organizations_for_user(user, WORKSPACE_VIEW_ROLES).select_related("owner"),
        pk=workspace_id,
    )


def _bid_for_workspace(user, workspace, bid_id):
    return get_object_or_404(
        filter_by_user_workspaces(
            Bid.objects.select_related("tender", "created_by"),
            user,
            roles=WORKSPACE_VIEW_ROLES,
        ).filter(organization=workspace),
        pk=bid_id,
    )


def _ensure_compliance_items(bid):
    """Materialize one checklist item for every extracted requirement on this tender."""
    for requirement in bid.tender.requirements.all():
        ComplianceItem.objects.get_or_create(
            bid=bid,
            requirement=requirement,
        )


def _bid_detail_context(
    request,
    workspace,
    bid,
    bid_form=None,
    compliance_item_form=None,
    compliance_item_id=None,
    document_upload_form=None,
):
    _ensure_compliance_items(bid)
    can_edit = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    can_verify = user_has_workspace_role(
        request.user, workspace, WORKSPACE_ADMIN_ROLES
    )
    can_upload_documents = user_has_workspace_role(
        request.user, workspace, DOCUMENT_WRITE_ROLES
    )

    compliance_items = list(
        bid.compliance_items.select_related(
            "requirement", "evidence_document", "verified_by"
        )
    )
    for item in compliance_items:
        if compliance_item_id == item.pk and compliance_item_form is not None:
            item.update_form = compliance_item_form
        else:
            item.update_form = ComplianceItemUpdateForm(
                instance=item,
                organization=workspace,
            )

    total = len(compliance_items)
    satisfied = sum(
        item.status == ComplianceItem.Status.SATISFIED
        for item in compliance_items
    )
    verified = sum(item.human_verified for item in compliance_items)
    documents = list(
        workspace.documents.select_related("verified_by").order_by("-created_at")[:12]
    )

    return {
        "workspace": workspace,
        "organization": workspace,
        "role": role_for_user(request.user, workspace),
        "active_nav": "bids",
        "bid": bid,
        "form": bid_form or BidUpdateForm(instance=bid),
        "can_edit": can_edit,
        "can_verify": can_verify,
        "can_upload_documents": can_upload_documents,
        "requirements": bid.tender.requirements.all(),
        "compliance_items": compliance_items,
        "compliance_total": total,
        "compliance_satisfied": satisfied,
        "compliance_verified": verified,
        "compliance_pending": total - verified,
        "compliance_percent": round((satisfied / total) * 100) if total else 0,
        "company_documents": documents,
        "document_upload_form": document_upload_form or CompanyDocumentUploadForm(),
    }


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
    bid = _bid_for_workspace(request.user, workspace, bid_id)
    can_edit = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    can_upload_documents = user_has_workspace_role(
        request.user, workspace, DOCUMENT_WRITE_ROLES
    )

    if request.method == "POST":
        form_kind = request.POST.get("form_kind", "bid")

        if form_kind == "compliance":
            if not can_edit:
                raise PermissionDenied
            item = get_object_or_404(
                bid.compliance_items.all(),
                pk=request.POST.get("compliance_item_id"),
            )
            item_form = ComplianceItemUpdateForm(
                request.POST,
                instance=item,
                organization=workspace,
            )
            if item_form.is_valid():
                item = item_form.save(commit=False)
                # Any edit invalidates an earlier review; an admin must verify it again.
                item.human_verified = False
                item.verified_by = None
                item.verified_at = None
                item.save()
                messages.success(request, "Requirement progress and evidence were updated.")
                return redirect(
                    "workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk
                )
            return render(
                request,
                "bids/detail.html",
                _bid_detail_context(
                    request,
                    workspace,
                    bid,
                    compliance_item_form=item_form,
                    compliance_item_id=item.pk,
                ),
                status=400,
            )

        if form_kind == "document_upload":
            if not can_upload_documents:
                raise PermissionDenied
            upload_form = CompanyDocumentUploadForm(request.POST, request.FILES)
            if upload_form.is_valid():
                document = upload_form.save(commit=False)
                document.organization = workspace
                document.original_filename = upload_form.cleaned_data["file"].name
                document.save()
                messages.success(
                    request,
                    "Company evidence was added to this workspace's document library.",
                )
                return redirect(
                    "workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk
                )
            return render(
                request,
                "bids/detail.html",
                _bid_detail_context(
                    request,
                    workspace,
                    bid,
                    document_upload_form=upload_form,
                ),
                status=400,
            )

        if not can_edit:
            raise PermissionDenied
        form = BidUpdateForm(request.POST, instance=bid)
        if form.is_valid():
            form.save()
            messages.success(request, "Bid workspace updated.")
            return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
        return render(
            request,
            "bids/detail.html",
            _bid_detail_context(request, workspace, bid, bid_form=form),
            status=400,
        )

    return render(
        request,
        "bids/detail.html",
        _bid_detail_context(request, workspace, bid),
    )


@login_required(login_url="auth_login")
@require_POST
def verify_compliance_item(request, pk, bid_id, item_id):
    workspace = _workspace(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES):
        raise PermissionDenied

    bid = _bid_for_workspace(request.user, workspace, bid_id)
    item = get_object_or_404(bid.compliance_items.all(), pk=item_id)

    if item.human_verified:
        item.human_verified = False
        item.verified_by = None
        item.verified_at = None
        messages.success(request, "Human verification was removed; the item is open for review.")
    elif item.status in (ComplianceItem.Status.SATISFIED, ComplianceItem.Status.NOT_MET):
        item.human_verified = True
        item.verified_by = request.user
        item.verified_at = timezone.now()
        messages.success(request, "Requirement marked as human verified.")
    else:
        messages.error(
            request,
            "Set the requirement to Satisfied or Not met before verifying the review.",
        )
    item.save()
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)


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

    _ensure_compliance_items(bid)
    if created:
        messages.success(request, "Your bid workspace is ready. Add a decision and internal reference to get started.")
    else:
        messages.info(request, "A bid workspace for this tender already exists.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
