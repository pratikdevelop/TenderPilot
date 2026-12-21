from django.contrib import admin

from .models import SupabaseIdentity


@admin.register(SupabaseIdentity)
class SupabaseIdentityAdmin(admin.ModelAdmin):
    list_display = ("user", "supabase_user_id", "created_at")
    search_fields = ("user__username", "user__email", "supabase_user_id")
    readonly_fields = ("user", "supabase_user_id", "created_at", "updated_at")
