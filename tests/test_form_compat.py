"""Render the dashboard's select-style form fields against whatever WTForms is installed.

The dashboard patches `wtforms.Field.__init__` (see `register_extensions`) to sanitise option
labels and to pre-select the defaults that forms assign after construction. That patch used to
reach into `SelectField._choices_generator`, which WTForms 3.3 removed.

Run with: python -m unittest discover -s tests -v
"""

import re
import unittest
import warnings

import wtforms
from flask_wtf import FlaskForm
from support import (
    AppTestCase,
    app,
    bot_settings,
    dashboard_settings,
    guild_settings,
    options,
    routes,
    selected,
)

from reddash.app.utils import select_choices

try:
    from wtforms.fields.choices import SelectChoice  # WTForms >= 3.3
except ImportError:
    SelectChoice = None


class DashboardSettingsFormTests(AppTestCase):
    def build(self, **overrides):
        return routes.DashboardSettingsForm(dashboard_settings(**overrides))

    def test_form_can_be_built(self):
        # Regression: WTForms 3.3 made this raise
        # `AttributeError: 'SelectField' object has no attribute '_choices_generator'`.
        with app.test_request_context("/admin"):
            self.build()

    def test_default_is_preselected_even_though_it_is_assigned_after_init(self):
        with app.test_request_context("/admin"):
            form = self.build()
            self.assertEqual(selected(form.default_color()), ["info"])
            self.assertEqual(selected(form.default_background_theme()), ["dark"])
            self.assertEqual(selected(form.default_sidenav_theme()), ["white"])

    def test_multiple_select_preselects_every_default(self):
        with app.test_request_context("/admin"):
            form = self.build(disabled_third_parties=["alpha", "gamma"])
            self.assertEqual(selected(form.disabled_third_parties()), ["alpha", "gamma"])

    def test_multiple_select_with_no_defaults_selects_nothing(self):
        with app.test_request_context("/admin"):
            form = self.build(disabled_third_parties=[])
            self.assertEqual(selected(form.disabled_third_parties()), [])

    def test_option_labels_and_values_are_sanitised(self):
        with app.test_request_context("/admin"):
            form = self.build()
            form.disabled_third_parties.choices = [("<b>x</b>", "<script>alert(1)</script>")]
            html = form.disabled_third_parties()
            self.assertNotIn("<script>", html)
            self.assertNotIn("<b>", html)


class GenericSelectFieldTests(AppTestCase):
    """The patch applies to every select-style field, not just the ones in the built-in forms."""

    def test_select_radio_and_multiple_fields(self):
        class Demo(FlaskForm):
            select = wtforms.SelectField(choices=select_choices([("a", "A"), ("b", "B")]))
            multiple = wtforms.SelectMultipleField(
                choices=select_choices([("a", "A"), ("b", "B"), ("c", "C")]),
            )
            radio = wtforms.RadioField(choices=select_choices([("a", "A"), ("b", "B")]))

        with app.test_request_context("/"):
            form = Demo()
            form.select.default = "b"
            form.multiple.default = ["a", "c"]
            form.radio.default = "a"
            self.assertEqual(selected(form.select()), ["b"])
            self.assertEqual(selected(form.multiple()), ["a", "c"])
            # RadioField renders <input type="radio" ... checked>, not <option>.
            radios = re.findall(r"<input\b[^>]*type=\"radio\"[^>]*>", str(form.radio()))
            self.assertEqual(len(radios), 2)
            self.assertEqual(sum("checked" in r for r in radios), 1)


class DeprecationTests(AppTestCase):
    """WTForms 3.3 deprecates APIs that 3.4 removes, so the forms must not rely on them."""

    def assert_no_wtforms_deprecations(self, build):
        with app.test_request_context("/"), warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            form = build()
            for field in form:
                if isinstance(field, wtforms.SelectFieldBase):
                    str(field())
        wtforms_warnings = [
            f"{w.filename.rsplit('wtforms', 1)[-1]}: {w.message}"
            for w in caught
            if issubclass(w.category, DeprecationWarning) and "wtforms" in str(w.filename)
        ]
        self.assertEqual(wtforms_warnings, [])

    def test_dashboard_settings_form(self):
        self.assert_no_wtforms_deprecations(
            lambda: routes.DashboardSettingsForm(dashboard_settings()),
        )

    def test_guild_settings_form(self):
        self.assert_no_wtforms_deprecations(lambda: routes.GuildSettingsForm(guild_settings()))

    def test_bot_settings_form(self):
        self.assert_no_wtforms_deprecations(lambda: routes.BotSettingsForm(bot_settings()))

    @unittest.skipIf(SelectChoice is None, "WTForms < 3.3 only accepts tuples")
    def test_every_choice_is_a_select_choice(self):
        # The `choices` setter accepts tuples silently in 3.3, but 3.4 removes them.
        with app.test_request_context("/"):
            forms = (
                routes.DashboardSettingsForm(dashboard_settings()),
                routes.GuildSettingsForm(guild_settings()),
                routes.BotSettingsForm(bot_settings()),
            )
            checked = 0
            for form in forms:
                for field in form:
                    if isinstance(field, wtforms.SelectFieldBase):
                        for choice in field.choices:
                            checked += 1
                            self.assertIsInstance(choice, SelectChoice, f"{field.name}: {choice!r}")
            self.assertGreater(checked, 10)


class GuildAndBotFormTests(AppTestCase):
    def test_defaults_are_preselected(self):
        with app.test_request_context("/"):
            guild = routes.GuildSettingsForm(guild_settings())
            self.assertEqual(selected(guild.admin_roles()), ["2"])
            self.assertEqual(selected(guild.mod_roles()), ["3"])
            self.assertEqual(selected(guild.disabled_commands()), ["ping"])
            bot = routes.BotSettingsForm(bot_settings())
            # Sub-commands are listed too; owner-only commands are not.
            self.assertEqual(
                [value for value, _, _ in options(bot.disabled_commands())],
                ["ping", "ping extra"],
            )
            self.assertEqual(selected(bot.disabled_commands()), ["ping"])


if __name__ == "__main__":
    unittest.main()
