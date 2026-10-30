from django import forms


class SessionUploadForm(forms.Form):
    session = forms.FileField(label="Saved TikTok session (tiktok-session.json)")

    def clean_session(self):
        upload = self.cleaned_data["session"]
        if upload.size > 1024 * 1024:
            raise forms.ValidationError("That file is too big to be a saved session.")
        try:
            return upload.read().decode("utf-8")
        except UnicodeDecodeError as exc:
            raise forms.ValidationError("That file isn't a saved session.") from exc
