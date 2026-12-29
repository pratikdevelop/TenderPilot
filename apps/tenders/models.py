from django.conf import settings
from django.db import models
from django.db.models import Q


class Tender(models.Model):
    class Source(models.TextChoices):
        CPPP = "cppp", "Central Public Procurement Portal"
        GEM = "gem", "Government e-Marketplace"
        STATE = "state", "State e-procurement portal"
        OTHER = "other", "Other source"
        WORKSPACE_UPLOAD = "workspace_upload", "Workspace upload"

    class Status(models.TextChoices):
        DISCOVERED = "discovered", "Discovered"
        UNDER_REVIEW = "under_review", "Under review"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    source = models.CharField(max_length=16, choices=Source.choices)
    source_reference = models.CharField(max_length=120)
    organization = models.ForeignKey(
        "organizations.Organization",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="uploaded_tenders",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="uploaded_tenders",
    )
    title = models.CharField(max_length=500)
    authority = models.CharField(max_length=220, blank=True)
    department = models.CharField(max_length=220, blank=True)
    location = models.CharField(max_length=180, blank=True)
    estimated_value = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    submission_deadline = models.DateTimeField(null=True, blank=True, db_index=True)
    source_url = models.URLField(max_length=1000, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DISCOVERED)
    description = models.TextField(blank=True)
    source_checked_at = models.DateTimeField(null=True, blank=True)
    raw_metadata = models.JSONField(default=dict, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["submission_deadline", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("source", "source_reference"),
                name="uniq_tender_source_reference",
            ),
            models.CheckConstraint(
                check=(
                    Q(source="workspace_upload", organization__isnull=False)
                    | (
                        ~Q(source="workspace_upload")
                        & Q(organization__isnull=True)
                    )
                ),
                name="tender_ws_source_ck",
            ),
        ]
        indexes = [
            models.Index(
                fields=("status", "submission_deadline"),
                name="tender_status_deadline_idx",
            ),
            models.Index(
                fields=("organization", "status", "submission_deadline"),
                name="tender_org_status_deadline_idx",
            ),
        ]

    def __str__(self):
        return self.title


class TenderDocument(models.Model):
    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=255)
    source_url = models.URLField(max_length=1000, blank=True)
    file = models.FileField(upload_to="tender-documents/%Y/%m/", blank=True)
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    page_count = models.PositiveIntegerField(null=True, blank=True)
    extracted_text = models.TextField(blank=True)
    extraction_status = models.CharField(max_length=24, default="pending")
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["uploaded_at"]

    def __str__(self):
        return self.title


class TenderRequirement(models.Model):
    class Category(models.TextChoices):
        ELIGIBILITY = "eligibility", "Eligibility"
        FINANCIAL = "financial", "Financial"
        TECHNICAL = "technical", "Technical"
        DOCUMENT = "document", "Document"
        DELIVERY = "delivery", "Delivery"
        OTHER = "other", "Other"

    tender = models.ForeignKey(Tender, on_delete=models.CASCADE, related_name="requirements")
    category = models.CharField(max_length=20, choices=Category.choices, default=Category.OTHER)
    clause_reference = models.CharField(max_length=100, blank=True)
    description = models.TextField()
    mandatory = models.BooleanField(default=True)
    source_page = models.PositiveIntegerField(null=True, blank=True)
    source_quote = models.TextField(blank=True)
    extraction_confidence = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True)
    human_verified = models.BooleanField(default=False)

    class Meta:
        ordering = ["category", "id"]

    def __str__(self):
        return f"{self.tender_id}: {self.description[:80]}"


class TenderWorkspaceAnalysis(models.Model):
    """Latest AI report for one tender inside one private workspace."""

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="tender_ai_analyses",
    )
    tender = models.ForeignKey(
        Tender,
        on_delete=models.CASCADE,
        related_name="workspace_ai_analyses",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_tender_ai_analyses",
    )
    result = models.JSONField(default=dict)
    model_name = models.CharField(max_length=120)
    source_fingerprint = models.CharField(max_length=64, db_index=True)
    evidence_document_ids = models.JSONField(default=list, blank=True)
    source_versions = models.JSONField(default=dict, blank=True)
    consented_at = models.DateTimeField()
    generated_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-generated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "tender"),
                name="uniq_workspace_tender_ai_analysis",
            )
        ]

    def __str__(self):
        return f"AI analysis: {self.organization_id} / {self.tender_id}"



class WorkspaceTenderRequirement(models.Model):
    """AI-extracted tender requirement imported into one workspace's bid workflow."""

    analysis = models.ForeignKey(
        TenderWorkspaceAnalysis,
        on_delete=models.CASCADE,
        related_name="requirements",
    )
    source_fingerprint = models.CharField(max_length=64, db_index=True)
    source_index = models.PositiveSmallIntegerField()
    category = models.CharField(
        max_length=20,
        choices=TenderRequirement.Category.choices,
        default=TenderRequirement.Category.OTHER,
    )
    clause_reference = models.CharField(max_length=100, blank=True)
    description = models.TextField()
    mandatory = models.BooleanField(default=True)
    source_document = models.CharField(max_length=255, blank=True)
    source_page = models.PositiveIntegerField(null=True, blank=True)
    source_quote = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["category", "source_index", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=("analysis", "source_fingerprint", "source_index"),
                name="uniq_ai_workspace_requirement_version",
            )
        ]

    def __str__(self):
        return f"{self.analysis_id}: {self.description[:80]}"


class TenderAIUsage(models.Model):
    """Durable record of AI provider attempts for pilot usage controls."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="tender_ai_usage_events",
    )
    tender = models.ForeignKey(
        Tender,
        on_delete=models.CASCADE,
        related_name="ai_usage_events",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tender_ai_usage_events",
    )
    source_fingerprint = models.CharField(max_length=64)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=("organization", "created_at"),
                name="ai_usage_org_created_idx",
            ),
            models.Index(
                fields=("user", "created_at"),
                name="ai_usage_user_created_idx",
            ),
        ]

    def __str__(self):
        return f"AI usage: {self.organization_id} / {self.tender_id} ({self.status})"
