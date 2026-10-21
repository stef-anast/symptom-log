from datetime import UTC, datetime, time, timedelta

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.utils import timezone

from .models import SymptomEntry


class RegistrationForm(UserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["password1"].widget.attrs["autocomplete"] = "new-password"
        self.fields["password2"].widget.attrs["autocomplete"] = "new-password"


class LoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs["class"] = "form-control"
        self.fields["username"].widget.attrs["autocomplete"] = "username"
        self.fields["password"].widget.attrs["autocomplete"] = "current-password"


class SymptomEntryForm(forms.ModelForm):
    class Meta:
        model = SymptomEntry
        fields = ["symptom_name", "severity", "recorded_at", "notes"]
        labels = {"recorded_at": "Recorded date and time"}
        help_texts = {"notes": "Optional. Up to 2,000 characters."}
        widgets = {
            "symptom_name": forms.TextInput(attrs={"class": "form-control"}),
            "severity": forms.NumberInput(
                attrs={"class": "form-control", "min": 1, "max": 10, "step": 1}
            ),
            "recorded_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M:%S",
                attrs={"class": "form-control", "type": "datetime-local", "step": 1},
            ),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 4}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["recorded_at"].help_text = (
            f"Timezone: {timezone.get_current_timezone_name()}."
        )


class DateRangeForm(forms.Form):
    start_date = forms.DateField(
        label="From date",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"class": "form-control", "type": "date"}
        ),
    )
    end_date = forms.DateField(
        label="Through date",
        required=False,
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d", attrs={"class": "form-control", "type": "date"}
        ),
    )

    def clean(self):
        cleaned_data = super().clean()
        start = cleaned_data.get("start_date")
        end = cleaned_data.get("end_date")
        if start and end and start > end:
            raise forms.ValidationError(
                "The end date must be on or after the start date."
            )

        try:
            if start:
                cleaned_data["start_at"] = timezone.make_aware(
                    datetime.combine(start, time.min)
                ).astimezone(UTC)
            if end:
                cleaned_data["end_before"] = timezone.make_aware(
                    datetime.combine(end + timedelta(days=1), time.min)
                ).astimezone(UTC)
        except OverflowError:
            raise forms.ValidationError("Choose dates within the supported range.")

        return cleaned_data
