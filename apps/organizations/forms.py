from django import forms

from .models import Organization, OrganizationMembership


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
