"""Connecting OpenRouter with one click: the PKCE flow."""

from __future__ import annotations

import json
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from pydantic import SecretStr

from tests.ai_fakes import Endpoint
from vinted_bot.ai import openrouter_oauth
from vinted_bot.ai.openrouter_oauth import OAuthError, code_challenge, exchange_code


def test_the_challenge_matches_the_rfc_7636_example() -> None:
    verifier = "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk"
    assert code_challenge(verifier) == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


def test_start_sends_the_browser_back_to_the_flows_own_address() -> None:
    pending = openrouter_oauth.start(lambda state: f"http://localhost:8080/cb/{state}")
    params = parse_qs(urlsplit(pending.url).query)
    assert params["callback_url"] == [f"http://localhost:8080/cb/{pending.state}"]


def test_start_asks_for_s256_and_a_spending_limit() -> None:
    pending = openrouter_oauth.start(lambda _: "http://localhost/cb")
    params = parse_qs(urlsplit(pending.url).query)
    assert (params["code_challenge_method"], params["limit"]) == (["S256"], ["5.00"])


def test_the_challenge_sent_is_the_verifiers() -> None:
    pending = openrouter_oauth.start(lambda _: "http://localhost/cb")
    params = parse_qs(urlsplit(pending.url).query)
    assert params["code_challenge"] == [code_challenge(pending.verifier.get_secret_value())]


async def test_the_exchange_sends_code_and_verifier_and_returns_the_key() -> None:
    endpoint = Endpoint(httpx.Response(200, json={"key": "sk-or-v1-new"}))
    async with endpoint.client() as http:
        key = await exchange_code(http, code="abc", verifier=SecretStr("v" * 64))
    body = json.loads(endpoint.requests[0].content)
    assert (key.get_secret_value(), body["code"], body["code_verifier"]) == (
        "sk-or-v1-new",
        "abc",
        "v" * 64,
    )


async def test_an_expired_code_is_an_oauth_error() -> None:
    endpoint = Endpoint(httpx.Response(403, json={"error": "invalid code"}))
    async with endpoint.client() as http:
        with pytest.raises(OAuthError) as caught:
            await exchange_code(http, code="old", verifier=SecretStr("v" * 64))
    assert caught.value.status == 403


async def test_an_answer_without_a_key_is_an_oauth_error() -> None:
    endpoint = Endpoint(httpx.Response(200, json={"user_id": "u"}))
    async with endpoint.client() as http:
        with pytest.raises(OAuthError):
            await exchange_code(http, code="abc", verifier=SecretStr("v" * 64))
