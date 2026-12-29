from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.compliance.forms import ComplianceAssignmentForm, ComplianceItemUpdateForm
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
from apps.organizations.models import CompanyDocument, OrganizationActivity
from apps.tenders.access import workspace_visible_tenders
from apps.tenders.ai import analysis_is_stale
from apps.tenders.models import Tender, TenderWorkspaceAnalysis, WorkspaceTenderRequirement

from .forms import BidUpdateForm
from .models import Bid, BidActivity


def _workspace(user, workspace_id):
    return get_object_or_404(
        organizations_for_user(user, WORKSPACE_VIEW_ROLES).select_related("owner"),
        pk=workspace_id,
    )


def _bid_for_workspace(user, workspace, bid_id):
    return get_object_or_404(
        filter_by_user_workspaces(
            Bid.objects.select_related("tender", "created_by"),
            user, roles=WORKSPACE_VIEW_ROLES,
        ).filter(organization=workspace).filter(
            Q(tender__organization__isnull=True) | Q(tender__organization=workspace)
        ),
        pk=bid_id,
    )


def _record_activity(bid, actor, event_type, summary, details=None):
    return BidActivity.objects.create(
        bid=bid, actor=actor, event_type=event_type,
        summary=summary[:300], details=details or {},
    )


def _user_label(user):
    if not user:
        return "Unassigned"
    return user.get_full_name() or getattr(user, "email", "") or user.get_username()


def _requirement_label(item):
    requirement = item.requirement_details
    reference = requirement.clause_reference
    return f"clause {reference}" if reference else "a tender requirement"


def _ensure_compliance_items(bid, actor=None):
    created = 0
    for requirement in bid.tender.requirements.all():
        _item, was_created = ComplianceItem.objects.get_or_create(
            bid=bid, requirement=requirement
        )
        created += int(was_created)
    current_analysis = TenderWorkspaceAnalysis.objects.filter(
        organization=bid.organization,
        tender=bid.tender,
    ).only(
        "pk",
        "source_fingerprint",
        "source_versions",
        "evidence_document_ids",
    ).first()
    workspace_requirements = WorkspaceTenderRequirement.objects.none()
    if current_analysis:
        selected_evidence = list(
            CompanyDocument.objects.filter(
                organization=bid.organization,
                pk__in=current_analysis.evidence_document_ids,
            ).select_related("verified_by")
        )
        if not analysis_is_stale(
            current_analysis, bid.tender, bid.organization, selected_evidence
        ):
            workspace_requirements = WorkspaceTenderRequirement.objects.filter(
                analysis=current_analysis,
                source_fingerprint=current_analysis.source_fingerprint,
            ).select_related("analysis")
    for requirement in workspace_requirements:
        _item, was_created = ComplianceItem.objects.get_or_create(
            bid=bid, workspace_requirement=requirement
        )
        created += int(was_created)
    if created:
        _record_activity(
            bid, actor, BidActivity.EventType.CHECKLIST_CREATED,
            f"Added {created} tender requirement{'s' if created != 1 else ''} to the compliance checklist.",
            {"created_count": created},
        )
    return created


