from django.db import models


class Tender(models.Model):
    class Source(models.TextChoices):
        CPPP = "cppp", "Central Public Procurement Portal"
        GEM = "gem", "Government e-Marketplace"
        STATE = "state", "State e-procurement portal"
        OTHER = "other", "Other source"

    class Status(models.TextChoices):
        DISCOVERED = "discovered", "Discovered"
        UNDER_REVIEW = "under_review", "Under review"
        ACTIVE = "active", "Active"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    source = models.CharField(max_length=16, choices=Source.choices)
    source_reference = models.CharField(max_length=120)
    title = models.CharField(max_length=500)
    authority = models.CharField(max_length=220, blank=True)
    department = models.CharField(max_length=220, blank=True)
    location = models.CharField(max_length=180, blank=True)
    estimated_value = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)
    submission_deadline = models.DateTimeField(null=True, blank=True, db_index=True)
    source_url = models.URLField(max_length=1000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DISCOVERED)
    description = models.TextField(blank=True)
    source_checked_at = models.DateTimeField(null=True, blank=True)
    raw_metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["submission_deadline", "-created_at"]
        constraints = [models.UniqueConstraint(fields=("source", "source_reference"), name="uniq_tender_source_reference")]
        indexes = [models.Index(fields=("status", "submission_deadline"), name="tender_status_deadline_idx")]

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
        return "{}: {}".format(self.tender_id, self.description[:80])
