from django.contrib import admin

from .models import Tender, TenderDocument, TenderRequirement


class TenderRequirementInline(admin.TabularInline):
    model = TenderRequirement
    extra = 0


class TenderDocumentInline(admin.TabularInline):
    model = TenderDocument
    extra = 0


@admin.register(Tender)
class TenderAdmin(admin.ModelAdmin):
    list_display = ("title", "source", "authority", "submission_deadline", "status")
    list_filter = ("source", "status")
    search_fields = ("title", "source_reference", "authority", "location")
    inlines = (TenderDocumentInline, TenderRequirementInline)


@admin.register(TenderDocument)
class TenderDocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "tender", "extraction_status", "uploaded_at")
