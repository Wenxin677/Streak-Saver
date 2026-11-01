from django.test import SimpleTestCase

from inbox.adapters.browser import user_agent


class UserAgentTests(SimpleTestCase):
    def test_names_the_real_build_and_hides_the_headless_marker(self):
        ua = user_agent("131.0.6778.33")
        self.assertIn("Chrome/131.0.6778.33", ua)
        self.assertNotIn("Headless", ua)