def _bid_detail_context(
    request, workspace, bid, bid_form=None, compliance_item_form=None,
    compliance_item_id=None, assignment_form=None, assignment_item_id=None,
    document_upload_form=None,
):
    _ensure_compliance_items(bid, actor=request.user)
    can_edit = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    can_manage = user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES)
    can_upload_documents = user_has_workspace_role(request.user, workspace, DOCUMENT_WRITE_ROLES)

    compliance_items = list(bid.compliance_items.select_related(
        "requirement",
        "workspace_requirement__analysis",
        "evidence_document",
        "verified_by",
        "assigned_to",
        "assigned_by",
    ))
    for item in compliance_items:
        item.can_update = can_edit and (
            can_manage or item.assigned_to_id is None or item.assigned_to_id == request.user.pk
        )
        item.update_form = (
            compliance_item_form
            if compliance_item_id == item.pk and compliance_item_form is not None
            else ComplianceItemUpdateForm(instance=item, organization=workspace)
        )
        item.assignment_form = (
            assignment_form
            if assignment_item_id == item.pk and assignment_form is not None
            else ComplianceAssignmentForm(
                organization=workspace, initial={"assigned_to": item.assigned_to_id}
            )
        )

    total = len(compliance_items)
    satisfied = sum(item.status == ComplianceItem.Status.SATISFIED for item in compliance_items)
    verified = sum(item.human_verified for item in compliance_items)
    documents = list(workspace.documents.select_related("verified_by").order_by("-created_at")[:12])
    activity_page_obj = Paginator(
        bid.activities.select_related("actor").all(), 12
    ).get_page(request.GET.get("activity_page"))
    ai_analysis = TenderWorkspaceAnalysis.objects.filter(
        organization=workspace, tender=bid.tender
    ).first()
    selected_analysis_evidence = list(
        CompanyDocument.objects.filter(
            organization=workspace,
            pk__in=ai_analysis.evidence_document_ids,
        ).select_related("verified_by")
    ) if ai_analysis else []
    ai_analysis_stale = bool(
        ai_analysis and analysis_is_stale(
            ai_analysis, bid.tender, workspace, selected_analysis_evidence
        )
    )
    ai_analysis_requirements_count = (
        len(ai_analysis.result.get("requirements", []))
        if ai_analysis and isinstance(ai_analysis.result.get("requirements"), list)
        else 0
    )
    imported_ai_requirements_count = (
        WorkspaceTenderRequirement.objects.filter(
            analysis=ai_analysis,
            source_fingerprint=ai_analysis.source_fingerprint,
        ).count()
        if ai_analysis else 0
    )
    ai_requirements_to_import = max(
        0, ai_analysis_requirements_count - imported_ai_requirements_count
    )
    can_import_ai_requirements = bool(
        can_edit
        and ai_analysis
        and not ai_analysis_stale
        and ai_requirements_to_import
    )

    return {
        "workspace": workspace, "organization": workspace,
        "role": role_for_user(request.user, workspace), "active_nav": "bids",
        "bid": bid, "form": bid_form or BidUpdateForm(instance=bid),
        "can_edit": can_edit, "can_manage": can_manage,
        "can_assign_reviewers": can_manage,
        "can_upload_documents": can_upload_documents,
        "requirements": bid.tender.requirements.all(),
        "compliance_items": compliance_items,
        "compliance_total": total, "compliance_satisfied": satisfied,
        "compliance_verified": verified, "compliance_pending": total - verified,
        "compliance_percent": round((satisfied / total) * 100) if total else 0,
        "company_documents": documents,
        "document_upload_form": document_upload_form or CompanyDocumentUploadForm(),
        "activity_page_obj": activity_page_obj,
        "ai_analysis": ai_analysis,
        "ai_analysis_stale": ai_analysis_stale,
        "ai_analysis_requirements_count": ai_analysis_requirements_count,
        "ai_requirements_to_import": ai_requirements_to_import,
        "can_import_ai_requirements": can_import_ai_requirements,
    }


