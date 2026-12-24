from django import forms

from .models import Bid


class BidUpdateForm(forms.ModelForm):
    class Meta:
        model = Bid
        fields = (
            "decision",
            "status",
            "internal_reference",
            "bid_amount",
            "decision_notes",
        )
        widgets = {
            "decision": forms.Select(attrs={"class": "form-control"}),
            "status": forms.Select(attrs={"class": "form-control"}),
            "internal_reference": forms.TextInput(
                attrs={"class": "form-control", "placeholder": "e.g. TP-2026-014"}
            ),
            "bid_amount": forms.NumberInput(
                attrs={"class": "form-control", "step": "0.01", "min": "0", "placeholder": "0.00"}
            ),
            "decision_notes": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 4,
                    "placeholder": "Capture the rationale, owners and next steps...",
                }
            ),
        }
        labels = {
            "decision": "Bid decision",
            "status": "Pipeline stage",
            "internal_reference": "Internal reference",
            "bid_amount": "Proposed bid amount (INR)",
            "decision_notes": "Internal notes",
        }

    def clean_bid_amount(self):
        amount = self.cleaned_data.get("bid_amount")
        if amount is not None and amount < 0:
            raise forms.ValidationError("Enter an amount greater than or equal to zero.")
        return amount
