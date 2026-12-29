from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Bid(models.Model):
    class Decision(models.TextChoices):
        UNDECIDED = "undecided", "Undecided"
        BID = "bid", "Bid"
        NO_BID = "no_bid", "No bid"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        IN_PROGRESS = "in_progress", "In progress"
        INTERNAL_REVIEW = "internal_review", "Internal review"
        APPROVED = "approved", "Approved"
        SUBMITTED = "submitted", "Submitted"
        AWARDED = "awarded", "Awarded"
        LOST = "lost", "Not awarded"
        WITHDRAWN = "withdrawn", "Withdrawn"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="bids")
    tender = models.ForeignKey("tenders.Tender", on_delete=models.PROTECT, related_name="bids")
    decision = models.CharField(max_length=12, choices=Decision.choices, default=Decision.UNDECIDED)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    internal_reference = models.CharField(max_length=80, blank=True)
    bid_amount = models.DecimalField(max_digits=16, decimal_places=2, null=True, blank=True)
    ai_recommendation = models.TextField(blank=True, help_text="Advisory only; never auto-approves a bid.")
    decision_notes = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_bids")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [models.UniqueConstraint(fields=("organization", "tender"), name="uniq_org_tender_bid")]

    def clean(self):
        super().clean()
        if self.organization_id and self.tender_id:
            tender_organization_id = self.tender.organization_id
            if tender_organization_id and tender_organization_id != self.organization_id:
                raise ValidationError({
                    "tender": "This tender is private to another workspace."
                })

    def save(self, *args, **kwargs):
        if self.organization_id and self.tender_id:
            tender_organization_id = self.tender.organization_id
            if tender_organization_id and tender_organization_id != self.organization_id:
                raise ValidationError({
                    "tender": "This tender is private to another workspace."
                })
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.organization.name} — {self.tender.title[:70]}"


class BidActivity(models.Model):
    class EventType(models.TextChoices):
        BID_CREATED = "bid_created", "Bid created"
        BID_UPDATED = "bid_updated", "Bid details updated"
        CHECKLIST_CREATED = "checklist_created", "Compliance checklist created"
        COMPLIANCE_UPDATED = "compliance_updated", "Requirement updated"
        REVIEWER_ASSIGNED = "reviewer_assigned", "Reviewer assigned"
        REVIEWER_UNASSIGNED = "reviewer_unassigned", "Reviewer unassigned"
        EVIDENCE_UPLOADED = "evidence_uploaded", "Evidence uploaded"
        EVIDENCE_VERIFIED = "evidence_verified", "Company evidence verified"
        EVIDENCE_REOPENED = "evidence_reopened", "Company evidence verification reopened"
        COMPLIANCE_VERIFIED = "compliance_verified", "Requirement verified"
        COMPLIANCE_REOPENED = "compliance_reopened", "Verification reopened"

    bid = models.ForeignKey(Bid, on_delete=models.CASCADE, related_name="activities")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="bid_activity_events",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    summary = models.CharField(max_length=300)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=("bid", "-created_at"), name="bid_activity_timeline_idx")]

    def __str__(self):
        return f"{self.get_event_type_display()}: {self.summary}"