@login_required(login_url="auth_login")
@require_GET
def bid_list(request, pk):
    workspace = _workspace(request.user, pk)
    query = request.GET.get("q", "").strip()[:160]
    status = request.GET.get("status", "")
    decision = request.GET.get("decision", "")
    bids = Bid.objects.filter(organization=workspace).filter(
        Q(tender__organization__isnull=True) | Q(tender__organization=workspace)
    ).select_related("tender", "created_by")
    if query:
        bids = bids.filter(
            Q(tender__title__icontains=query)
            | Q(tender__source_reference__icontains=query)
            | Q(internal_reference__icontains=query)
        )
    if status in {value for value, _label in Bid.Status.choices}:
        bids = bids.filter(status=status)
    else:
        status = ""
    if decision in {value for value, _label in Bid.Decision.choices}:
        bids = bids.filter(decision=decision)
    else:
        decision = ""
    paginator = Paginator(bids, 12)
    page_obj = paginator.get_page(request.GET.get("page"))
    return render(request, "bids/list.html", {
        "workspace": workspace, "organization": workspace,
        "role": role_for_user(request.user, workspace), "active_nav": "bids",
        "page_obj": page_obj, "query": query,
        "status_filter": status, "decision_filter": decision,
        "status_choices": Bid.Status.choices, "decision_choices": Bid.Decision.choices,
        "total_bids": paginator.count,
        "can_edit": user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES),
    })


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def bid_detail(request, pk, bid_id):
    workspace = _workspace(request.user, pk)
    bid = _bid_for_workspace(request.user, workspace, bid_id)
    can_edit = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    can_manage = user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES)
    can_upload_documents = user_has_workspace_role(request.user, workspace, DOCUMENT_WRITE_ROLES)

    if request.method == "POST":
        form_kind = request.POST.get("form_kind", "bid")
        if form_kind == "compliance":
            if not can_edit:
                raise PermissionDenied
            item = get_object_or_404(
                bid.compliance_items.select_related("assigned_to", "requirement"),
                pk=request.POST.get("compliance_item_id"),
            )
            if not (can_manage or item.assigned_to_id is None or item.assigned_to_id == request.user.pk):
                raise PermissionDenied
            old_status, old_evidence_id = item.status, item.evidence_document_id
            item_form = ComplianceItemUpdateForm(request.POST, instance=item, organization=workspace)
            if item_form.is_valid():
                item = item_form.save(commit=False)
                changes = {}
                if old_status != item.status:
                    changes["status"] = {"from": old_status, "to": item.status}
                if old_evidence_id != item.evidence_document_id:
                    changes["evidence_document"] = {"from": old_evidence_id, "to": item.evidence_document_id}
                if changes:
                    item.human_verified = False
                    item.verified_by = None
                    item.verified_at = None
                    item.save()
                    fields = " and ".join(changes.keys()).replace("_", " ")
                    _record_activity(
                        bid, request.user, BidActivity.EventType.COMPLIANCE_UPDATED,
                        f"Updated {fields} for {_requirement_label(item)}.",
                        {"compliance_item_id": item.pk, "requirement_id": item.requirement_id, "changes": changes},
                    )
                    messages.success(request, "Requirement progress and evidence were updated.")
                else:
                    messages.info(request, "No requirement changes to save.")
                return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
            return render(request, "bids/detail.html", _bid_detail_context(
                request, workspace, bid, compliance_item_form=item_form, compliance_item_id=item.pk,
            ), status=400)

        if form_kind == "document_upload":
            if not can_upload_documents:
                raise PermissionDenied
            upload_form = CompanyDocumentUploadForm(request.POST, request.FILES)
            if upload_form.is_valid():
                document = upload_form.save(commit=False)
                document.organization = workspace
                document.original_filename = upload_form.cleaned_data["file"].name
                document.save()
                OrganizationActivity.objects.create(
                    organization=workspace,
                    actor=request.user,
                    event_type=OrganizationActivity.EventType.EVIDENCE_UPLOADED,
                    summary=f"Uploaded {document.get_document_type_display()} to the company evidence library.",
                    details={"document_id": document.pk, "document_type": document.document_type},
                )
                _record_activity(
                    bid, request.user, BidActivity.EventType.EVIDENCE_UPLOADED,
                    f"Uploaded {document.get_document_type_display()} to the company evidence library.",
                    {"document_id": document.pk, "document_type": document.document_type},
                )
                messages.success(request, "Company evidence was added to this workspace's document library.")
                return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
            return render(request, "bids/detail.html", _bid_detail_context(
                request, workspace, bid, document_upload_form=upload_form,
            ), status=400)

        if not can_edit:
            raise PermissionDenied
        before = {
            "decision": bid.decision, "status": bid.status,
            "internal_reference": bid.internal_reference,
            "bid_amount": str(bid.bid_amount) if bid.bid_amount is not None else None,
            "decision_notes": bid.decision_notes,
        }
        form = BidUpdateForm(request.POST, instance=bid)
        if form.is_valid():
            updated_bid = form.save()
            changed_fields = [
                key for key, old_value in before.items()
                if old_value != (
                    str(getattr(updated_bid, key))
                    if key == "bid_amount" and getattr(updated_bid, key) is not None
                    else getattr(updated_bid, key)
                )
            ]
            if changed_fields:
                labels = {
                    "decision": "bid decision", "status": "pipeline stage",
                    "internal_reference": "internal reference",
                    "bid_amount": "proposed amount", "decision_notes": "internal notes",
                }
                _record_activity(
                    bid, request.user, BidActivity.EventType.BID_UPDATED,
                    "Updated bid " + ", ".join(labels[field] for field in changed_fields) + ".",
                    {"changed_fields": changed_fields},
                )
                messages.success(request, "Bid workspace updated.")
            else:
                messages.info(request, "No bid changes to save.")
            return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
        return render(request, "bids/detail.html", _bid_detail_context(
            request, workspace, bid, bid_form=form,
        ), status=400)

    return render(request, "bids/detail.html", _bid_detail_context(request, workspace, bid))



