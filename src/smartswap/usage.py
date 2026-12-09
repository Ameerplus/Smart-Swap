"""How much of each usage window an account has used.

The endpoint and its response shape were measured on 2026-12-09 against
Claude Code 2.1.332 (see SPEC.md, "Usage endpoint"):

    GET https://api.anthropic.com/api/oauth/usage
    Authorization: Bearer <access token>
    anthropic-beta: oauth-2025-04-20

- `five_hour` and `seven_day` hold `utilization` (0-100) and `resets_at`.
- `limits` is a list; an entry whose `scope.model.display_name` is set is a
  per-model window with `percent` and `resets_at`.

This module only reads. It never renews a token; `renew` does that for saved
logins of accounts that are not active, and Claude Code does it for the active one.
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

USAGE_URL = "https://api.anthropic.com/api/oauth/usage"
BETA_HEADER = "oauth-2025-04-20"
USER_AGENT = "smartswap"
TIMEOUT_SECONDS = 15

FIVE_HOUR = "5-hour"
WEEKLY = "Weekly"


class UsageError(Exception):
    """Usage could not be read. The message is safe to show."""


class RateLimited(UsageError):
    """Anthropic answered 429: too many usage reads. Its Retry-After was 0 when
    measured (2026-12-09), so the caller decides how long to wait."""


@dataclass
class Window:
    label: str
    percent: float
    resets_at: datetime | None

    def is_live(self, now: datetime) -> bool:
        """A window whose reset time has passed no longer counts."""
        return self.resets_at is None or self.resets_at > now


@dataclass
class Usage:
    windows: list[Window] = field(default_factory=list)

    def live_windows(self, now: datetime) -> list[Window]:
        return [w for w in self.windows if w.is_live(now)]

    def highest(self, now: datetime) -> float:
        """The highest live figure, or 0 when every window has reset."""
        return max((w.percent for w in self.live_windows(now)), default=0.0)


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _number(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def parse_usage(data: dict[str, Any]) -> Usage:
    """Turn the endpoint's JSON into windows, in the order 5-hour, Weekly, models."""
    windows: list[Window] = []
    for key, label in (("five_hour", FIVE_HOUR), ("seven_day", WEEKLY)):
        block = data.get(key)
        if isinstance(block, dict) and (percent := _number(block.get("utilization"))) is not None:
            windows.append(Window(label, percent, _parse_time(block.get("resets_at"))))

    for entry in data.get("limits") or []:
        if not isinstance(entry, dict):
            continue
        scope = entry.get("scope") or {}
        model = scope.get("model") if isinstance(scope, dict) else None
        name = model.get("display_name") if isinstance(model, dict) else None
        percent = _number(entry.get("percent"))
        if isinstance(name, str) and name and percent is not None:
            windows.append(Window(name, percent, _parse_time(entry.get("resets_at"))))
    return Usage(windows)


def http_get_json(url: str, headers: dict[str, str]) -> tuple[int, Any]:
    """GET `url` and return (status, parsed JSON or None). Redirects are refused,
    so the Authorization header is never sent to another host."""

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    request = urllib.request.Request(url, headers=headers, method="GET")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, None


def token_expired(oauth: dict[str, Any], now_ms: float | None = None) -> bool:
    expires_at = _number(oauth.get("expiresAt"))
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    return expires_at is not None and expires_at <= now_ms


def fetch_usage(oauth: dict[str, Any]) -> Usage:
    """Read usage with the account's access token. Never refreshes the token."""
    token = oauth.get("accessToken")
    if not isinstance(token, str) or not token:
        raise UsageError("No access token saved for this account.")
    scopes = oauth.get("scopes")
    if isinstance(scopes, list) and "user:profile" not in scopes:
        raise UsageError("Usage cannot be read for a setup-token account.")
    if token_expired(oauth):
        raise UsageError("Login expired. It is renewed on its own; try Refresh now in a minute.")
    headers = {
        "Authorization": f"Bearer {token}",
        "anthropic-beta": BETA_HEADER,
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    try:
        status, data = http_get_json(USAGE_URL, headers)
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UsageError("Could not reach Anthropic. Check the internet connection.") from None
    except json.JSONDecodeError:
        raise UsageError("Anthropic sent usage in a format Smart-Swap does not know.") from None
    if status == 401:
        raise UsageError("Login no longer accepted. Try Refresh now in a minute; if it stays, sign in to this account again.")
    if status == 429:
        raise RateLimited("Anthropic asked Smart-Swap to read usage less often.")
    if status != 200 or not isinstance(data, dict):
        raise UsageError(f"Anthropic answered with status {status}. Try again later.")
    return parse_usage(data)


def usage_to_data(usage: Usage) -> list[dict[str, Any]]:
    return [
        {"label": w.label, "percent": w.percent, "resets_at": w.resets_at.isoformat() if w.resets_at else None}
        for w in usage.windows
    ]


def usage_from_data(data: Any) -> Usage | None:
    if not isinstance(data, list):
        return None
    windows = []
    for item in data:
        if isinstance(item, dict) and isinstance(item.get("label"), str) and (p := _number(item.get("percent"))) is not None:
            windows.append(Window(item["label"], p, _parse_time(item.get("resets_at"))))
    return Usage(windows)
