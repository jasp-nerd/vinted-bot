"""The Discord bot: how a search reaches a channel its place's webhook can't.

A webhook posts to its own channel and that channel's threads, nowhere else. A bot posts to
every channel and thread it was given access to, through the same endpoint for both, so one
place can serve a whole server. It only makes plain requests: nothing stays connected, and
it reads no messages.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any
from urllib.parse import urlencode

import httpx

from vinted_bot import __version__

API = "https://discord.com/api/v10"
_TIMEOUT_S = 10.0
# For what a page shows while it loads.
_PAGE_TIMEOUT_S = 3.0

# View Channels, Send Messages, Embed Links and Send Messages in Threads.
_PERMISSIONS = 1 << 10 | 1 << 11 | 1 << 14 | 1 << 38
# Only to ping a role or everyone.
_MENTION_EVERYONE = 1 << 17

_CATEGORY = 4
_FORUMS = frozenset({15, 16})
_THREADS = frozenset({10, 11, 12})

# Discord's error codes for a channel that cannot be posted to.
_UNKNOWN_CHANNEL = 10003
_UNKNOWN_MESSAGE = 10008
_LOCKED = 160005
_NOT_FOR_MESSAGES = frozenset({50008, 50024})
_CHANNEL_CODES = frozenset({_UNKNOWN_CHANNEL, _LOCKED, *_NOT_FOR_MESSAGES})

NOT_A_THREAD = (
    "Discord can't find that thread in this place's own channel. To post in other channels, "
    "set up the Discord bot on the Alerts page."
)
BAD_TOKEN = "Discord doesn't accept the bot's token anymore. Paste a new one on the Alerts page."
_NO_ACCESS = (
    "The bot can't post there. Check that it's in that server. For a private channel, also "
    "add it in the channel's settings, under Permissions."
)
_FORUM = "That's a forum, and alerts go in a post. Open a post in it and copy that link."


class ChannelError(Exception):
    """Alerts cannot be posted there; the message says why, for the person who picked it."""


class BadTokenError(Exception):
    """Discord does not know this bot token."""


@dataclass(frozen=True, slots=True)
class Bot:
    id: str
    name: str
    token: str = field(repr=False)

    def invite_url(self, *, pings: bool) -> str:
        """Discord's page for adding the bot to a server, permissions already filled in."""
        permissions = _PERMISSIONS | (_MENTION_EVERYONE if pings else 0)
        query = {"client_id": self.id, "scope": "bot", "permissions": permissions}
        return f"https://discord.com/oauth2/authorize?{urlencode(query)}"


def headers(token: str) -> dict[str, str]:
    return {
        "Authorization": f"Bot {token}",
        "User-Agent": f"DiscordBot (https://github.com/jasp-nerd/vinted-bot, {__version__})",
    }


async def identify(http: httpx.AsyncClient, token: str) -> Bot:
    """The bot a token belongs to. Raises BadTokenError, or httpx.HTTPError."""
    response = await http.get(f"{API}/applications/@me", headers=headers(token), timeout=_TIMEOUT_S)
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        raise BadTokenError
    response.raise_for_status()
    app = response.json()
    return Bot(
        id=app["id"], name=(app.get("bot") or app).get("username") or app["name"], token=token
    )


async def servers(http: httpx.AsyncClient, bot: Bot) -> list[str]:
    """The servers the bot is in, by name. Raises BadTokenError, or httpx.HTTPError."""
    url = f"{API}/users/@me/guilds"
    response = await http.get(url, headers=headers(bot.token), timeout=_PAGE_TIMEOUT_S)
    if response.status_code == HTTPStatus.TOO_MANY_REQUESTS:
        # Discord answers this once a second, and a page is easily opened twice in one.
        await asyncio.sleep(1)
        response = await http.get(url, headers=headers(bot.token), timeout=_PAGE_TIMEOUT_S)
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        raise BadTokenError
    response.raise_for_status()
    return [guild["name"] for guild in response.json()]


async def channel_name(
    http: httpx.AsyncClient, bot: Bot | None, webhook_url: str, channel_id: str
) -> str | None:
    """What a channel or thread is called. Raises ChannelError if it can't take alerts.

    None when there is no telling: without a bot Discord gives no names, and an outage
    must not keep anyone from saving a search.
    """
    try:
        # Asking for a message that cannot exist posts nothing, and Discord looks for the
        # thread first.
        response = await http.get(
            f"{webhook_url}/messages/1", params={"thread_id": channel_id}, timeout=_TIMEOUT_S
        )
        not_a_thread = thread_problem(response)
        if bot is None:
            if not_a_thread:
                raise ChannelError(not_a_thread)
            return None
        response = await http.get(
            f"{API}/channels/{channel_id}", headers=headers(bot.token), timeout=_TIMEOUT_S
        )
    except httpx.HTTPError:
        return None
    if not response.is_success:
        # The bot need not know a thread that the webhook posts to.
        if refused(response) and not_a_thread:
            raise ChannelError(problem(response))
        return None
    channel = response.json()
    if channel["type"] in _FORUMS:
        raise ChannelError(_FORUM)
    if channel["type"] == _CATEGORY:
        raise ChannelError("That's a category. Pick a channel inside it.")
    name = str(channel["name"])
    return name if channel["type"] in _THREADS else f"#{name}"


_REFUSALS = frozenset({HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND})


def thread_problem(response: httpx.Response) -> str | None:
    """Why a webhook can't post in a thread, if that is what Discord is saying."""
    code = error_code(response)
    if code == _UNKNOWN_CHANNEL:
        return NOT_A_THREAD
    return problem(response) if code == _LOCKED else None


def refused(response: httpx.Response) -> bool:
    """Whether the bot was turned away from this channel, as opposed to this message."""
    code = error_code(response)
    if code == _UNKNOWN_MESSAGE:  # deleted before its edit
        return False
    return response.status_code in _REFUSALS or code in _CHANNEL_CODES


def problem(response: httpx.Response) -> str:
    """Why the bot could not use a channel, in words."""
    code = error_code(response)
    if response.status_code == HTTPStatus.UNAUTHORIZED:
        return BAD_TOKEN
    if code == _UNKNOWN_CHANNEL:
        return "Discord can't find that channel or thread. It may have been deleted."
    if code == _LOCKED:
        return "That thread is locked. Unlock it or pick another."
    if code in _NOT_FOR_MESSAGES:
        return _FORUM
    return _NO_ACCESS


def error_code(response: httpx.Response) -> int | None:
    """Discord's own number for what went wrong, more exact than the status."""
    try:
        body: Any = response.json()
    except ValueError:
        return None
    code = body.get("code") if isinstance(body, dict) else None
    return code if isinstance(code, int) else None
