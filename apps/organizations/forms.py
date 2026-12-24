import re

from django import forms
from django.core.exceptions import ValidationError
from django.utils.text import get_valid_filename

from .models import CompanyDocument, Organization, OrganizationMembership


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = (
            "name",
            "legal_name",
            "gstin",
            "pan",
            "registered_state",
            "registered_city",
            "website",
        )

    def clean_gstin(self):
        value = (self.cleaned_data.get("gstin") or "").strip().upper()
        if value and not re.fullmatch(
            r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", value
        ):
            raise ValidationError("Enter a valid 15-character GSTIN.")
        return value

    def clean_pan(self):
        value = (self.cleaned_data.get("pan") or "").strip().upper()
        if value and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", value):
            raise ValidationError("Enter a valid 10-character PAN.")
        return value

    def clean(self):
        cleaned = super().clean()
        gstin, pan = cleaned.get("gstin"), cleaned.get("pan")
        if gstin and pan and gstin[2:12] != pan:
            self.add_error(
                "gstin", "The PAN embedded in this GSTIN does not match the PAN field."
            )
        return cleaned


class OrganizationInvitationForm(forms.Form):
    email = forms.EmailField(max_length=254, label="Email address")
    role = forms.ChoiceField(label="Workspace role")

    def __init__(self, *args, allow_admin=False, **kwargs):
        super().__init__(*args, **kwargs)
        roles = [
            (OrganizationMembership.Role.MEMBER, "Member"),
            (OrganizationMembership.Role.VIEWER, "Viewer"),
        ]
        if allow_admin:
            roles.insert(0, (OrganizationMembership.Role.ADMIN, "Admin"))
        self.fields["role"].choices = roles

    def clean_email(self):
        return self.cleaned_data["email"].strip().casefold()



class CompanyDocumentUploadForm(forms.ModelForm):
    file = forms.FileField(
        widget=forms.ClearableFileInput(
            attrs={
                "class": "form-control",
                "accept": ".pdf,.png,.jpg,.jpeg",
            }
        )
    )

    class Meta:
        model = CompanyDocument
        fields = ("document_type", "file", "issued_on", "expires_on")
        widgets = {
            "document_type": forms.Select(attrs={"class": "form-control"}),
            "issued_on": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
            "expires_on": forms.DateInput(
                attrs={"class": "form-control", "type": "date"}
            ),
        }

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError("Files must be 10 MB or smaller.")

        raw_name = str(uploaded.name).replace("\\", "/").rsplit("/", 1)[-1]
        safe_name = get_valid_filename(raw_name)
        if not safe_name or len(safe_name) > 255:
            raise ValidationError("Use a valid filename under 256 characters.")

        extension = safe_name.rsplit(".", 1)[-1].lower() if "." in safe_name else ""
        signature = uploaded.read(16)
        uploaded.seek(0)
        valid_file = (
            (extension == "pdf" and signature.startswith(b"%PDF-"))
            or (extension == "png" and signature.startswith(b"\x89PNG\r\n\x1a\n"))
            or (
                extension in {"jpg", "jpeg"}
                and signature.startswith(b"\xff\xd8\xff")
            )
        )
        if not valid_file:
            raise ValidationError("Upload a valid PDF, PNG or JPEG document.")

        uploaded.name = safe_name
        return uploaded

    def clean(self):
        cleaned_data = super().clean()
        issued_on = cleaned_data.get("issued_on")
        expires_on = cleaned_data.get("expires_on")
        if issued_on and expires_on and expires_on < issued_on:
            self.add_error(
                "expires_on",
                "The expiry date cannot be earlier than the issue date.",
            )
        return cleaned_data
