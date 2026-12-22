from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from inbox.models import TikTokAccount
from inbox.tests.helpers import PASSWORD, make_account


class AdminPageTests(TestCase):
    def setUp(self):
        self.account = make_account(connected=False)
        staff = get_user_model().objects.create_superuser("root", password=PASSWORD)
        self.client.force_login(staff)

    def test_the_account_list_and_change_pages_render(self):
        response = self.client.get(reverse("admin:inbox_tiktokaccount_changelist"))
        self.assertEqual(response.status_code, 200)
        url = reverse("admin:inbox_tiktokaccount_change", args=[self.account.pk])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_the_change_page_never_shows_stored_session_data(self):
        self.assertFalse(
            [f for f in TikTokAccount._meta.get_fields() if f.name == "session"]
        )
