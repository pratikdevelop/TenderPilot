"""Django auth page and the current-user API endpoint."""
from django.conf import settings
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_GET
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import SupabaseIdentity


@require_GET
def auth_page(request):
    if not settings.SUPABASE_URL or not settings.SUPABASE_PUBLISHABLE_KEY:
        return HttpResponse(
            "Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in .env to enable Supabase Auth.",
            status=503,
        )
    return render(
        request,
        "authentication/auth.html",
        {
            "supabase_config": {
                "url": settings.SUPABASE_URL,
                "publishableKey": settings.SUPABASE_PUBLISHABLE_KEY,
            }
        },
    )


class SupabaseMeView(APIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        try:
            supabase_user_id = str(request.user.supabase_identity.supabase_user_id)
        except SupabaseIdentity.DoesNotExist:
            supabase_user_id = None

        return Response(
            {
                "id": request.user.pk,
                "username": request.user.get_username(),
                "email": request.user.email,
                "supabase_user_id": supabase_user_id,
            }
        )
