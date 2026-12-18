"""Offline tests against Hermes's actual plugin loader, registry and credential pool."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class ProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        home = Path(cls.enterClassContext(tempfile.TemporaryDirectory()))
        cls.enterClassContext(patch.dict(os.environ, HERMES_HOME=str(home)))
        dest = home / "plugins/model-providers/omp-pass"
        dest.mkdir(parents=True)
        for filename in ("__init__.py", "plugin.yaml"):
            shutil.copy(ROOT / filename, dest)

        from hermes_constants import get_hermes_home
        from providers import get_provider_profile

        if get_hermes_home().resolve() != home.resolve():
            raise RuntimeError("Run this suite in a fresh Python process")
        cls.profile = get_provider_profile("omp-pass")
        cls.plugin = sys.modules[type(cls.profile).__module__]

    def setUp(self):
        self.http = self.enterContext(patch.object(self.plugin, "open_credentialed_url"))
        self.http.side_effect = AssertionError("Unexpected Stencil request")

    def respond(self, payload):
        self.http.side_effect = None
        self.http.return_value = io.BytesIO(json.dumps(payload).encode())

    def test_registration_and_offline_picker(self):
        from hermes_cli.models import get_default_model_for_provider, provider_model_ids
        from providers import get_provider_profile

        self.assertIs(get_provider_profile("stencil"), self.profile)
        self.assertIs(get_provider_profile("omp"), self.profile)
        self.assertEqual(get_default_model_for_provider("omp-pass"), "google/gemini-4-neon")
        self.assertEqual(provider_model_ids("omp-pass"), list(self.profile.fallback_models))
        self.assertFalse(
            self.profile.model_capabilities[self.profile.default_aux_model]["supports_vision"]
        )
        self.assertTrue(
            self.profile.model_capabilities[self.profile.default_vision_model()]["supports_vision"]
        )
        self.http.assert_not_called()

    def test_browser_login_runtime_and_logout(self):
        from agent.credential_pool import load_pool
        from hermes_cli.runtime_provider import resolve_runtime_provider

        args = SimpleNamespace(provider="omp-pass")
        grant = dict(
            access_token="test-token", refresh_token="test-refresh", expires_at_ms=4_000_000_000_000
        )
        with (
            patch("hermes_cli.auth_oauth_pkce_plugin.login", return_value=grant) as login,
            redirect_stdout(io.StringIO()),
        ):
            self.assertTrue(self.profile.auth_handler("add", args))
            config = login.call_args.args[1]
            self.assertEqual(config.client_id, "omp")
            self.assertEqual(config.authorize_url, "https://auth.stencil.so/oauth/authorize")
            self.assertEqual(config.token_url, "https://auth.stencil.so/oauth/token")
            self.assertIn("offline_access", config.scopes)
            for model, mode in (
                ("google/gemini-4-neon", "chat_completions"),
                ("anthropic/claude-haiku-5-5", "chat_completions"),
                ("deepseek/deepseek-v4.1-flash", "chat_completions"),
                ("openai/gpt-6-luna", "codex_responses"),
            ):
                with self.subTest(model=model):
                    runtime = resolve_runtime_provider(requested="omp-pass", target_model=model)
                    self.assertEqual(runtime["api_mode"], mode)
                    self.assertEqual(runtime["api_key"], "test-token")
                    self.assertEqual(runtime["base_url"], "https://cloud.stencil.so/v1")
            self.respond({"data": [{"id": "vendor/new", "capabilities": ["streaming"]}]})
            from hermes_cli.models import provider_model_ids

            self.assertEqual(provider_model_ids("omp-pass", force_refresh=True), ["vendor/new"])
            self.assertEqual(
                self.http.call_args.args[0].get_header("Authorization"), "Bearer test-token"
            )
            self.assertTrue(self.profile.auth_handler("logout", args))
            self.assertFalse(load_pool("omp-pass").entries())

    def test_personal_key_uses_hermes_prompt_and_pool(self):
        from agent.credential_pool import AUTH_TYPE_API_KEY, load_pool
        from hermes_cli import auth_commands
        from hermes_cli.runtime_provider import resolve_runtime_provider

        args = SimpleNamespace(provider="omp-pass", auth_type="api-key", label="Personal")
        output = io.StringIO()
        with (
            patch(
                "hermes_cli.auth_oauth_pkce_plugin.login", side_effect=AssertionError("Unexpected OAuth")
            ),
            patch.object(
                auth_commands, "masked_secret_prompt", return_value="test-personal-key"
            ) as prompt,
            redirect_stdout(output),
        ):
            auth_commands.auth_add_command(args)
            try:
                prompt.assert_called_once()
                (entry,) = load_pool("omp-pass").entries()
                self.assertEqual(entry.auth_type, AUTH_TYPE_API_KEY)
                self.assertFalse(entry.refresh_token)
                auth_commands.auth_status_command(args)
                self.assertIn("logged in", output.getvalue())
                self.assertNotIn("oauth (pkce)", output.getvalue().lower())
                runtime = resolve_runtime_provider(
                    requested="omp-pass", target_model="openai/gpt-6-luna"
                )
                self.assertEqual(runtime["api_key"], "test-personal-key")
                self.assertEqual(runtime["api_mode"], "codex_responses")
                self.assertEqual(runtime["base_url"], "https://cloud.stencil.so/v1")
                self.respond({"data": [{"id": "vendor/new", "capabilities": ["streaming"]}]})
                self.assertEqual(self.profile.picker_catalog(True), ["vendor/new"])
                request = self.http.call_args.args[0]
                self.assertEqual(request.get_header("Authorization"), "Bearer test-personal-key")
            finally:
                auth_commands.auth_logout_command(args)
        self.assertNotIn("test-personal-key", output.getvalue())
        self.assertFalse(load_pool("omp-pass").entries())

    def test_cancelled_key_prompt_saves_nothing(self):
        from agent.credential_pool import load_pool
        from hermes_cli import auth_commands

        args = SimpleNamespace(provider="omp-pass", auth_type="api_key")
        with (
            patch.object(auth_commands, "masked_secret_prompt", side_effect=EOFError),
            self.assertRaisesRegex(SystemExit, "No API key"),
        ):
            auth_commands.auth_add_command(args)
        self.assertFalse(load_pool("omp-pass").entries())

    def test_catalog_filters_non_chat_rows_and_duplicates(self):
        live = {"id": "vendor/new", "capabilities": ["streaming", "tools"]}
        self.respond(
            {
                "data": [
                    None,
                    live,
                    live,
                    dict(live, id="offline", available=False),
                    dict(live, id="ranker", capabilities=["ranking"]),
                    {"id": "incomplete"},
                ]
            }
        )
        self.assertEqual(self.profile.fetch_models(api_key="test", timeout=2), ["vendor/new"])
        request = self.http.call_args.args[0]
        self.assertEqual(request.full_url, "https://cloud.stencil.so/v1/models")
        self.assertTrue(request.get_header("User-agent"))
        self.assertEqual(self.http.call_args.kwargs["timeout"], 2)

    def test_refuses_mismatched_origin(self):
        options = dict(api_key="test", base_url="https://cloud.stencil.so.example.com/v1")
        self.assertIsNone(self.profile.fetch_models(**options))
        self.assertIsNone(self.profile.fetch_account_usage(**options))
        self.http.assert_not_called()

    def test_unavailable_or_invalid_catalog(self):
        self.http.side_effect = TimeoutError()
        self.assertIsNone(self.profile.fetch_models(api_key="test"))
        self.respond({"data": "invalid"})
        self.assertIsNone(self.profile.fetch_models(api_key="test"))

    def test_usage_windows(self):
        self.respond(
            {
                "plan": {"name": "Pro"},
                "windows": {
                    "rolling5h": {"usedFraction": 0.25, "resetsAt": 1800000000},
                    "weekly7d": {"usedFraction": 0, "resetsAt": "bad timestamp"},
                },
            }
        )
        snapshot = self.profile.fetch_account_usage(api_key="test")
        self.assertEqual(snapshot.plan, "Pro")
        self.assertEqual([w.used_percent for w in snapshot.windows], [25, 0])
        self.assertEqual(snapshot.windows[0].reset_at, datetime.fromtimestamp(1800000000, UTC))
        self.assertIsNone(snapshot.windows[1].reset_at)
        self.assertIsNone(snapshot.raw)

    def test_auxiliary_client(self):
        with self.profile.create_client(api_key="test", base_url=self.profile.base_url) as client:
            self.assertEqual(str(client.base_url), "https://cloud.stencil.so/v1/")
            self.assertEqual(client.max_retries, 0)
