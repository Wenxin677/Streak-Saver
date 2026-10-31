import json

from django import forms

from inbox import cookies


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


class PasteForm(forms.Form):
    """The pasted cookie. Password input and no render_value, so the secret is
    never written back into the page, even when the form has errors."""

    cookie = forms.CharField(
        label="Paste your TikTok cookie",
        strip=False,
        required=False,
        widget=forms.PasswordInput(
            render_value=False,
            attrs={
                "autocomplete": "off",
                "spellcheck": "false",
                "autocapitalize": "off",
                "placeholder": "sessionid value, cookie string, or session JSON",
            },
        ),
    )

    def clean_cookie(self):
        try:
            return json.dumps(cookies.parse_paste(self.cleaned_data["cookie"]))
        except ValueError as exc:
            raise forms.ValidationError(str(exc)) from exc
