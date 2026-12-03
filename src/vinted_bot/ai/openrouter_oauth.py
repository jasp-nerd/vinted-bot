"""Connecting OpenRouter with one click: the OAuth PKCE flow for a local app.

Per openrouter.ai/docs/use-cases/oauth-pkce: no app registration, and localhost callbacks
work on any port. The dashboard:

1. calls `start()` with a callback address that ends in the flow's own `state`, and keeps
   the returned `PendingAuth` by that state in memory;
2. sends the browser to `pending.url`, where the person signs in and authorises a key;
3. receives `GET <callback_url>?code=...`, and finds the flow again by the state in the path;
4. calls `exchange_code()` and saves the key.

The state lives in the callback's path rather than as a parameter so the flow can be found
again whether or not OpenRouter passes parameters back. The code is single-use and expires
after 10 minutes. OpenRouter only sends a browser back to `localhost` (or an https address),
so a dashboard opened from another device pastes a key instead.
"""

from __future__ import annotations

import base64
import hashlib
import secrets
from collections.abc import Callable
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr

from vinted_bot.ai.providers import APP_TITLE

AUTH_URL = "https://openrouter.ai/auth"
KEYS_URL = "https://openrouter.ai/api/v1/auth/keys"
# A suggested credit cap for the new key; the person can change it on OpenRouter's page.
DEFAULT_LIMIT_USD = 5.0


class OAuthError(Exception):
    """OpenRouter refused the code. `status` 403 means wrong or expired; start again."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


class PendingAuth(BaseModel):
    """A flow the person has started but not finished. The verifier never leaves the server."""

    model_config = ConfigDict(frozen=True)

    state: str
    verifier: SecretStr
    url: str


def code_challenge(verifier: str) -> str:
    """S256: base64url of the verifier's SHA-256, without padding."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def start(
    callback_for: Callable[[str], str], *, limit_usd: float | None = DEFAULT_LIMIT_USD
) -> PendingAuth:
    """A fresh flow: verifier, state and the page to send the browser to.

    `callback_for` turns the flow's state into the address OpenRouter sends the browser
    back to.
    """
    # 64 URL-safe characters; RFC 7636 allows 43 to 128.
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(16)
    params = {
        "callback_url": callback_for(state),
        "code_challenge": code_challenge(verifier),
        "code_challenge_method": "S256",
        "key_label": APP_TITLE,
    }
    if limit_usd is not None:
        params["limit"] = f"{limit_usd:.2f}"
    return PendingAuth(
        state=state, verifier=SecretStr(verifier), url=f"{AUTH_URL}?{urlencode(params)}"
    )


async def exchange_code(http: httpx.AsyncClient, *, code: str, verifier: SecretStr) -> SecretStr:
    """Trade the callback's code for the person's new API key."""
    response = await http.post(
        KEYS_URL,
        json={
            "code": code,
            "code_verifier": verifier.get_secret_value(),
            "code_challenge_method": "S256",
        },
        timeout=15.0,
    )
    if not response.is_success:
        raise OAuthError(response.status_code, response.text[:200])
    try:
        key = response.json()["key"]
    except (ValueError, KeyError, TypeError) as exc:
        raise OAuthError(response.status_code, "no key in the answer") from exc
    if not isinstance(key, str) or not key:
        raise OAuthError(response.status_code, "no key in the answer")
    return SecretStr(key)
