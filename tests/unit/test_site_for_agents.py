"""What the website tells AI assistants, checked against the app it describes."""

from __future__ import annotations

import argparse
import importlib
import json
import re
from pathlib import Path

import pytest

from vinted_bot.cli import build_parser

SITE = Path(__file__).resolve().parents[2] / "site"
AGENT_DOCS = {f.stem: f.read_text(encoding="utf-8") for f in (SITE / "content/agents").glob("*.md")}


def commands() -> dict[str, argparse.ArgumentParser]:
    for action in build_parser()._actions:
        if isinstance(action, argparse._SubParsersAction):
            return dict(action.choices)
    raise AssertionError("vinted-bot has no commands")


def test_the_agent_docs_only_name_commands_that_exist() -> None:
    named = set(re.findall(r"(?m)(?:^|`)vinted-bot ([a-z-]+)", "\n".join(AGENT_DOCS.values())))

    assert {"check", "destination", "watch"} <= named <= commands().keys()


@pytest.mark.parametrize("option", sorted(set(re.findall(r"`(--[a-z-]+)", AGENT_DOCS["cli"]))))
def test_the_agent_docs_only_name_watch_options_that_exist(option: str) -> None:
    if option != "--format":
        assert option in commands()["watch"]._option_string_actions


@pytest.mark.parametrize("texts", sorted((SITE / "i18n").glob("*.json")), ids=lambda f: f.stem)
def test_every_language_sends_coding_agents_to_the_setup_steps(texts: Path) -> None:
    prompt = json.loads(texts.read_text(encoding="utf-8"))["ai"]["agent_prompt"]

    assert "https://vinted-bot.jaspnerd.dev/agents.md" in prompt
    assert len(prompt) < 5000, "Claude Code ignores a link with a longer prompt"


def test_page_text_becomes_plain_markdown(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(SITE))
    mdtwin = importlib.import_module("mdtwin")

    assert mdtwin.md('<p>A <strong>b</strong></p><p><a href="/x/">c &amp; d</a></p>') == (
        "A **b**\n\n[c & d](https://vinted-bot.jaspnerd.dev/x/)"
    )
    with pytest.raises(ValueError, match="no Markdown for <table>"):
        mdtwin.md("<table>")
