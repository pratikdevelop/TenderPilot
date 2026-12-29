from django import forms
from django.core.exceptions import ValidationError
from django.utils.text import get_valid_filename


class WorkspaceTenderUploadForm(forms.Form):
    title = forms.CharField(
        label="Tender title",
        max_length=500,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Enter the tender or procurement notice title",
            }
        ),
    )
    submission_deadline = forms.DateTimeField(
        label="Submission deadline",
        input_formats=("%Y-%m-%dT%H:%M",),
        widget=forms.DateTimeInput(
            format="%Y-%m-%dT%H:%M",
            attrs={"class": "form-control", "type": "datetime-local"},
        ),
    )
    file = forms.FileField(
        label="Tender PDF",
        widget=forms.FileInput(
            attrs={"class": "form-control", "accept": ".pdf,application/pdf"}
        ),
    )

    def clean_title(self):
        return self.cleaned_data["title"].strip()

    def clean_file(self):
        uploaded = self.cleaned_data["file"]
        if uploaded.size > 10 * 1024 * 1024:
            raise ValidationError("Files must be 10 MB or smaller.")

        raw_name = str(uploaded.name).replace("\\", "/").rsplit("/", 1)[-1]
        safe_name = get_valid_filename(raw_name)
        if not safe_name or len(safe_name) > 255:
            raise ValidationError("Use a valid filename under 256 characters.")

        signature = uploaded.read(16)
        uploaded.seek(0)
        if not safe_name.lower().endswith(".pdf") or not signature.startswith(b"%PDF-"):
            raise ValidationError("Upload a valid PDF document.")

        uploaded.name = safe_name
        return uploaded
