import zoneinfo

from django import forms

from streaks.models import Schedule

TIMEZONES = [(tz, tz) for tz in sorted(zoneinfo.available_timezones())]

SEND_LABELS = {
    "kind": "Send a",
    "text": "Emoji",
    "emoji_fallback": "If the sticker fails, send the emoji instead",
}


class SendSettingsForm(forms.ModelForm):
    """What a message is: used by Send now and by the schedule alike."""

    timezone = forms.ChoiceField(
        choices=TIMEZONES,
        label="Your time zone",
        help_text="One send per chat per day, counted in this time zone.",
        widget=forms.Select(attrs={"data-detect-timezone": ""}),
    )

    class Meta:
        model = Schedule
        fields = ["timezone", "kind", "text", "emoji_fallback"]
        labels = SEND_LABELS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Only the Settings page draws this form; its classes live in settings.css.
        for name, field in self.fields.items():
            box = isinstance(field.widget, forms.CheckboxInput)
            field.widget.attrs["class"] = "set-check-box" if box else "set-input"
            # Tie the help and error text to the control (ids come from the template).
            failed = self.is_bound and name in self.errors
            described = []
            if field.help_text:
                described.append(f"id_{name}-help")
            if failed:
                described.append(f"id_{name}-error")
            if described:
                field.widget.attrs["aria-describedby"] = " ".join(described)
            else:
                field.widget.attrs.pop("aria-describedby", None)
            if failed:
                field.widget.attrs["aria-invalid"] = "true"
            else:
                field.widget.attrs.pop("aria-invalid", None)

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if not text:
            raise forms.ValidationError("Pick an emoji.")
        return text
