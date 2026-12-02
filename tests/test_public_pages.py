"""Render the pages anyone can open, with the helpers they rely on (Markdown, bleach, Babel).

Run with: python -m unittest discover -s tests -v
"""

import unittest

from support import AppTestCase

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120",
    "Accept-Language": "fr-FR,fr;q=0.9",
}


class PublicPageTests(AppTestCase):
    def get(self, path, **kwargs):
        return self.client.get(path, headers=HEADERS, **kwargs)

    def test_pages_render(self):
        for path in ("/", "/commands", "/credits", "/login", "/custom-page/rules"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path).status_code, 200)

    def test_unknown_pages_are_404(self):
        self.assertEqual(self.get("/no-such-page").status_code, 404)

    def test_commands_page_lists_commands_and_sanitises_descriptions(self):
        html = self.get("/commands").get_data(as_text=True)
        self.assertIn("ping", html)
        self.assertNotIn(
            "<script>alert(1)</script>", html
        )  # Descriptions are Markdown, minus scripts.
        self.assertNotIn("shutdown", html)  # Owner-only commands stay hidden.

    def test_custom_page_markdown_is_rendered(self):
        html = self.get("/custom-page/rules").get_data(as_text=True)
        self.assertIn("<h1>Rules</h1>", html)

    def test_language_can_be_picked_with_a_fuzzy_code(self):
        # `lang_code` is matched against the supported locales with fuzzywuzzy.
        self.assertEqual(self.get("/?lang_code=de").status_code, 200)
        with self.client.session_transaction() as session:
            self.assertEqual(session["lang_code"], "de-DE")


if __name__ == "__main__":
    unittest.main()
