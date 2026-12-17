"""Process settings the dashboard manages: the bots' tokens and phone access.

Both used to be environment variables only, which meant finding a `.env` file, editing it
and restarting: the point where most people setting this up gave up. Now the dashboard
stores them in `app_state`, and the running app picks a change up without a restart (the
Telegram bot is restarted on the new token, the web server listens again on the new
address). The dashboard password, the third of these, lives in web/security.py beside
the sessions it guards.

**The environment still wins.** When VINTED_BOT_TELEGRAM_BOT_TOKEN or VINTED_BOT_WEB_HOST
is set (in the environment or the `.env` file), that value is used and the dashboard
shows it as set by the environment, with no control to change it. The other way round, a
dashboard switch quietly overriding a compose file or a service unit, would come back
wrong at the next deploy, and the person who wrote that file would have no way to tell.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import re

from vinted_bot import network
from vinted_bot.config import Settings, in_container
from vinted_bot.db.repo import Repo
from vinted_bot.deliver.discord_bot import Bot

_TELEGRAM_TOKEN_KEY = "telegram_bot_token"
_DISCORD_BOT_KEY = "discord_bot"
_PHONE_ACCESS_KEY = "web_phone_access"

# Where the dashboard listens with phone access off, and on.
LOOPBACK = "127.0.0.1"
EVERY_INTERFACE = "0.0.0.0"

# What BotFather hands out: the bot's numeric id, a colon, then a 35-character secret.
_TELEGRAM_TOKEN = re.compile(r"(?<![\w:])\d{5,20}:[A-Za-z0-9_-]{30,64}(?![\w-])")
# Three parts with dots between them: the bot's id, a timestamp and a secret, all encoded.
_DISCORD_TOKEN = re.compile(r"(?<![\w.-])[\w-]{20,40}\.[\w-]{5,10}\.[\w-]{25,80}(?![\w.-])")


# --- The Telegram bot's token ---------------------------------------------------------


def telegram_token_from_env(settings: Settings) -> bool:
    return settings.telegram_bot_token is not None


async def telegram_token(settings: Settings, repo: Repo) -> str | None:
    """The token the bot and the Telegram sender use, or None while there is none."""
    if settings.telegram_bot_token is not None:
        return settings.telegram_bot_token.get_secret_value()
    return await repo.get_state_value(_TELEGRAM_TOKEN_KEY)


def find_telegram_token(text: str) -> str | None:
    """The token in what was pasted, which may be BotFather's whole message."""
    match = _TELEGRAM_TOKEN.search(text)
    return match.group(0) if match else None


async def set_telegram_token(repo: Repo, token: str | None) -> None:
    """Store a token from the dashboard, or forget it with None."""
    if token is None:
        await repo.delete_state_value(_TELEGRAM_TOKEN_KEY)
    else:
        await repo.set_state_value(_TELEGRAM_TOKEN_KEY, token)


def mask_token(token: str) -> str:
    """A token as the dashboard shows it: the bot's id and the last four characters.

    Enough to tell two bots apart, not enough to use one.
    """
    bot_id, _, secret = token.partition(":")
    return f"{bot_id}:•••••{secret[-4:]}"


async def bot_token(settings: Settings, repo: Repo, kind: str) -> str | None:
    """The token of the bot that a kind of place sends through, if it has one."""
    if kind == "telegram":
        return await telegram_token(settings, repo)
    if kind == "discord" and (bot := await discord_bot(repo)):
        return bot.token
    return None


# --- The Discord bot ------------------------------------------------------------------


async def discord_bot(repo: Repo) -> Bot | None:
    """The bot that posts to other channels than a webhook's own, once someone set it up."""
    raw = await repo.get_state_value(_DISCORD_BOT_KEY)
    return Bot(**json.loads(raw)) if raw else None


async def set_discord_bot(repo: Repo, bot: Bot | None) -> None:
    if bot is None:
        await repo.delete_state_value(_DISCORD_BOT_KEY)
    else:
        await repo.set_state_value(_DISCORD_BOT_KEY, json.dumps(dataclasses.asdict(bot)))


def find_discord_token(text: str) -> str | None:
    match = _DISCORD_TOKEN.search(text)
    return match.group(0) if match else None


# --- Phone access ---------------------------------------------------------------------


def web_host_from_env(settings: Settings) -> bool:
    return "web_host" in settings.model_fields_set


async def phone_access(repo: Repo) -> bool:
    """Whether the dashboard's switch lets other devices on the network connect."""
    return await repo.get_state_value(_PHONE_ACCESS_KEY) == "1"


async def set_phone_access(repo: Repo, allowed: bool) -> None:
    await repo.set_state_value(_PHONE_ACCESS_KEY, "1" if allowed else "0")


async def web_host(settings: Settings, repo: Repo) -> str:
    """The address the dashboard listens on: the environment's, else the switch's."""
    if web_host_from_env(settings):
        return settings.web_host
    return EVERY_INTERFACE if await phone_access(repo) else LOOPBACK


async def dashboard_url(settings: Settings, repo: Repo) -> str | None:
    """Where alerts and the Telegram bot may link the dashboard.

    The public address when one is set; with the dashboard's "Allow my phone and other
    devices" switch on, this computer's address on the home network, which a phone on the
    same Wi-Fi can open; otherwise the configured one, which alerts leave out when only
    this computer could open it (render.reachable_dashboard).
    """
    if not settings.web_enabled or settings.web_public_url or web_host_from_env(settings):
        return settings.dashboard_url
    if in_container() or not await phone_access(repo):
        return settings.dashboard_url
    # Off the event loop: with no route out it falls back to a name lookup that can stall.
    addresses = await asyncio.to_thread(network.lan_addresses)
    return f"http://{addresses[0]}:{settings.web_port}" if addresses else settings.dashboard_url
