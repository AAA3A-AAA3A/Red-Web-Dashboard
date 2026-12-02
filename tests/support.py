"""A fully wired dashboard app (with a faked bot RPC) shared by the form and page tests.

`reddash.app.base.routes` binds the application singleton when it is first imported, so there
must be exactly one app for the modules that use it. `use_app()` points `reddash.app.utils` (whose
helpers read their own module-level `app`) back at this app, because other test modules create
their own apps at import time.
"""

import copy
import datetime as dt
import re
import time
import unittest
from contextlib import contextmanager
from importlib import import_module
from unittest.mock import patch

from reddash.app import FlaskApp
from reddash.app import utils as dashboard_utils
from reddash.app.utils import (
    User,
    add_constants,
    apply_themes,
    initialize_babel,
    register_extensions,
)

OWNER_ID = 999

SIDENAV = [
    {"pos": 1, "name": "builtin-home", "icon": "ni ni-atom", "route": "base_blueprint.index"},
    {"pos": 2, "name": "builtin-commands", "icon": "ni", "route": "base_blueprint.commands"},
    {"pos": 3, "name": "builtin-dashboard", "icon": "ni", "route": "base_blueprint.dashboard"},
    {
        "pos": 4,
        "name": "builtin-third_parties",
        "icon": "ni",
        "route": "third_parties_blueprint.third_parties",
    },
    {"pos": 5, "name": "builtin-admin", "icon": "ni", "route": "base_blueprint.admin"},
    {
        "pos": 6,
        "name": "builtin-cog-management",
        "icon": "ni",
        "route": "base_blueprint.cog_management",
    },
    {"pos": 7, "name": "builtin-credits", "icon": "ni", "route": "base_blueprint.credits"},
    {"pos": 8, "name": "builtin-login", "icon": "ni", "route": "login_blueprint.login"},
    {"pos": 9, "name": "builtin-logout", "icon": "ni", "route": "login_blueprint.logout"},
]
for _item in SIDENAV:
    _item.update(
        session=_item["name"] in {"builtin-dashboard", "builtin-admin", "builtin-logout"} or None,
        owner=_item["name"] in {"builtin-admin", "builtin-cog-management"},
        locked=True,
        hidden=False,
    )


def initial_data():
    return {
        "core": {
            "allow_unsecure_http_requests": True,
            "redirect_uri": "",
            "blacklisted_ips": [],
            "secret": "oauth-secret",
        },
        "disabled_third_parties": [],
        "custom_pages": [{"title": "Rules", "content": "# Rules", "url": "rules"}],
        "ui": {
            "meta": {
                "title": "Test Dashboard",
                "icon": "",
                "website_description": "",
                "description": "",
                "support_server": "",
                "default_color": "success",
                "default_background_theme": "white",
                "default_sidenav_theme": "white",
            },
            "sidenav": copy.deepcopy(SIDENAV),
        },
    }


def command(name, privilege_level="NONE", description="A command.", subs=()):
    """A command, shaped like the bot's `get_commands` RPC reply."""
    return {
        "name": name,
        "signature": "",
        "short_description": description.split(".")[0],
        "description": description,
        "aliases": [],
        "privilege_level": privilege_level,
        "user_permissions": None,
        "subs": list(subs),
    }


def initial_variables():
    return {
        "bot": {
            "name": "TestBot",
            "id": 1,
            "application_id": 1,
            "info": "info",
            "profile_description": "A bot",
            "prefixes": ["."],
            "owner_ids": [OWNER_ID],
            "owner": "Owner",
            "avatar": "https://example.com/avatar.png",
            "default_avatar": "https://example.com/default.png",
            "is_verified": False,
            "invite_url": "https://example.com/invite",
            "invite_public": True,
            "blacklisted_users": [],
        },
        "stats": {
            "guilds": 3,
            "text": 10,
            "voice": 4,
            "categories": 2,
            "users": 100,
            "uptime": int(time.time()) - 3 * 86400,
        },
        "constants": {
            "MIN_PREFIX_LENGTH": 1,
            "MAX_PREFIX_LENGTH": 10,
            "MAX_DISCORD_PERMISSIONS_VALUE": 2**50,
        },
        "third_parties": {"alpha": {}, "beta": {}, "gamma": {}},
        "commands": {
            "Core": {
                "name": "Core",
                "description": "Core commands.",
                "author": "Cog Creators",
                "repo": "https://github.com/Cog-Creators/Red-DiscordBot",
                "commands": [
                    command(
                        "ping",
                        description="Pong. **Bold** <script>alert(1)</script>",
                        subs=[command("ping extra")],
                    ),
                    command("shutdown", privilege_level="BOT_OWNER"),
                ],
            },
        },
    }


