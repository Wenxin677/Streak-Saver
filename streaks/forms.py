import zoneinfo

from django import forms

from streaks.models import Schedule

TIMEZONES = [(tz, tz) for tz in sorted(zoneinfo.available_timezones())]


class ScheduleForm(forms.ModelForm):
    timezone = forms.ChoiceField(choices=TIMEZONES)
    send_time = forms.TimeField(
        widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"),
        input_formats=["%H:%M", "%H:%M:%S"],
        label="Send at",
    )

    class Meta:
        model = Schedule
        fields = ["enabled", "send_time", "timezone", "kind", "text", "emoji_fallback"]
        labels = {
            "enabled": "Auto-reply is on",
            "kind": "Send a",
            "text": "Emoji",
            "emoji_fallback": "If the sticker fails, send the emoji instead",
        }

    def clean_text(self):
        text = self.cleaned_data["text"].strip()
        if not text:
            raise forms.ValidationError("Pick an emoji.")
        return text
