"""Timer for the free plan: a protected endpoint an outside clock calls.

A free web service sleeps and there is no worker, so something outside (a
GitHub Actions schedule, cron-job.org) POSTs here every few minutes. The call
starts `services.run_all` in a background thread and answers at once; run_all
keeps every rule (enabled schedules only, after the set time, once a day,
backoff, one run per account), so calling it often is safe.

The answer never says anything about accounts, chats or errors.

Tests replace `launcher` with a function that calls `execute` at once.
"""

import hmac
import logging
import threading

from django.conf import settings
from django.db import connection
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from core.limits import one_at_a_time
from streaks import services

log = logging.getLogger(__name__)

MIN_SECRET_LENGTH = 32
PREFIX = "Bearer "


def _secret():
    """The configured secret, or None when the endpoint is not switched on."""
    secret = settings.CRON_SECRET
    if not secret:
        return None
    if len(secret) < MIN_SECRET_LENGTH:
        log.warning(
            "CRON_SECRET is shorter than %d characters; ignored", MIN_SECRET_LENGTH
        )
        return None
    return secret


def _authorized(request, secret):
    header = request.headers.get("Authorization", "")
    if not header.startswith(PREFIX):
        return False
    given = header[len(PREFIX) :].encode()
    return hmac.compare_digest(given, secret.encode())


@csrf_exempt
def cron_run(request):
    secret = _secret()
    if secret is None:
        raise Http404
    if request.method != "POST":
        return HttpResponse(status=405, headers={"Allow": "POST"})
    if not _authorized(request, secret):
        return HttpResponse(status=403)
    if not settings.SCHEDULE_ENABLED:
        return JsonResponse({"started": False, "reason": "schedule is off"})
    launcher()
    return JsonResponse({"started": True}, status=202)


def execute():
    """Run every due schedule unless another cron run is still going."""
    with one_at_a_time("cron-run", services.RUN_LOCK_SECONDS) as got:
        if not got:
            return
        try:
            services.run_all()
        except Exception:  # noqa: BLE001 - the thread must not die silently
            log.exception("Cron run failed")


def _in_thread():
    def target():
        try:
            execute()
        finally:
            connection.close()  # this thread's own database connection

    threading.Thread(target=target, name="cron-run", daemon=True).start()


launcher = _in_thread
