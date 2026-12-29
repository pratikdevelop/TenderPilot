import hashlib
import logging
import uuid
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.bids.models import Bid
from apps.organizations.access import (
    BID_WRITE_ROLES,
    WORKSPACE_ADMIN_ROLES,
    WORKSPACE_VIEW_ROLES,
    organizations_for_user,
    role_for_user,
    user_has_workspace_role,
)
from apps.organizations.models import CompanyDocument, OrganizationMembership

from .access import workspace_visible_tenders
from .ai import (
    TenderAIError,
    TenderAIQuotaExceeded,
    analysis_is_stale,
    analyze_workspace_tender,
)
from .forms import WorkspaceTenderUploadForm
from .models import Tender, TenderDocument, TenderWorkspaceAnalysis

logger = logging.getLogger(__name__)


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

    tenders = workspace_visible_tenders(workspace)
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
        "can_upload_tender": user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES),
        "open_count": workspace_visible_tenders(workspace).filter(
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
        workspace_visible_tenders(workspace).prefetch_related("documents", "requirements"),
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
    can_run_ai = user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES)
    can_delete_tender = bool(
        tender.organization_id == workspace.pk
        and user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES)
    )
    now = timezone.now()
    tender_is_open = (
        tender.status not in (Tender.Status.CLOSED, Tender.Status.CANCELLED)
        and (tender.submission_deadline is None or tender.submission_deadline > now)
    )
    analysis = TenderWorkspaceAnalysis.objects.filter(
        organization=workspace, tender=tender
    ).select_related("created_by").first()
    ai_evidence_documents = CompanyDocument.objects.filter(
        organization=workspace,
        file__iendswith=".pdf",
    ).select_related("verified_by").order_by("-created_at")[:10]
    selected_analysis_evidence = list(
        CompanyDocument.objects.filter(
            organization=workspace, pk__in=analysis.evidence_document_ids
        ).select_related("verified_by")
    ) if analysis else []
    ai_analysis_stale = bool(
        analysis and analysis_is_stale(
            analysis, tender, workspace, selected_analysis_evidence
        )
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
            "can_run_ai": can_run_ai,
            "can_delete_tender": can_delete_tender,
            "ai_enabled": bool(settings.GROQ_API_KEY),
            "ai_analysis": analysis,
            "ai_analysis_stale": ai_analysis_stale,
            "ai_evidence_documents": ai_evidence_documents,
        },
    )


@login_required(login_url="auth_login")
@require_POST
def analyze_tender(request, pk, tender_id):
    workspace = _workspace_for_request(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES):
        raise PermissionDenied
    tender = get_object_or_404(workspace_visible_tenders(workspace), pk=tender_id)

    if request.POST.get("confirm_ai_data_sharing") != "on":
        messages.error(
            request,
            "Confirm the AI data-sharing notice before sending selected evidence for analysis.",
        )
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)

    selected_ids = request.POST.getlist("evidence_document_ids")
    if any(not value.isdigit() for value in selected_ids):
        messages.error(request, "Select valid company evidence documents.")
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)
    if len(selected_ids) > 5:
        messages.error(request, "Select no more than five company evidence PDFs.")
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)
    documents = list(
        CompanyDocument.objects.filter(
            organization=workspace,
            pk__in=selected_ids,
        ).order_by("pk")
    )
    if len(documents) != len(set(selected_ids)):
        messages.error(
            request,
            "One or more selected evidence documents do not belong to this workspace.",
        )
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)
    if any(not doc.file or not doc.file.name.lower().endswith(".pdf") for doc in documents):
        messages.error(request, "Only PDF company evidence can be selected for AI matching.")
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)

    try:
        record, reused = analyze_workspace_tender(
            tender,
            workspace,
            documents,
            request.user,
            consented_at=timezone.now(),
        )
    except TenderAIQuotaExceeded as exc:
        messages.warning(request, str(exc))
    except ImproperlyConfigured:
        messages.error(
            request,
            "AI analysis is not configured yet. Add a Groq API key to the server environment.",
        )
    except TenderAIError as exc:
        messages.error(request, str(exc))
    except Exception:
        logger.exception(
            "Tender AI analysis failed for tender_id=%s workspace_id=%s",
            tender.pk,
            workspace.pk,
        )
        messages.error(
            request,
            "Tender AI analysis could not be completed. Check the source PDFs and try again.",
        )
    else:
        if reused:
            messages.info(request, "Your latest AI report is already up to date for these sources.")
        else:
            messages.success(
                request,
                "AI tender brief and eligibility match are ready. Review every source and result.",
            )
    return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)


