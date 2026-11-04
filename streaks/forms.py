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
        for field in self.fields.values():
            box = isinstance(field.widget, forms.CheckboxInput)
            field.widget.attrs["class"] = "set-check-box" if box else "set-input"

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if not text:
            raise forms.ValidationError("Pick an emoji.")
        return text