@login_required(login_url="auth_login")
@require_POST
def verify_company_document(request, pk, bid_id, document_id):
    """Let workspace owners/admins verify private company evidence with an audit trail."""
    workspace = _workspace(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES):
        raise PermissionDenied
    bid = _bid_for_workspace(request.user, workspace, bid_id)
    document = get_object_or_404(
        CompanyDocument.objects.filter(organization=workspace),
        pk=document_id,
    )

    if document.is_verified:
        document.is_verified = False
        document.verified_by = None
        document.verified_at = None
        event_type = BidActivity.EventType.EVIDENCE_REOPENED
        summary = f"Reopened verification for {document.get_document_type_display()} company evidence."
        success_message = "Company evidence verification was reopened."
    else:
        if not document.file:
            messages.error(request, "Upload a file before verifying this company evidence.")
            return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
        if document.expires_on and document.expires_on < timezone.localdate():
            messages.error(request, "Expired company evidence cannot be verified.")
            return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
        document.is_verified = True
        document.verified_by = request.user
        document.verified_at = timezone.now()
        event_type = BidActivity.EventType.EVIDENCE_VERIFIED
        summary = f"Verified {document.get_document_type_display()} company evidence."
        success_message = "Company evidence was marked as workspace verified."

    document.save(update_fields=("is_verified", "verified_by", "verified_at", "updated_at"))
    OrganizationActivity.objects.create(
        organization=workspace,
        actor=request.user,
        event_type=(
            OrganizationActivity.EventType.EVIDENCE_REOPENED
            if event_type == BidActivity.EventType.EVIDENCE_REOPENED
            else OrganizationActivity.EventType.EVIDENCE_VERIFIED
        ),
        summary=summary,
        details={"document_id": document.pk, "document_type": document.document_type},
    )
    _record_activity(
        bid,
        request.user,
        event_type,
        summary,
        {"document_id": document.pk, "document_type": document.document_type},
    )
    messages.success(request, success_message)
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)


