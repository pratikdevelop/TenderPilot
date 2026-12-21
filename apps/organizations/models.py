from django.conf import settings
from django.db import models


class Organization(models.Model):
    name = models.CharField(max_length=180)
    legal_name = models.CharField(max_length=220, blank=True)
    gstin = models.CharField(max_length=15, blank=True, db_index=True)
    pan = models.CharField(max_length=10, blank=True)
    registered_state = models.CharField(max_length=80, blank=True)
    registered_city = models.CharField(max_length=100, blank=True)
    website = models.URLField(blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_organizations")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class CompanyDocument(models.Model):
    class DocumentType(models.TextChoices):
        GST_CERTIFICATE = "gst_certificate", "GST certificate"
        PAN_CARD = "pan_card", "PAN card"
        TURNOVER = "turnover", "Turnover certificate"
        EXPERIENCE = "experience", "Experience certificate"
        MSME = "msme", "MSME/Udyam certificate"
        OTHER = "other", "Other"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=32, choices=DocumentType.choices)
    file = models.FileField(upload_to="organization-documents/%Y/%m/", blank=True)
    original_filename = models.CharField(max_length=255, blank=True)
    issued_on = models.DateField(null=True, blank=True)
    expires_on = models.DateField(null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="verified_company_documents")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.organization.name} — {self.get_document_type_display()}"


class SupabaseIdentity(models.Model):
    """Links a verified Supabase Auth UUID to an existing Django user row."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="supabase_identity",
    )
    supabase_user_id = models.UUIDField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user} ({self.supabase_user_id})"
