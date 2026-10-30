"""Save the TikTok Messages page (HTML and a screenshot) for fixing selectors.

    uv run python manage.py tiktok_snapshot --user <username>

The HTML holds your chat names and messages: keep it private.
"""

import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from core import crypto
from inbox.adapters.browser import BrowserConnector
from inbox.models import TikTokAccount


class Command(BaseCommand):
    help = "Save the Messages page as HTML and PNG to tune inbox/adapters/selectors.py."

    def add_arguments(self, parser):
        parser.add_argument("--user", required=True)
        parser.add_argument("--out", default="snapshot")

    def handle(self, *args, user, out, **options):
        account = TikTokAccount.objects.filter(
            owner=get_user_model().objects.filter(username=user).first()
        ).first()
        if account is None or not account.is_connected:
            raise CommandError("That user has not connected TikTok.")
        connector = BrowserConnector(json.loads(crypto.decrypt(account.session)))
        try:
            html, png = connector.snapshot()
        finally:
            connector.close()
        Path(f"{out}.html").write_text(html, encoding="utf-8")
        Path(f"{out}.png").write_bytes(png)
        self.stdout.write(f"Saved {out}.html and {out}.png")
