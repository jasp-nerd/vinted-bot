"""The one AI connection the running app uses, saved in the database and swapped live.

The dashboard's AI settings write the connection here; the engine asks it for verdicts.
When nothing is connected every verdict is None, so the rest of the app never has to ask
whether AI is on.

The key lives in `app_state` next to the Telegram token, never in what the dashboard shows
back, and never in logs.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time
from decimal import Decimal

import httpx
from pydantic import SecretStr, ValidationError

from vinted_bot.ai.config import AiConfig
from vinted_bot.ai.judge import Verdict
from vinted_bot.ai.service import AiService
from vinted_bot.db.repo import Repo
from vinted_bot.log import get_logger
from vinted_bot.vinted.models import Item, ItemSnapshot

log = get_logger(__name__)

CONFIG_KEY = "ai.config"
KEY_KEY = "ai.api_key"
PRESET_KEY = "ai.preset"


class AiHub:
    """Holds the current `AiService`, or none, and keeps what the person connected."""

    def __init__(self, repo: Repo, http: httpx.AsyncClient) -> None:
        self._repo = repo
        self._http = http
        self._service: AiService | None = None
        self._preset: str | None = None
        self._lock = asyncio.Lock()

    @property
    def service(self) -> AiService | None:
        """The live connection, for the dashboard's Test button."""
        return self._service

    @property
    def preset(self) -> str | None:
        """Which preset the connection came from ('openrouter', 'ollama' ...)."""
        return self._preset

    async def config(self) -> AiConfig | None:
        """The saved connection, key included, or None when AI was never connected."""
        raw = await self._repo.get_state_value(CONFIG_KEY)
        if not raw:
            return None
        try:
            cfg = AiConfig.model_validate_json(raw)
        except ValidationError:
            log.warning("ai.config_unreadable")
            return None
        key = await self._repo.get_state_value(KEY_KEY)
        return cfg.model_copy(update={"api_key": SecretStr(key) if key else None})

    async def load(self) -> None:
        """Build the service from what is saved. Called at startup and after every change."""
        async with self._lock:
            cfg = await self.config()
            self._preset = await self._repo.get_state_value(PRESET_KEY)
            if cfg is None:
                self._service = None
                return
            self._service = AiService(
                cfg,
                self._http,
                spent_today=self._spent_today,
                record_spend=self._repo.ai_spent_without_verdict,
            )
            log.info("ai.connected", provider=cfg.provider, model=cfg.model)

    async def _spent_today(self) -> float:
        _, cost = await self.spent_today()
        return cost

    async def spent_today(self) -> tuple[int, float]:
        """Verdicts asked for today, and what they cost in dollars, for the dashboard."""
        midnight = datetime.combine(datetime.now().astimezone().date(), time.min).astimezone()
        return await self._repo.ai_spent_since(int(midnight.timestamp()))

    async def save(self, cfg: AiConfig, *, preset: str | None) -> None:
        """Keep a new connection and start using it at once."""
        await self._repo.set_state_value(
            # None is kept: an empty daily limit means no limit, not the default.
            CONFIG_KEY,
            cfg.model_dump_json(exclude={"api_key"}),
        )
        if cfg.api_key is not None:
            await self._repo.set_state_value(KEY_KEY, cfg.api_key.get_secret_value())
        else:
            await self._repo.delete_state_value(KEY_KEY)
        if preset:
            await self._repo.set_state_value(PRESET_KEY, preset)
        else:
            await self._repo.delete_state_value(PRESET_KEY)
        await self.load()

    async def disconnect(self) -> None:
        """Forget the connection and its key. Searches keep their wishes for next time."""
        for key in (CONFIG_KEY, KEY_KEY, PRESET_KEY):
            await self._repo.delete_state_value(key)
        await self.load()
        log.info("ai.disconnected")

    async def judge(
        self,
        item: Item,
        snapshot: ItemSnapshot | None,
        wish: str,
        *,
        photos: bool,
        typical_price: Decimal | None = None,
    ) -> Verdict | None:
        """A verdict, or None when AI is off, failing or over budget."""
        service = self._service
        if service is None:
            return None
        return await service.judge(item, snapshot, wish, photos=photos, typical_price=typical_price)
