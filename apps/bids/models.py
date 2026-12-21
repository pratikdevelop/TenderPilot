from django.conf import settings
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

    def __str__(self):
        return "{} — {}".format(self.organization.name, self.tender.title[:70])
