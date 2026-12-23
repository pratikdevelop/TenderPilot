from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ComplianceItem(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        SATISFIED = "satisfied", "Satisfied"
        NOT_MET = "not_met", "Not met"
        NEEDS_REVIEW = "needs_review", "Needs review"

    bid = models.ForeignKey("bids.Bid", on_delete=models.CASCADE, related_name="compliance_items")
    requirement = models.ForeignKey("tenders.TenderRequirement", on_delete=models.PROTECT, related_name="compliance_items")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    evidence_document = models.ForeignKey("organizations.CompanyDocument", null=True, blank=True, on_delete=models.SET_NULL)
    ai_assessment = models.TextField(blank=True, help_text="Draft assessment only; must be reviewed by a person.")
    human_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("bid", "requirement"), name="uniq_bid_requirement_compliance")]
        ordering = ["status", "id"]

    def clean(self):
        super().clean()
        if self.bid_id and self.requirement_id:
            if self.bid.tender_id != self.requirement.tender_id:
                raise ValidationError(
                    {"requirement": "The requirement must belong to the bid's tender."}
                )
        if self.bid_id and self.evidence_document_id:
            if self.bid.organization_id != self.evidence_document.organization_id:
                raise ValidationError(
                    {
                        "evidence_document": (
                            "Evidence must belong to the same workspace as the bid."
                        )
                    }
                )

    def __str__(self):
        return f"Bid {self.bid_id} — {self.requirement_id}"
