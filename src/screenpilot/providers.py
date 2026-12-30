# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Vision provider abstraction, one interface for every backend.
# Connections: OpenRouter default free, Gemini fallback, offline fake.
"""Vision providers behind one interface.

Keys come from the environment only, never from code or the repo.
Free tier only: no payment, no extra accounts or keys to evade limits.
On a 429 the provider stops for the day and the run reports it.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol

from .actions import Action, ActionType
from .config import GEMINI_BASE_URL, OPENROUTER_BASE_URL, Config, DEFAULT_CONFIG


class ProviderUnavailable(RuntimeError):
    """No key, quota exhausted, or the provider cannot be used."""


@dataclass
class ProviderReply:
    action: Action
    raw_text: str
    model: str
    live: bool  # False for the offline fake, so results never blend


class VisionProvider(Protocol):
    name: str

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str]) -> ProviderReply:
        ...


class FakeVisionProvider:
    """Offline deterministic provider for tests and CI. No network, no key."""

    name = "fake"

    def __init__(self, script: list[Action] | None = None) -> None:
        self.script = list(script or [])
        self.calls = 0

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str]) -> ProviderReply:
        self.calls += 1
        if self.script:
            action = self.script.pop(0)
        else:
            action = Action(ActionType.DONE, reasoning="fake script exhausted")
        return ProviderReply(action=action, raw_text=action.reasoning,
                             model="fake-offline", live=False)


def parse_action_json(text: str) -> Action:
    """Parse the model's JSON action. Raises ValueError on bad output."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in model reply")
    data = json.loads(text[start:end + 1])
    return Action(
        type=ActionType(str(data["type"]).lower()),
        x=data.get("x"), y=data.get("y"),
        text=str(data.get("text", "")),
        target_label=str(data.get("target_label", "")),
        reasoning=str(data.get("reasoning", "")),
    )


class OpenRouterProvider:
    """OpenRouter chat completions with a pinned free vision model."""

    name = "openrouter"

    def __init__(self, config: Config = DEFAULT_CONFIG) -> None:
        self.config = config
        self.model = config.openrouter_model
        self.calls = 0

    def available(self) -> bool:
        return bool(self.config.api_key("openrouter"))

    def build_request(self, task: str, screenshot_png: bytes,
                      history: list[str]) -> dict:
        image_url = "data:image/png;base64," + base64.b64encode(screenshot_png).decode()
        prompt = (
            f"Task: {task}\nHistory: {history}\n"
            "Reply with one JSON action only: "
            '{"type": "click|type|scroll|wait|done", "x": 0-1000, "y": 0-1000, '
            '"text": "", "target_label": "", "reasoning": ""}'
        )
        return {
            "model": self.model,
            "temperature": self.config.temperature,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": image_url}},
            ]}],
        }

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str]) -> ProviderReply:
        key = self.config.api_key("openrouter")
        if not key:
            raise ProviderUnavailable("OPENROUTER_API_KEY is not set")
        if self.calls >= self.config.live_call_cap:
            raise ProviderUnavailable(
                f"live call cap {self.config.live_call_cap} reached, stopping")
        payload = json.dumps(self.build_request(task, screenshot_png, history)).encode()
        request = urllib.request.Request(
            f"{OPENROUTER_BASE_URL}/chat/completions", data=payload,
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        self.calls += 1  # failed calls count against free quota too
        try:
            with urllib.request.urlopen(
                    request, timeout=self.config.request_timeout_seconds) as response:
                data = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderUnavailable(
                    "OpenRouter returned 429, free quota exhausted for today") from exc
            raise ProviderUnavailable(f"OpenRouter HTTP {exc.code}") from exc
        text = data["choices"][0]["message"]["content"]
        return ProviderReply(action=parse_action_json(text), raw_text=text,
                             model=self.model, live=True)


class GeminiProvider:
    """Gemini AI Studio free tier fallback. Transport lands with the brain."""

    name = "gemini"

    def __init__(self, config: Config = DEFAULT_CONFIG) -> None:
        self.config = config
        self.model = config.gemini_model
        self.calls = 0
        self.base_url = GEMINI_BASE_URL

    def available(self) -> bool:
        return bool(self.config.api_key("gemini"))

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str]) -> ProviderReply:
        if not self.available():
            raise ProviderUnavailable("GEMINI_API_KEY is not set")
        raise ProviderUnavailable("Gemini transport not wired yet")


def make_provider(name: str, config: Config = DEFAULT_CONFIG) -> VisionProvider:
    providers = {"openrouter": OpenRouterProvider, "gemini": GeminiProvider}
    if name == "fake":
        return FakeVisionProvider()
    if name in providers:
        return providers[name](config)
    raise ValueError(f"unknown provider {name!r}")
