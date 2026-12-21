from django.conf import settings
from django.db import models


class SupabaseIdentity(models.Model):
    """Maps one Supabase Auth user to one existing Django user."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="supabase_identity",
    )
    supabase_user_id = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Supabase identity"
        verbose_name_plural = "Supabase identities"

    def __str__(self):
        return f"{self.supabase_user_id} -> {self.user_id}"