@login_required(login_url="auth_login")
@require_GET
def download_tender_document(request, pk, tender_id, document_id):
    """Serve a curated tender PDF only inside an authorized workspace."""
    workspace = _workspace_for_request(request.user, pk)
    tender = get_object_or_404(workspace_visible_tenders(workspace), pk=tender_id)
    document = get_object_or_404(TenderDocument, pk=document_id, tender=tender)
    if not document.file or not document.file.name.lower().endswith(".pdf"):
        raise Http404
    try:
        file_handle = document.file.open("rb")
    except (OSError, ValueError) as exc:
        raise Http404 from exc
    response = FileResponse(
        file_handle,
        as_attachment=True,
        filename=f"tender-document-{document.pk}.pdf",
        content_type="application/pdf",
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required(login_url="auth_login")
@require_http_methods(["GET", "POST"])
def upload_tender(request, pk):
    """Upload a PDF tender that is visible only to the selected workspace."""
    workspace = _workspace_for_request(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, BID_WRITE_ROLES):
        raise PermissionDenied

    form = WorkspaceTenderUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        uploaded = form.cleaned_data["file"]
        digest = hashlib.sha256()
        for chunk in uploaded.chunks():
            digest.update(chunk)
        uploaded.seek(0)

        with transaction.atomic():
            tender = Tender.objects.create(
                source=Tender.Source.WORKSPACE_UPLOAD,
                source_reference=f"workspace-{workspace.pk}-{uuid.uuid4().hex}",
                organization=workspace,
                uploaded_by=request.user,
                title=form.cleaned_data["title"],
                submission_deadline=form.cleaned_data["submission_deadline"],
                source_url="",
                status=Tender.Status.ACTIVE,
            )
            TenderDocument.objects.create(
                tender=tender,
                title=uploaded.name[:255],
                file=uploaded,
                sha256=digest.hexdigest(),
            )

        messages.success(
            request,
            "Tender PDF uploaded to this workspace's private tender library.",
        )
        return redirect("workspace_tender_detail", pk=workspace.pk, tender_id=tender.pk)

    return render(
        request,
        "tenders/upload.html",
        {
            "workspace": workspace,
            "organization": workspace,
            "role": _workspace_role(request.user, workspace),
            "active_nav": "tenders",
            "form": form,
        },
        status=400 if request.method == "POST" else 200,
    )


@login_required(login_url="auth_login")
@require_POST
def delete_workspace_tender(request, pk, tender_id):
    """Remove a workspace upload without breaking existing bid history."""
    workspace = _workspace_for_request(request.user, pk)
    if not user_has_workspace_role(request.user, workspace, WORKSPACE_ADMIN_ROLES):
        raise PermissionDenied

    tender = get_object_or_404(
        Tender.objects.filter(
            organization=workspace,
            source=Tender.Source.WORKSPACE_UPLOAD,
            archived_at__isnull=True,
        ),
        pk=tender_id,
    )
    title = tender.title
    has_bids = Bid.objects.filter(tender=tender).exists()

    # FileField storage is not deleted automatically when its model row is removed.
    for document in list(tender.documents.all()):
        if document.file:
            document.file.delete(save=False)
        document.delete()

    if has_bids:
        tender.archived_at = timezone.now()
        tender.save(update_fields=("archived_at", "updated_at"))
        messages.success(
            request,
            f"{title} was archived and its uploaded PDF was removed. "
            "Existing bid and audit history remain available.",
        )
    else:
        tender.delete()
        messages.success(
            request,
            f"{title} and its uploaded PDF were permanently deleted.",
        )

    return redirect("workspace_tender_list", pk=workspace.pk)
