import json

from django.core.cache import cache
from django.test import TestCase, override_settings

from core import crypto
from inbox import services
from inbox.adapters import TikTokError
from inbox.adapters.base import Connector
from inbox.adapters.fake import FakeConnector
from inbox.models import Conversation
from inbox.tests.helpers import chat, make_account

KEY = "q4mVd3o6mHn2lq0kz5Bq2yWk2oYpQJm1YV7mA1rUj3g="
SESSION = {"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "value": "s"}]}


class CheckTests(TestCase):
    def test_stores_chats_and_streak_days(self):
        account = make_account()
        fake = FakeConnector([chat("@mia", 41), chat("@sam")])
        self.assertEqual(services.check(account, fake), 2)
        mia = Conversation.objects.get(account=account, handle="@mia")
        self.assertEqual(mia.streak_days, 41)
        self.assertEqual(Conversation.objects.get(handle="@sam").streak_days, 0)

    def test_second_check_updates_instead_of_duplicating(self):
        account = make_account()
        services.check(account, FakeConnector([chat("@mia", 5)]))
        services.check(account, FakeConnector([chat("@mia", 6)]))
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(Conversation.objects.get().streak_days, 6)

    def test_a_lost_streak_goes_back_to_zero(self):
        account = make_account()
        services.check(account, FakeConnector([chat("@mia", 5)]))
        services.check(account, FakeConnector([chat("@mia")]))
        self.assertEqual(Conversation.objects.get().streak_days, 0)

    def test_failure_is_recorded_on_the_account(self):
        class Broken(Connector):
            def inbox(self):
                raise TikTokError("TikTok signed you out.")

        account = make_account()
        with self.assertRaises(TikTokError):
            services.check(account, Broken())
        account.refresh_from_db()
        self.assertEqual(account.last_error, "TikTok signed you out.")

    def test_only_one_check_at_a_time(self):
        account = make_account()
        cache.add(f"inbox-check:{account.pk}", True, 60)
        with self.assertRaises(TikTokError):
            services.check(account, FakeConnector([]))


@override_settings(FIELD_ENCRYPTION_KEY=KEY)
class ConnectTests(TestCase):
    def test_session_is_stored_encrypted(self):
        account = make_account(connected=False)
        services.connect(account, json.dumps(SESSION))
        account.refresh_from_db()
        self.assertTrue(account.is_connected)
        self.assertNotIn("sessionid", account.session)
        self.assertEqual(
            json.loads(crypto.decrypt(account.session))["cookies"][0]["value"], "s"
        )

    def test_a_file_that_is_not_a_tiktok_session_is_refused(self):
        account = make_account(connected=False)
        for raw in (
            "not json",
            "[]",
            json.dumps({"cookies": []}),
            json.dumps({"cookies": [{"name": "sessionid", "domain": "evil.com"}]}),
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                services.connect(account, raw)
        account.refresh_from_db()
        self.assertFalse(account.is_connected)

    @override_settings(FIELD_ENCRYPTION_KEY="")
    def test_without_an_encryption_key_nothing_is_saved(self):
        account = make_account(connected=False)
        with self.assertRaises(TikTokError):
            services.connect(account, json.dumps(SESSION))
        account.refresh_from_db()
        self.assertEqual(account.session, "")

    def test_disconnect_deletes_the_session(self):
        account = make_account()
        services.disconnect(account)
        account.refresh_from_db()
        self.assertEqual(account.session, "")
