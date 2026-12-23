from django import forms

from apps.organizations.models import CompanyDocument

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
            CompanyDocument.objects.filter(
                organization=organization,
                file__gt="",
            ).order_by("-created_at")
            if organization is not None
            else CompanyDocument.objects.none()
        )
        self.fields["evidence_document"].required = False