def dashboard_settings(**overrides):
    return {
        "status": 0,
        "title": None,
        "icon": None,
        "website_description": None,
        "description": None,
        "support_server": None,
        "default_color": "info",
        "default_background_theme": "dark",
        "default_sidenav_theme": "white",
        "disabled_third_parties": ["beta"],
        **overrides,
    }


def bot_settings(**overrides):
    return {
        "status": 0,
        "prefixes": ["."],
        "invoke_error_msg": None,
        "disabled_commands": ["ping"],
        "disabled_command_msg": "",
        "description": "",
        "custom_info": "",
        "embeds": True,
        "color": "#FF0000",
        "fuzzy": False,
        "use_buttons": False,
        "invite_public": True,
        "invite_commands_scope": True,
        "invite_perms": 8,
        "locale": "en-US",
        "regional_format": None,
        **overrides,
    }


def guild_settings():
    return {
        "roles": [
            {"id": 1, "name": "@everyone"},
            {"id": 2, "name": "Admins"},
            {"id": 3, "name": "Mods"},
        ],
        "settings": {
            "edit_permission": True,
            "bot_nickname": None,
            "prefixes": ["."],
            "admin_roles": [{"id": 2}],
            "mod_roles": [{"id": 3}],
            "ignored": False,
            "disabled_commands": ["ping"],
            "embeds": True,
            "use_bot_color": False,
            "fuzzy": False,
            "delete_delay": -1,
            "locale": "en-US",
            "regional_format": None,
        },
    }


app = FlaskApp()
app.config.update(TESTING=True, SECRET_KEY="test-session-key")
app.secret_key = b"s" * 32
app.jwt_secret_key = b"j" * 32
app.config["LAUNCH"] = app.config["LAST_RPC_EVENT"] = dt.datetime.now(tz=dt.timezone.utc)
app.data = initial_data()
app.variables = initial_variables()
register_extensions(app)
for _name in ("base", "login"):
    # The third-party blueprint is left out: its module binds the app that exists when it is
    # imported, and `test_third_party_security` builds its own.
    app.register_blueprint(import_module(f"reddash.app.{_name}.routes").blueprint)
apply_themes(app)
add_constants(app)
initialize_babel(app)

from reddash.app.base import routes  # noqa: E402


@app.route("/__test_login")
def _test_login():
    from flask_login import login_user

    login_user(User.USERS.get(OWNER_ID) or User(OWNER_ID, "Owner"))
    return "ok"


class FakeBot:
    """Stands in for the bot behind `get_result`: replies per RPC method and records calls."""

    def __init__(self):
        self.replies = {}
        self.calls = []

    def reset(self):
        self.calls.clear()
        self.replies = {
            "DASHBOARDRPC__GET_DASHBOARD_SETTINGS": dashboard_settings(),
            "DASHBOARDRPC__GET_BOT_SETTINGS": bot_settings(),
        }

    async def get_result(self, _app, request, **_kwargs):
        # Copy, because the routes keep mutating the payload after the call.
        self.calls.append(copy.deepcopy(request))
        return self.replies.get(request["method"], {"status": 0})

    def sent(self, method):
        return [call["params"] for call in self.calls if call["method"] == method]


bot = FakeBot()


class AppTestCase(unittest.TestCase):
    """Runs each test against `app` with fresh data, a fake bot and no leaked globals."""

    def setUp(self):
        for patcher in (
            patch.object(dashboard_utils, "app", app),
            patch.object(routes, "get_result", bot.get_result),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        app.data = initial_data()
        app.variables = initial_variables()
        app.locked = False
        User.USERS.clear()
        bot.reset()
        self.bot = bot
        self.client = app.test_client()

    def login(self):
        self.assertEqual(self.client.get("/__test_login").status_code, 200)


OPTION = re.compile(r"<option\b([^>]*)>(.*?)</option>", re.DOTALL)


def options(html: str) -> list[tuple[str, str, bool]]:
    """Return `(value, label, selected)` for every `<option>` in `html`."""
    found = []
    for attrs, label in OPTION.findall(str(html)):
        value = re.search(r'value="([^"]*)"', attrs)
        found.append((value.group(1) if value else "", label, "selected" in attrs))
    return found


def selected(html: str) -> list[str]:
    return [value for value, _, is_selected in options(html) if is_selected]


def csrf_tokens(html: str) -> dict[str, str]:
    """All hidden CSRF inputs on a page, by field name."""
    return dict(re.findall(r'name="([^"]*csrf_token)"[^>]*value="([^"]*)"', html))


@contextmanager
def timezone(name: str):
    """Run with the process timezone set to `name` where the platform allows it."""
    import os

    if not hasattr(time, "tzset"):  # Windows: the machine's own timezone applies.
        yield
        return
    previous = os.environ.get("TZ")
    os.environ["TZ"] = name
    time.tzset()
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("TZ", None)
        else:
            os.environ["TZ"] = previous
        time.tzset()
