"""Operational health endpoints."""
from django.db import connections
from django.db.utils import DatabaseError
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_GET


@require_GET
def live(request):
    """Liveness only: confirms the Django process is responding."""
    return JsonResponse({"status": "ok", "service": "tenderpilot", "timestamp": timezone.now().isoformat()})


@require_GET
def ready(request):
    """Readiness: fail when the database cannot serve requests."""
    try:
        connections["default"].ensure_connection()
        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return JsonResponse({"status": "unavailable", "dependency": "database"}, status=503)
    return JsonResponse({"status": "ok", "service": "tenderpilot", "timestamp": timezone.now().isoformat()})


# Backwards-compatible endpoint used by the initial starter.
health = live
