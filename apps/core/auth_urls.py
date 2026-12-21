from django.urls import path

from . import auth_views

urlpatterns = [
    path("", auth_views.home, name="home"),
    path("dashboard/", auth_views.dashboard, name="dashboard"),
    path("auth/login/", auth_views.auth_page, {"page": "login"}, name="auth_login"),
    path("auth/signup/", auth_views.auth_page, {"page": "signup"}, name="auth_signup"),
    path("auth/forgot-password/", auth_views.auth_page, {"page": "forgot"}, name="auth_forgot_password"),
    path("auth/reset-password/", auth_views.auth_page, {"page": "reset"}, name="auth_reset_password"),
    path("auth/callback/", auth_views.auth_page, {"page": "callback"}, name="auth_callback"),
    path("auth/session/", auth_views.session_exchange, name="auth_session"),
    path("auth/logout/", auth_views.logout_api, name="auth_logout"),
    path("api/me/", auth_views.me_api, name="api_me"),
]
