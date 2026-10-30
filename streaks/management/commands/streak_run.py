"""Run the auto-reply: check the inbox and send the daily message at the set time.

    uv run python manage.py streak_run            # every 60 s until stopped
    uv run python manage.py streak_run --once     # one round, then exit

Keep it running all day (on Render: the worker service in render.yaml).
"""

import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from streaks import services

log = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Send the daily streak message when the set time comes."

    def add_arguments(self, parser):
        parser.add_argument(
            "--every", type=int, default=60, help="Seconds between rounds."
        )
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, every, once, **options):
        if once:
            self.stdout.write(f"{len(services.run_all())} message(s) sent.")
            return
        self.stdout.write(f"Checking every {every} s. Ctrl+C to stop.")
        try:
            while True:
                close_old_connections()
                try:
                    made = services.run_all()
                except Exception:  # noqa: BLE001 - one bad round must not stop the loop
                    log.exception("Streak round failed")
                else:
                    if made:
                        log.info("Streak round: %s message(s)", len(made))
                time.sleep(max(every, 15))
        except KeyboardInterrupt:
            self.stdout.write("Stopped.")
