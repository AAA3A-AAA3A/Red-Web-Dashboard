"""Drive the owner-only `/admin` page end to end with a faked bot RPC.

Covers rendering every tab and saving every form, i.e. the request paths that touch WTForms,
Flask-Login, Flask-WTF's CSRF protection, Jinja and the other libraries the page is built from.

Run with: python -m unittest discover -s tests -v
"""

import unittest

from support import AppTestCase, app, csrf_tokens, timezone

ADMIN_TABS = ("/admin", "/admin/dashboard-settings", "/admin/bot-settings", "/admin/custom-pages")


class AdminPageTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.login()

    def post(self, prefix, data, entries=0):
        """Submit one admin form, the way the browser would: its fields, plus CSRF tokens."""
        page = self.client.get("/admin").get_data(as_text=True)
        tokens = csrf_tokens(page)
        form = {f"{prefix}{name}": value for name, value in data.items()}
        form[f"{prefix}csrf_token"] = tokens[f"{prefix}csrf_token"]
        for index in range(entries):  # Every `FieldList` entry carries its own token.
            form[f"{prefix}custom_pages-{index}-csrf_token"] = tokens[f"{prefix}csrf_token"]
        return self.client.post("/admin", data=form)

    def test_owner_sees_every_tab(self):
        for path in ADMIN_TABS:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_anonymous_visitors_are_sent_to_login(self):
        response = app.test_client().get("/admin")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_non_owner_is_forbidden(self):
        app.variables["bot"]["owner_ids"] = [1234]
        self.assertEqual(self.client.get("/admin").status_code, 403)

    def test_settings_forms_show_the_bots_current_values(self):
        html = self.client.get("/admin").get_data(as_text=True)
        self.assertIn("Rules", html)  # The existing custom page.
        # Select fields come back with the stored values selected.
        self.assertIn('id="dashboard_settings_form_default_color"', html)
        self.assertRegex(
            html, r'<option[^>]*selected[^>]*value="info"|<option[^>]*value="info"[^>]*selected'
        )
        self.assertRegex(
            html, r'<option[^>]*selected[^>]*value="beta"|<option[^>]*value="beta"[^>]*selected'
        )

    def test_saving_dashboard_settings(self):
        response = self.post(
            "dashboard_settings_form_",
            {
                "title": "My Dashboard",
                "icon": "",
                "website_description": "",
                "description": "About",
                "support_server": "",
                "default_color": "primary",
                "default_background_theme": "dark",
                "default_sidenav_theme": "white",
                "disabled_third_parties": ["alpha", "beta"],
                "submit": "y",
            },
        )
        self.assertEqual(response.status_code, 302)
        ((user_id, saved),) = self.bot.sent("DASHBOARDRPC__SET_DASHBOARD_SETTINGS")
        self.assertEqual(user_id, 999)
        self.assertEqual(
            saved,
            {
                "title": "My Dashboard",
                "icon": None,
                "website_description": None,
                "description": "About",
                "support_server": None,
                "default_color": "primary",
                "default_background_theme": "dark",
                "default_sidenav_theme": "white",
                "disabled_third_parties": ["alpha", "beta"],
            },
        )

    def test_saving_bot_settings(self):
        response = self.post(
            "bot_settings_form_",
            {
                "prefixes": ".;;|;;!",
                "invoke_error_msg": "",
                "disabled_commands": ["ping", "ping extra"],
                "disabled_command_msg": "",
                "description": "A bot",
                "custom_info": "",
                "embeds": "y",
                "color": "#00FF00",
                "invite_perms": "8",
                "locale": "en-US",
                "regional_format": "",
                "submit": "y",
            },
        )
        self.assertEqual(response.status_code, 302)
        ((_, saved),) = self.bot.sent("DASHBOARDRPC__SET_BOT_SETTINGS")
        self.assertEqual(saved["prefixes"], [".", "!"])
        self.assertEqual(saved["disabled_commands"], ["ping", "ping extra"])
        self.assertEqual(saved["color"], "#00FF00")
        self.assertIs(saved["embeds"], True)
        self.assertIs(saved["fuzzy"], False)
        self.assertEqual(saved["invite_perms"], 8)

    def test_saving_custom_pages(self):
        response = self.post(
            "custom_pages_form_",
            {
                "custom_pages-0-title": "Rules",
                "custom_pages-0-content": "# Be nice",
                "custom_pages-1-title": "FAQ",
                "custom_pages-1-content": "Ask away",
                "submit": "y",
            },
            entries=2,
        )
        self.assertEqual(response.status_code, 302)
        ((_, pages),) = self.bot.sent("DASHBOARDRPC__SET_CUSTOM_PAGES")
        self.assertEqual(
            pages,
            [
                {"title": "Rules", "content": "# Be nice", "url": "rules"},
                {"title": "FAQ", "content": "Ask away", "url": "faq"},
            ],
        )

    def test_posting_without_a_csrf_token_is_rejected(self):
        response = self.client.post(
            "/admin",
            data={"dashboard_settings_form_title": "x", "dashboard_settings_form_submit": "y"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.bot.sent("DASHBOARDRPC__SET_DASHBOARD_SETTINGS"), [])

    def test_invalid_input_is_not_sent_to_the_bot(self):
        response = self.post(
            "bot_settings_form_",
            {"prefixes": "", "locale": "en-US", "invite_perms": "8", "submit": "y"},
        )
        self.assertEqual(response.status_code, 200)  # Re-rendered with an error, not saved.
        self.assertEqual(self.bot.sent("DASHBOARDRPC__SET_BOT_SETTINGS"), [])


class UptimeTests(AppTestCase):
    """The uptime shown in the page chrome must not depend on the server's timezone."""

    def uptime_text(self):
        with app.test_request_context("/"):
            context = {}
            app.update_template_context(context)
        return context["variables"]["stats"]["uptime_timedelta"]

    def test_uptime_is_correct_in_a_non_utc_timezone(self):
        with timezone("Australia/Adelaide"):
            self.assertEqual(self.uptime_text(), "3 days")

    def test_uptime_is_correct_in_utc(self):
        with timezone("UTC"):
            self.assertEqual(self.uptime_text(), "3 days")


if __name__ == "__main__":
    unittest.main()
