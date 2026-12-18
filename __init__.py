"""OMP Pass inference and subscription usage for Hermes Agent."""

import json
import math
from datetime import UTC, datetime
from urllib.request import Request

from hermes_cli.auth_oauth_pkce_plugin import (
    OAuthPKCEConfig,
    pkce_auth_handler,
    pkce_refresh_credential,
)
from hermes_cli.urllib_security import open_credentialed_url
from providers import register_provider
from providers.base import ProviderProfile

BASE_URL = "https://cloud.stencil.so/v1"
OAUTH = OAuthPKCEConfig(
    client_id="omp",
    authorize_url="https://auth.stencil.so/oauth/authorize",
    token_url="https://auth.stencil.so/oauth/token",
    scopes=("openid", "profile", "email", "offline_access"),
    label="OMP Pass",
)
_oauth_handler = pkce_auth_handler(OAUTH)


def _auth_handler(action, args):
    """Let Hermes prompt for personal keys and keep both methods in the same pool."""
    if action == "add":
        if getattr(args, "auth_type", None) in ("api-key", "api_key") or getattr(args, "api_key", None):
            return False
    if action == "status":
        # The PKCE helper describes every saved credential as OAuth.
        from agent.credential_pool import AUTH_TYPE_API_KEY, load_pool

        if any(row.auth_type == AUTH_TYPE_API_KEY for row in load_pool(profile.name).entries()):
            return False
    return _oauth_handler(action, args)


# Stencil's public chat roster. Keep the default first for offline setup.
MODELS = (
    "google/gemini-4-neon",
    "google/gemini-4-carbon",
    "google/gemini-4-hydrogen",
    "deepseek/deepseek-v4.1-flash",
    "anthropic/claude-opus-5-5",
    "anthropic/claude-fable-5-2",
    "anthropic/claude-sonnet-5-5",
    "anthropic/claude-haiku-5-5",
    "openai/gpt-6.3-astra",
    "openai/gpt-6.2-astra",
    "openai/gpt-6-astra",
    "openai/gpt-6.2-sol",
    "openai/gpt-6.1-terra",
    "openai/gpt-6-luna",
)


def _catalog(data: list) -> list[str]:
    """Match OMP discovery. Unavailable models and non-streaming rankers aren't chat models."""
    result = []
    for row in data:
        if not isinstance(row, dict) or row.get("available") is False:
            continue
        model = row.get("id")
        caps = row.get("capabilities")
        if not isinstance(caps, list) or "streaming" not in caps:
            continue
        if isinstance(model, str) and model.strip() and model not in result:
            result.append(model)
    return result


class OMPPassProfile(ProviderProfile):
    def api_mode_for_model(self, model: str, *, api_key: str | None = None) -> str:
        # Hermes's Messages adapter drops "anthropic/", which Stencil requires.
        # Stencil's Chat Completions route preserves Claude's full catalog id.
        return "codex_responses" if model.startswith("openai/") else "chat_completions"

    def default_vision_model(self) -> str:
        return "google/gemini-4-hydrogen"

    def create_client(self, *, api_key=None, base_url=None, **kwargs):
        # Hermes requires a client for OAuth auxiliary tasks. Delegate requests
        # with extra transport options to its normal OpenAI client builder.
        if kwargs or not api_key or not base_url:
            return None
        from openai import OpenAI

        return OpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    def _get(self, path, api_key, base_url, timeout):
        # A relay's credential must never be forwarded to Stencil or vice versa.
        if (base_url or BASE_URL).rstrip("/") != BASE_URL:
            return None
        if not api_key:
            from agent.credential_pool import load_pool

            entry = load_pool(self.name).peek(endpoint_url=BASE_URL)
            if entry is None:
                return None
            api_key = entry.runtime_api_key
        if not api_key:
            return None
        request = Request(
            f"{BASE_URL}/{path}",
            headers={
                "Accept": "application/json",
                "User-Agent": "HermesAgent/omp-pass",
                "Authorization": f"Bearer {api_key}",
            },
        )
        try:
            with open_credentialed_url(request, timeout=timeout) as response:
                data = json.load(response)
            return data if isinstance(data, dict) else None
        except (OSError, ValueError):
            return None

    def fetch_models(self, *, api_key=None, base_url=None, timeout=8.0) -> list[str] | None:
        rows = (self._get("models", api_key, base_url, timeout) or {}).get("data")
        return _catalog(rows) if isinstance(rows, list) else None

    def fetch_account_usage(self, *, base_url=None, api_key=None):
        from agent.account_usage import AccountUsageSnapshot, AccountUsageWindow

        data = self._get("usage", api_key, base_url, 4.0)
        if not data or not isinstance(data.get("windows"), dict):
            return None
        windows = []
        for key, label in (("rolling5h", "5 hours"), ("weekly7d", "Weekly")):
            window = data["windows"].get(key)
            if not isinstance(window, dict):
                continue
            used = window.get("usedFraction")
            if type(used) not in (float, int) or not math.isfinite(used) or used < 0:
                continue
            reset = window.get("resetsAt")
            try:
                reset_at = datetime.fromtimestamp(reset, UTC) if reset else None
            except (TypeError, ValueError, OverflowError, OSError):
                reset_at = None
            windows.append(AccountUsageWindow(label, used_percent=used * 100, reset_at=reset_at))
        if not windows:
            return None
        plan = data.get("plan")
        return AccountUsageSnapshot(
            provider=self.name,
            source=f"{BASE_URL}/usage",
            fetched_at=datetime.now(UTC),
            title="OMP Pass limits",
            plan=plan.get("name") if isinstance(plan, dict) else None,
            windows=tuple(windows),
        )


profile = OMPPassProfile(
    name="omp-pass",
    aliases=("omp", "stencil"),
    display_name="OMP Pass",
    description="OMP Pass via Stencil Cloud",
    signup_url="https://pass.omp.sh/",
    base_url=BASE_URL,
    auth_type="oauth_external",
    auth_handler=_auth_handler,
    refresh_credential=pkce_refresh_credential(OAUTH),
    aggregator=True,
    catalog_aliases=True,
    static_models=MODELS,
    fallback_models=MODELS,
    picker_catalog=lambda force_refresh: profile.fetch_models(),
    default_aux_model="deepseek/deepseek-v4.1-flash",
    model_capabilities={
        model: {
            "supports_vision": not model.startswith("deepseek/"),
            "supports_tools": True,
            "supports_reasoning": True,
            "context_window": {"anthropic": 1_000_000, "openai": 1_050_000}.get(
                model.partition("/")[0], 1_048_576
            ),
        }
        for model in MODELS
    },
)
register_provider(profile)
