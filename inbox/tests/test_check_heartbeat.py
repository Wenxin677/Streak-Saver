import threading
from unittest import mock

from django.core.cache import cache
from django.test import TestCase

from inbox import checks
from inbox.tests.helpers import make_account


class HeartbeatTests(TestCase):
    def setUp(self):
        self.account = make_account("hb")
        cache.clear()

    def test_beat_shortens_live_keys_and_skips_released_ones(self):
        pk = self.account.pk
        running, lock = f"inbox-test-running:{pk}", f"inbox-check:{pk}"
        cache.set(running, True, checks.MARKER_SECONDS)
        cache.set(lock, True, checks.MARKER_SECONDS)
        stop = threading.Event()
        beats = []

        def stop_after_one(_):
            beats.append(1)
            return len(beats) > 1  # one beat, then stop

        with (
            mock.patch.object(stop, "wait", stop_after_one),
            mock.patch.object(cache, "touch", wraps=cache.touch) as touch,
        ):
            checks._beat(pk, stop)
        touched = {call.args[0] for call in touch.call_args_list}
        self.assertIn(running, touched)
        self.assertIsNone(cache.get(f"streak-run:{pk}"))  # never brought back
        self.assertTrue(cache.get(running))
