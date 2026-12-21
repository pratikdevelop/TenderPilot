from django.contrib import admin

from .models import CompanyDocument, Organization


class CompanyDocumentInline(admin.TabularInline):
    model = CompanyDocument
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "legal_name", "gstin", "registered_state", "owner")
    search_fields = ("name", "legal_name", "gstin", "pan")
    inlines = (CompanyDocumentInline,)


@admin.register(CompanyDocument)
class CompanyDocumentAdmin(admin.ModelAdmin):
    list_display = ("organization", "document_type", "is_verified", "expires_on")
    list_filter = ("document_type", "is_verified")
