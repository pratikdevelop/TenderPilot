from django.contrib import admin

from .models import ComplianceItem


@admin.register(ComplianceItem)
class ComplianceItemAdmin(admin.ModelAdmin):
    list_display = ("bid", "requirement", "status", "human_verified", "updated_at")
    list_filter = ("status", "human_verified")
