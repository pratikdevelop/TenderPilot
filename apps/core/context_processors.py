from django.conf import settings


def tenderpilot_flags(request):
    """Expose non-sensitive application configuration to shared templates."""
    return {
        "tenderpilot_debug": settings.DEBUG,
        "supabase_url": settings.SUPABASE_URL,
        "supabase_publishable_key": settings.SUPABASE_PUBLISHABLE_KEY,
        "supabase_auth_configured": bool(
            settings.SUPABASE_URL and settings.SUPABASE_PUBLISHABLE_KEY
        ),
        "pilot_invitation_required": settings.SUPABASE_REQUIRE_PILOT_INVITATION,
    }
