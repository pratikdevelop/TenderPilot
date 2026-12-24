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


class OrganizationMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Admin"
        MEMBER = "member", "Member"
        VIEWER = "viewer", "Viewer"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organization_memberships",
    )
    role = models.CharField(max_length=12, choices=Role.choices, default=Role.MEMBER)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sent_organization_memberships",
    )
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role", "joined_at"]
        constraints = [
            models.UniqueConstraint(
                fields=("organization", "user"),
                name="uniq_organization_membership",
            )
        ]
        indexes = [
            models.Index(fields=("user", "role"), name="org_member_user_role_idx")
        ]

    def __str__(self):
        return f"{self.user} — {self.organization} ({self.get_role_display()})"


class OrganizationInvitation(models.Model):
    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="invitations"
    )
    email = models.EmailField(max_length=254)
    role = models.CharField(
        max_length=12,
        choices=(
            (OrganizationMembership.Role.ADMIN, "Admin"),
            (OrganizationMembership.Role.MEMBER, "Member"),
            (OrganizationMembership.Role.VIEWER, "Viewer"),
        ),
    )
    token_hash = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_organization_invitations",
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    accepted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="accepted_organization_invitations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=("organization", "email", "accepted_at"),
                name="org_invite_lookup_idx",
            )
        ]

    def __str__(self):
        return f"{self.email} → {self.organization} ({self.role})"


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
    verified_at = models.DateTimeField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.organization.name} — {self.get_document_type_display()}"


class OrganizationActivity(models.Model):
    """Workspace-level audit events for company profile and evidence changes."""

    class EventType(models.TextChoices):
        PROFILE_UPDATED = "profile_updated", "Company profile updated"
        EVIDENCE_UPLOADED = "evidence_uploaded", "Company evidence uploaded"
        EVIDENCE_VERIFIED = "evidence_verified", "Company evidence verified"
        EVIDENCE_REOPENED = "evidence_reopened", "Company evidence verification reopened"

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="activities"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="organization_activity_events",
    )
    event_type = models.CharField(max_length=32, choices=EventType.choices)
    summary = models.CharField(max_length=300)
    details = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(
                fields=("organization", "-created_at"),
                name="org_activity_timeline_idx",
            )
        ]

    def __str__(self):
        return f"{self.get_event_type_display()}: {self.summary}"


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
