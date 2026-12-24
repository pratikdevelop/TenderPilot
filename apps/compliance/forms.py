from django import forms
from django.contrib.auth import get_user_model
from django.db.models import Q

from apps.organizations.models import CompanyDocument, OrganizationMembership

from .models import ComplianceItem


class ComplianceItemUpdateForm(forms.ModelForm):
    class Meta:
        model = ComplianceItem
        fields = ("status", "evidence_document")
        widgets = {
            "status": forms.Select(attrs={"class": "form-control"}),
            "evidence_document": forms.Select(attrs={"class": "form-control"}),
        }
        labels = {
            "status": "Requirement status",
            "evidence_document": "Supporting company document",
        }

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["evidence_document"].queryset = (
            CompanyDocument.objects.filter(organization=organization, file__gt="")
            .order_by("-created_at")
            if organization is not None else CompanyDocument.objects.none()
        )
        self.fields["evidence_document"].required = False


class ComplianceAssignmentForm(forms.Form):
    assigned_to = forms.ModelChoiceField(
        queryset=get_user_model().objects.none(),
        required=False,
        empty_label="Unassigned",
        label="Reviewer",
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    def __init__(self, *args, organization=None, **kwargs):
        super().__init__(*args, **kwargs)
        if organization is None:
            return
        membership_roles = (
            OrganizationMembership.Role.ADMIN,
            OrganizationMembership.Role.MEMBER,
        )
        self.fields["assigned_to"].queryset = (
            get_user_model().objects.filter(
                Q(pk=organization.owner_id)
                | Q(
                    organization_memberships__organization=organization,
                    organization_memberships__role__in=membership_roles,
                )
            ).distinct().order_by("first_name", "last_name", "email", "username")
        )
