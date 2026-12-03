"""Settings, AI verdict: connecting a model, testing it, and its daily budget.

Strictly optional. Nothing here runs until someone opens the AI card, and the rest of the
app works the same whether a model is connected or not.

OpenRouter connects in one click through its OAuth PKCE flow (ai/openrouter_oauth.py): the
browser goes to OpenRouter and comes back here with a code, which is traded for a key made
for vinted-bot alone. Everything else is a preset with a pasted key, a model on this
computer, or a command. We never offer to sign in with Claude and never read another
program's stored sign-in.
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import ValidationError

from vinted_bot.ai import detect, openrouter_oauth
from vinted_bot.ai.config import (
    COMMAND_EXAMPLE,
    DEFAULT_DAILY_BUDGET_USD,
    LANGUAGES,
    PRESETS,
    AiConfig,
    Language,
    preset,
)
from vinted_bot.ai.hub import AiHub
from vinted_bot.ai.providers import ErrorCode
from vinted_bot.engine.validation import InvalidInputError
from vinted_bot.log import get_logger
from vinted_bot.web import core

log = get_logger(__name__)

router = APIRouter()

BACK = "/settings#ai"
# Unfinished OpenRouter sign-ins kept at once; an abandoned one is dropped first.
MAX_PENDING_FLOWS = 5
MAX_BUDGET_USD = 1_000.0

# What a failed test or verdict means, for someone who has never heard of an API.
PROBLEMS: dict[ErrorCode, str] = {
    "auth": "The key was turned down. Check it, or make a new one.",
    "no_credit": "There is no credit left on that account. Add some with the provider.",
    "model": "That model isn't available there, or can't answer in the format needed.",
    "rate_limited": "The provider is busy right now. Try again in a minute.",
    "unreachable": "Couldn't reach it. Is it running, and is the address right?",
    "timeout": "No answer in time. A model on this computer can need a minute at first.",
    "rejected": "The provider turned the request down.",
    "bad_output": "It answered, but not in the format needed. Try another model.",
    "not_installed": "That program isn't installed on this computer, or not for this user.",
}


# Which form fields each preset needs; the page shows only those.
_FIELDS: dict[str, str] = {
    "openrouter": "key model",
    "openai": "key model",
    "gemini": "key model",
    "groq": "key model",
    "custom": "url key model",
    "ollama": "url model",
    "lmstudio": "url model",
    "codex_cli": "model",
    "command": "command model",
}


def _hub(request: Request) -> AiHub:
    hub = core.ctx(request).ai
    if hub is None:  # pragma: no cover - the dashboard always starts with one
        raise RuntimeError("the dashboard started without its AI connection")
    return hub


def key_hint(cfg: AiConfig) -> str | None:
    """The key as the page shows it: its last four characters, never more."""
    if cfg.api_key is None:
        return None
    return f"•••• {cfg.api_key.get_secret_value()[-4:]}"


async def card(request: Request) -> dict[str, Any]:
    """What the Settings page shows in its AI card."""
    hub = _hub(request)
    cfg = await hub.config()
    presets = [
        {
            "id": p.id,
            "label": p.label,
            "fields": _FIELDS[p.id],
            "model": p.default_model,
            "url": p.base_url,
            "key_url": p.key_url,
        }
        for p in PRESETS
    ]
    base: dict[str, Any] = {
        "connected": cfg is not None,
        "presets": presets,
        "languages": LANGUAGES,
        "command_example": COMMAND_EXAMPLE,
        "default_budget": DEFAULT_DAILY_BUDGET_USD,
        "can_connect_openrouter": _callback_allowed(request),
    }
    if cfg is None:
        return base
    count, spent = await hub.spent_today()
    chosen = hub.preset or "custom"
    return base | {
        "preset": chosen,
        "label": next((p.label for p in PRESETS if p.id == chosen), "Your own"),
        "model": cfg.model or "the program's default",
        "key": key_hint(cfg),
        "base_url": cfg.base_url,
        "language": cfg.language,
        "budget": cfg.daily_budget_usd,
        "today_count": count,
        "today_spent": spent,
        "slow": hub.service.slow if hub.service else False,
    }


def _callback_allowed(request: Request) -> bool:
    """OpenRouter sends the browser back only to localhost or an https address."""
    url = request.base_url
    return url.scheme == "https" or url.hostname in {"localhost", "127.0.0.1"}


def _budget(raw: str) -> float | None:
    text = raw.strip().replace(",", ".").lstrip("$")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError as exc:
        raise InvalidInputError(
            "daily_budget", "Write the daily limit in dollars, like 0.50."
        ) from exc
    if not 0 <= value <= MAX_BUDGET_USD:
        raise InvalidInputError(
            "daily_budget", f"Keep the daily limit between 0 and {MAX_BUDGET_USD:.0f}."
        )
    return value


def _language(raw: str) -> Language:
    for code in LANGUAGES:
        if code == raw:
            return code
    raise InvalidInputError("language", "Choose English, French or Dutch.")


async def _connection(
    form: dict[str, str], current: AiConfig | None, current_preset: str | None
) -> tuple[AiConfig, str]:
    """A new connection from the form. A key left empty keeps the saved one for the same
    provider, so changing the model does not mean pasting the key again."""
    try:
        chosen = preset(form.get("preset", ""))
    except KeyError as exc:
        raise InvalidInputError("preset", "Choose how to connect.") from exc
    key = form.get("api_key", "").strip()
    if not key and current is not None and current.api_key and current_preset == chosen.id:
        key = current.api_key.get_secret_value()
    if chosen.needs_key and not key:
        raise InvalidInputError("api_key", f"Paste your {chosen.label} key.")
    base_url = form.get("base_url", "").strip()
    if chosen.provider == "openai_compatible" and not (base_url or chosen.base_url):
        raise InvalidInputError("base_url", "Give the service's address, like https://…/v1.")
    command = form.get("command", "").strip() or None
    if chosen.provider == "command" and command is None:
        raise InvalidInputError("command", "Write the command to run.")
    model = form.get("model", "").strip() or None
    if not (model or chosen.default_model) and chosen.provider == "openai_compatible":
        raise InvalidInputError("model", "Name the model to use.")
    try:
        cfg = chosen.config(
            api_key=key or None,
            model=model,
            base_url=base_url or None,
            command=command,
            daily_budget_usd=_budget(form.get("daily_budget", "")),
            language=_language(form.get("language", "en")),
        )
    except ValidationError as exc:
        raise InvalidInputError("preset", "That connection can't be used.") from exc
    return cfg, chosen.id


@router.post("/settings/ai")
async def save(request: Request) -> Response:
    """Connect a model, or change the daily limit and language of the one connected."""
    hub = _hub(request)
    form = {key: str(value) for key, value in (await request.form()).items()}
    current = await hub.config()
    try:
        if "preset" in form:
            cfg, chosen = await _connection(form, current, hub.preset)
        elif current is not None:
            cfg = current.model_copy(
                update={
                    "daily_budget_usd": _budget(form.get("daily_budget", "")),
                    "language": _language(form.get("language", current.language)),
                }
            )
            chosen = hub.preset or "custom"
        else:
            raise InvalidInputError("preset", "Connect a model first.")
    except InvalidInputError as exc:
        return core.form_answer(request, BACK, error=exc)
    await hub.save(cfg, preset=chosen)
    return core.form_answer(request, BACK, done="AI settings saved.")


@router.post("/settings/ai/test")
async def test(request: Request) -> Response:
    """Ask the connected model one tiny question, and say plainly how it went."""
    hub = _hub(request)
    service = hub.service
    if service is None:
        return core.form_answer(
            request, BACK, error=InvalidInputError("test", "Connect a model first.")
        )
    result = await service.test_connection()
    if not result.ok:
        problem = (
            PROBLEMS.get(result.code, "That didn't work.") if result.code else "That didn't work."
        )
        if result.code == "rejected" and result.detail:
            problem = f"{problem} It said: {result.detail[:160]}"
        return core.form_answer(request, BACK, error=InvalidInputError("test", problem))
    seconds = f" in {result.ms / 1000:.1f} s" if result.ms is not None else ""
    message = f"It works: {result.model} answered{seconds}."
    return core.form_answer(request, BACK, done=message, message=message)


@router.post("/settings/ai/disconnect")
async def disconnect(request: Request) -> Response:
    await _hub(request).disconnect()
    return core.form_answer(request, BACK, done="AI disconnected. Your searches keep their wishes.")


@router.get("/settings/ai/local")
async def local(request: Request) -> Response:
    """What this computer already has: Ollama, LM Studio and the Codex CLI."""
    http = core.ctx(request).http
    if http is None:  # pragma: no cover - opened with the app
        return JSONResponse({"runtimes": [], "codex": None})
    ollama, lmstudio, codex = await asyncio.gather(
        detect.ollama(http), detect.lmstudio(http), detect.codex()
    )
    return JSONResponse(
        {
            "runtimes": [runtime.model_dump() for runtime in (ollama, lmstudio)],
            "codex": codex.model_dump(),
        }
    )


@router.post("/settings/ai/openrouter")
async def openrouter_start(request: Request) -> Response:
    """Send the browser to OpenRouter to make a key for vinted-bot."""
    flows = core.ctx(request).ai_flows
    base = str(request.base_url).rstrip("/")
    pending = openrouter_oauth.start(lambda state: f"{base}/settings/ai/openrouter/{state}")
    while len(flows) >= MAX_PENDING_FLOWS:
        flows.pop(next(iter(flows)))
    flows[pending.state] = pending
    return RedirectResponse(pending.url, status_code=303)


@router.get("/settings/ai/openrouter/{state}")
async def openrouter_done(request: Request, state: str) -> Response:
    """Where OpenRouter sends the browser back, with the code for the new key."""
    context = core.ctx(request)
    pending = context.ai_flows.pop(state, None)
    code = request.query_params.get("code", "")
    if pending is None or not code or context.http is None:
        return core.redirect(BACK, "That OpenRouter sign-in had expired. Connect again.")
    try:
        key = await openrouter_oauth.exchange_code(
            context.http, code=code, verifier=pending.verifier
        )
    except openrouter_oauth.OAuthError as exc:
        log.warning("ai.openrouter_refused", status=exc.status)
        return core.redirect(BACK, "OpenRouter didn't accept that sign-in. Connect again.")
    hub = _hub(request)
    current = await hub.config()
    cfg = preset("openrouter").config(
        api_key=key.get_secret_value(),
        daily_budget_usd=current.daily_budget_usd if current else DEFAULT_DAILY_BUDGET_USD,
        language=current.language if current else "en",
    )
    await hub.save(cfg, preset="openrouter")
    log.info("ai.openrouter_connected")
    return core.redirect(BACK, "OpenRouter connected. Write a wish on a search to use it.")
