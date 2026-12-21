from django.contrib import admin

from .models import Bid


@admin.register(Bid)
class BidAdmin(admin.ModelAdmin):
    list_display = ("organization", "tender", "decision", "status", "updated_at")
    list_filter = ("decision", "status")
    search_fields = ("organization__name", "tender__title", "internal_reference")
