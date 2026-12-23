"""Django template views and session bridge for Supabase Auth."""
import json

from django.conf import settings
from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_POST

from apps.bids.models import Bid
from apps.organizations.access import organizations_for_user
from apps.organizations.models import OrganizationMembership
from apps.tenders.models import Tender

from .supabase_auth import (
    EmailNotVerified,
    IdentityConflict,
    InvalidSupabaseToken,
    PilotAccessRequired,
    SupabaseAuthUnavailable,
    fetch_supabase_user,
    get_or_create_django_user,
)


def _template_context():
    return {
        "supabase_url": settings.SUPABASE_URL,
        "supabase_publishable_key": settings.SUPABASE_PUBLISHABLE_KEY,
        "supabase_auth_configured": bool(
            settings.SUPABASE_URL and settings.SUPABASE_PUBLISHABLE_KEY
        ),
        "pilot_invitation_required": settings.SUPABASE_REQUIRE_PILOT_INVITATION,
    }


def home(request):
    return redirect("dashboard" if request.user.is_authenticated else "auth_login")


@login_required(login_url="auth_login")
def dashboard(request):
    now = timezone.now()
    workspaces = (
        organizations_for_user(request.user)
        .annotate(
            bid_count=Count("bids", distinct=True),
            member_count=Count("memberships", distinct=True),
        )
        .order_by("name")
    )
    workspace_ids = workspaces.values("pk")
    recent_bids = (
        Bid.objects.filter(organization_id__in=workspace_ids)
        .select_related("organization", "tender")
        .order_by("-updated_at")[:6]
    )
    open_tenders = Tender.objects.filter(
        status__in=(Tender.Status.DISCOVERED, Tender.Status.UNDER_REVIEW, Tender.Status.ACTIVE)
    ).filter(
        Q(submission_deadline__isnull=True) | Q(submission_deadline__gt=now)
    ).order_by("submission_deadline", "-created_at")[:5]
    return render(
        request,
        "dashboard.html",
        {
            **_template_context(),
            "active_nav": "overview",
            "workspaces": workspaces,
            "workspace_count": workspaces.count(),
            "bid_count": Bid.objects.filter(organization_id__in=workspace_ids).count(),
            "team_member_count": OrganizationMembership.objects.filter(
                organization_id__in=workspace_ids
            ).count(),
            "recent_bids": recent_bids,
            "open_tenders": open_tenders,
            "open_tender_count": Tender.objects.filter(
                status__in=(Tender.Status.DISCOVERED, Tender.Status.UNDER_REVIEW, Tender.Status.ACTIVE)
            ).filter(
                Q(submission_deadline__isnull=True) | Q(submission_deadline__gt=now)
            ).count(),
        },
    )


@never_cache
@ensure_csrf_cookie
def auth_page(request, page="login"):
    if request.user.is_authenticated and page in ("login", "signup"):
        return redirect("dashboard")
    if page not in {"login", "signup", "forgot", "reset", "callback"}:
        page = "login"
    return render(
        request,
        "auth.html",
        {**_template_context(), "auth_mode": page},
    )


@require_POST
@never_cache
def session_exchange(request):
    """Validate a Supabase access token and establish a short Django web session."""
    if len(request.body) > 16 * 1024:
        return JsonResponse({"error": "Request is too large."}, status=413)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return JsonResponse({"error": "Invalid JSON request."}, status=400)
    if not isinstance(payload, dict):
        return JsonResponse({"error": "Invalid request body."}, status=400)

    try:
        supabase_user = fetch_supabase_user(payload.get("access_token"))
        user = get_or_create_django_user(supabase_user)
    except EmailNotVerified as exc:
        return JsonResponse({"error": str(exc)}, status=403)
    except PilotAccessRequired as exc:
        return JsonResponse({"error": str(exc)}, status=403)
    except InvalidSupabaseToken:
        return JsonResponse(
            {"error": "Your sign-in session is invalid or expired. Please sign in again."},
            status=401,
        )
    except IdentityConflict as exc:
        return JsonResponse({"error": str(exc)}, status=409)
    except SupabaseAuthUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=503)

    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(settings.SUPABASE_DJANGO_SESSION_AGE)
    return JsonResponse({
        "authenticated": True,
        "user": {
            "id": user.pk,
            "email": user.email,
            "username": user.get_username(),
            "first_name": user.first_name,
            "last_name": user.last_name,
        },
    })


@require_POST
@never_cache
def logout_api(request):
    django_logout(request)
    return JsonResponse({"authenticated": False})


@login_required(login_url="auth_login")
def me_api(request):
    return JsonResponse({
        "id": request.user.pk,
        "email": request.user.email,
        "username": request.user.get_username(),
        "first_name": request.user.first_name,
        "last_name": request.user.last_name,
    })
