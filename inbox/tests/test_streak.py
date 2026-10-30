from django.test import SimpleTestCase

from inbox.streak import parse_badge

FLAME = "\U0001f525"


class ParseBadgeTests(SimpleTestCase):
    def test_flame_then_number(self):
        self.assertEqual(parse_badge(f"{FLAME} 12"), 12)
        self.assertEqual(parse_badge(f"{FLAME}12"), 12)

    def test_number_then_flame(self):
        self.assertEqual(parse_badge(f"12 {FLAME}"), 12)

    def test_whitespace_is_ignored(self):
        self.assertEqual(parse_badge(f"  {FLAME}  3 \n"), 3)

    def test_no_badge_is_zero(self):
        for text in ("", None, "12", FLAME, "hello"):
            with self.subTest(text=text):
                self.assertEqual(parse_badge(text), 0)

    def test_text_around_the_badge_is_not_a_badge(self):
        # A message that merely contains a flame and a number is not a streak.
        for text in (f"see you {FLAME} 99", f"{FLAME} 99 days!", f"{FLAME} 5 6"):
            with self.subTest(text=text):
                self.assertEqual(parse_badge(text), 0)

    def test_huge_numbers_are_refused(self):
        self.assertEqual(parse_badge(f"{FLAME} 99999"), 0)
