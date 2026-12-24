from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.organizations.models import OrganizationMembership


class ComplianceItem(models.Model):
    class Status(models.TextChoices):
        NOT_STARTED = "not_started", "Not started"
        IN_PROGRESS = "in_progress", "In progress"
        SATISFIED = "satisfied", "Satisfied"
        NOT_MET = "not_met", "Not met"
        NEEDS_REVIEW = "needs_review", "Needs review"

    bid = models.ForeignKey("bids.Bid", on_delete=models.CASCADE, related_name="compliance_items")
    requirement = models.ForeignKey(
        "tenders.TenderRequirement",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="compliance_items",
    )
    workspace_requirement = models.ForeignKey(
        "tenders.WorkspaceTenderRequirement",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="compliance_items",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NOT_STARTED)
    evidence_document = models.ForeignKey("organizations.CompanyDocument", null=True, blank=True, on_delete=models.SET_NULL)
    ai_assessment = models.TextField(blank=True, help_text="Draft assessment only; must be reviewed by a person.")
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="assigned_compliance_items",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
        related_name="compliance_assignments_made",
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    human_verified = models.BooleanField(default=False)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    verified_at = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("bid", "requirement"),
                condition=models.Q(requirement__isnull=False),
                name="uniq_bid_requirement_compliance",
            ),
            models.UniqueConstraint(
                fields=("bid", "workspace_requirement"),
                condition=models.Q(workspace_requirement__isnull=False),
                name="uniq_bid_workspace_requirement_compliance",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(requirement__isnull=False, workspace_requirement__isnull=True)
                    | models.Q(requirement__isnull=True, workspace_requirement__isnull=False)
                ),
                name="comp_item_one_requirement_source",
            ),
        ]
        ordering = ["status", "id"]

    @property
    def requirement_details(self):
        """Return the curated or workspace-private requirement used by this item."""
        return self.workspace_requirement or self.requirement

    def clean(self):
        super().clean()
        errors = {}
        if bool(self.requirement_id) == bool(self.workspace_requirement_id):
            errors["requirement"] = "Choose exactly one curated or workspace AI requirement."
        if self.bid_id and self.requirement_id:
            if self.bid.tender_id != self.requirement.tender_id:
                errors["requirement"] = "The requirement must belong to the bid's tender."
        if self.bid_id and self.workspace_requirement_id:
            analysis = self.workspace_requirement.analysis
            if analysis.tender_id != self.bid.tender_id:
                errors["workspace_requirement"] = "The AI requirement must belong to the bid's tender."
            if analysis.organization_id != self.bid.organization_id:
                errors["workspace_requirement"] = "The AI requirement must belong to the same workspace as the bid."
        if self.bid_id and self.evidence_document_id:
            if self.bid.organization_id != self.evidence_document.organization_id:
                errors["evidence_document"] = "Evidence must belong to the same workspace as the bid."
        if self.bid_id and self.assigned_to_id:
            organization = self.bid.organization
            is_owner = organization.owner_id == self.assigned_to_id
            is_writable_member = OrganizationMembership.objects.filter(
                organization_id=organization.pk,
                user_id=self.assigned_to_id,
                role__in=(OrganizationMembership.Role.ADMIN, OrganizationMembership.Role.MEMBER),
            ).exists()
            if not (is_owner or is_writable_member):
                errors["assigned_to"] = "The reviewer must be an owner, admin or member of this workspace."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        requirement_id = self.requirement_id or self.workspace_requirement_id
        return f"Bid {self.bid_id} — requirement {requirement_id}"