@login_required(login_url="auth_login")
@require_POST
def assign_compliance_reviewer(request, pk, bid_id, item_id):
    workspace = _workspace(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES):
        raise PermissionDenied
    bid = _bid_for_workspace(request.user, workspace, bid_id)
    item = get_object_or_404(
        bid.compliance_items.select_related("assigned_to", "requirement"), pk=item_id
    )
    form = ComplianceAssignmentForm(request.POST, organization=workspace)
    if not form.is_valid():
        return render(request, "bids/detail.html", _bid_detail_context(
            request, workspace, bid, assignment_form=form, assignment_item_id=item.pk,
        ), status=400)
    new_reviewer, old_reviewer = form.cleaned_data["assigned_to"], item.assigned_to
    if old_reviewer and new_reviewer and old_reviewer.pk == new_reviewer.pk:
        messages.info(request, "This reviewer is already assigned.")
        return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
    if old_reviewer is None and new_reviewer is None:
        messages.info(request, "No reviewer assignment changes to save.")
        return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
    item.assigned_to = new_reviewer
    item.assigned_by = request.user if new_reviewer else None
    item.assigned_at = timezone.now() if new_reviewer else None
    item.full_clean()
    item.save()
    if new_reviewer:
        _record_activity(
            bid, request.user, BidActivity.EventType.REVIEWER_ASSIGNED,
            f"Assigned {_user_label(new_reviewer)} to review {_requirement_label(item)}.",
            {"compliance_item_id": item.pk, "requirement_id": item.requirement_id,
             "reviewer_id": new_reviewer.pk, "previous_reviewer_id": old_reviewer.pk if old_reviewer else None},
        )
        messages.success(request, f"{_user_label(new_reviewer)} is now assigned to this requirement.")
    else:
        _record_activity(
            bid, request.user, BidActivity.EventType.REVIEWER_UNASSIGNED,
            f"Removed {_user_label(old_reviewer)} from {_requirement_label(item)}.",
            {"compliance_item_id": item.pk, "requirement_id": item.requirement_id,
             "previous_reviewer_id": old_reviewer.pk},
        )
        messages.success(request, "The reviewer assignment was removed.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)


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
        item.save()
        _record_activity(
            bid, request.user, BidActivity.EventType.COMPLIANCE_REOPENED,
            f"Reopened the human review for {_requirement_label(item)}.",
            {"compliance_item_id": item.pk, "requirement_id": item.requirement_id},
        )
        messages.success(request, "Human verification was removed; the item is open for review.")
    elif item.status in (ComplianceItem.Status.SATISFIED, ComplianceItem.Status.NOT_MET):
        item.human_verified = True
        item.verified_by = request.user
        item.verified_at = timezone.now()
        item.save()
        _record_activity(
            bid, request.user, BidActivity.EventType.COMPLIANCE_VERIFIED,
            f"Human verified {_requirement_label(item)}.",
            {"compliance_item_id": item.pk, "requirement_id": item.requirement_id},
        )
        messages.success(request, "Requirement marked as human verified.")
    else:
        messages.error(request, "Set the requirement to Satisfied or Not met before verifying the review.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)


@login_required(login_url="auth_login")
@require_POST
def start_bid(request, pk, tender_id):
    workspace = _workspace(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES):
        raise PermissionDenied
    tender = get_object_or_404(workspace_visible_tenders(workspace), pk=tender_id)
    now = timezone.now()
    if tender.status in (Tender.Status.CLOSED, Tender.Status.CANCELLED) or (
        tender.submission_deadline and tender.submission_deadline <= now
    ):
        messages.error(request, "This tender is closed or past its submission deadline.")
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)
    try:
        with transaction.atomic():
            bid, created = Bid.objects.get_or_create(
                organization=workspace, tender=tender,
                defaults={"created_by": request.user},
            )
    except IntegrityError:
        bid = get_object_or_404(Bid, organization=workspace, tender=tender)
        created = False
    if created:
        _record_activity(
            bid, request.user, BidActivity.EventType.BID_CREATED,
            "Created the bid workspace.", {"tender_id": tender.pk},
        )
    _ensure_compliance_items(bid, actor=request.user)
    if created:
        messages.success(request, "Your bid workspace is ready. Add a decision and internal reference to get started.")
    else:
        messages.info(request, "A bid workspace for this tender already exists.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)


@login_required(login_url="auth_login")
@require_POST
def import_ai_requirements(request, pk, bid_id):
    """Copy current, validated AI clauses into this workspace's bid checklist."""
    workspace = _workspace(request.user, pk)
    bid = _bid_for_workspace(request.user, workspace, bid_id)
    if not user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES):
        raise PermissionDenied

    analysis = get_object_or_404(
        TenderWorkspaceAnalysis.objects.filter(
            organization=workspace, tender=bid.tender
        ),
    )
    selected_documents = list(
        CompanyDocument.objects.filter(
            organization=workspace,
            pk__in=analysis.evidence_document_ids,
        ).select_related("verified_by")
    )
    if analysis_is_stale(analysis, bid.tender, workspace, selected_documents):
        messages.error(
            request,
            "This AI report is out of date. Refresh the tender analysis before importing its requirements.",
        )
        return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)

    requirements = analysis.result.get("requirements")
    if not isinstance(requirements, list) or not requirements:
        messages.info(request, "The current AI report does not contain any importable requirements.")
        return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)

    with transaction.atomic():
        for index, payload in enumerate(requirements):
            if not isinstance(payload, dict) or not payload.get("description"):
                continue
            WorkspaceTenderRequirement.objects.get_or_create(
                analysis=analysis,
                source_fingerprint=analysis.source_fingerprint,
                source_index=index,
                defaults={
                    "category": payload.get("category", "other"),
                    "clause_reference": str(payload.get("clause_reference", ""))[:100],
                    "description": str(payload["description"]),
                    "mandatory": bool(payload.get("mandatory", True)),
                    "source_document": str(payload.get("source_document", ""))[:255],
                    "source_page": payload.get("source_page"),
                    "source_quote": str(payload.get("source_quote", "")),
                },
            )
        created = _ensure_compliance_items(bid, actor=request.user)

    if created:
        messages.success(
            request,
            f"Added {created} requirement(s) to this bid's compliance checklist. Review and assign them to your team.",
        )
    else:
        messages.info(request, "All current AI requirements are already in this bid's checklist.")
    return redirect("workspace_bid_detail", pk=workspace.pk, bid_id=bid.pk)
