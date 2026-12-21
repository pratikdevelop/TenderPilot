from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.authentication.views import SupabaseMeView, auth_page

urlpatterns = [
    path("admin/", admin.site.urls),
    path("auth/", auth_page, name="auth-page"),
    path("api/auth/me/", SupabaseMeView.as_view(), name="api-auth-me"),
    path("health/", include("apps.core.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
