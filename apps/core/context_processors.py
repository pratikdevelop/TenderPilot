from django.conf import settings


def tenderpilot_flags(request):
    """Expose non-sensitive application flags to shared templates."""
    return {"tenderpilot_debug": settings.DEBUG}
