import json

from django.test import SimpleTestCase

from inbox import cookies

SID = "a1b2c3d4e5f6a7b8c9d0a1b2c3d4"  # 28 chars, fake
NOW = 1_800_000_000


def names(state):
    return {c["name"]: c for c in state["cookies"]}


class ParsePasteTests(SimpleTestCase):
    def test_bare_sessionid(self):
        state = cookies.parse_paste(f"  {SID}\n", now=NOW)
        cookie = names(state)["sessionid"]
        self.assertEqual(cookie["value"], SID)
        self.assertEqual(cookie["domain"], ".tiktok.com")
        self.assertEqual(cookie["path"], "/")
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httpOnly"])
        self.assertEqual(cookie["sameSite"], "None")
        self.assertGreater(cookie["expires"], NOW + 300 * 24 * 3600)
        self.assertEqual(state["origins"], [])

    def test_cookie_header_with_and_without_prefix(self):
        for text in (
            f"sessionid={SID}; tt_chain_token=abc123; ",
            f"Cookie: sessionid={SID}; tt_chain_token=abc123",
            f"cookie:sessionid={SID};tt_chain_token=abc123",
        ):
            got = names(cookies.parse_paste(text))
            self.assertEqual(got["sessionid"]["value"], SID)
            self.assertEqual(got["tt_chain_token"]["value"], "abc123")
            self.assertFalse(got["tt_chain_token"]["httpOnly"])
            self.assertEqual(got["tt_chain_token"]["sameSite"], "Lax")

    def test_session_json_is_passed_through(self):
        raw = json.dumps(
            {"cookies": [{"name": "sessionid", "domain": ".tiktok.com", "value": "x"}]}
        )
        state = cookies.parse_paste(raw)
        self.assertEqual(state["cookies"][0]["name"], "sessionid")

    def test_bad_json_is_refused(self):
        with self.assertRaises(ValueError):
            cookies.parse_paste('{"cookies": 3}')
        with self.assertRaises(ValueError):
            cookies.parse_paste("{not json")

    def test_empty_is_refused(self):
        for text in ("", "   \n ", None):
            with self.assertRaises(ValueError):
                cookies.parse_paste(text)

    def test_too_long_is_refused(self):
        with self.assertRaises(ValueError):
            cookies.parse_paste("a" * (cookies.MAX_PASTE_CHARS + 1))

    def test_sessionid_shape(self):
        for bad in (
            "short",
            "a" * 19,
            "a" * 201,
            "has space in it aaaaaaaaaaaaaaaa",
            "bad/char+aaaaaaaaaaaaaaaaaaaa",
        ):
            with self.assertRaises(ValueError, msg=bad):
                cookies.parse_paste(bad)
        cookies.parse_paste("a" * 20)
        cookies.parse_paste("a" * 200)
        cookies.parse_paste("A%2B.-_" + "z" * 15)

    def test_header_without_sessionid_is_refused(self):
        with self.assertRaises(ValueError):
            cookies.parse_paste("tt_chain_token=abc; other=1")

    def test_newline_inside_a_value_is_refused(self):
        for text in (f"{SID[:10]}\n{SID[10:]}", f"a=b\nc=d; sessionid={SID}"):
            with self.assertRaises(ValueError, msg=repr(text)):
                cookies.parse_paste(text)

    def test_odd_cookie_names_are_ignored(self):
        got = names(
            cookies.parse_paste(f"bad name=1; ev!l=2; {'n' * 65}=3; sessionid={SID}")
        )
        self.assertEqual(set(got), {"sessionid"})

    def test_error_never_repeats_the_paste(self):
        secret = "SECRETVALUE-0123456789-SECRETVALUE"
        for text in (secret + " nope", f"x={secret}", secret + "\n" + secret):
            try:
                cookies.parse_paste(text)
            except ValueError as exc:
                self.assertNotIn("SECRETVALUE", str(exc))

    def test_mask_shows_four_characters(self):
        self.assertEqual(cookies.mask(SID), "…" + SID[-4:])
        self.assertEqual(cookies.mask("short"), "")
