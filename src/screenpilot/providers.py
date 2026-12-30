# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Vision providers behind one interface, with a shared call budget.
# Connections: OpenRouter default free, Gemini AI Studio fallback via the
#              google-genai SDK, offline fake for tests and CI.
"""Vision providers behind one interface.

Keys come from the environment only, never from code or the repo.
Free tier only: no payment, no extra accounts or keys to evade limits.
On a 429 the provider stops for the day and the run reports it.
Failed calls count against free quota, so the budget counts attempts.
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from typing import Callable, Protocol

from .actions import Action
from .config import OPENROUTER_BASE_URL, Config, DEFAULT_CONFIG


class ProviderUnavailable(RuntimeError):
    """No key, quota exhausted, or the provider cannot be used."""


@dataclass
class ProviderReply:
    action: Action
    raw_text: str
    model: str
    live: bool  # False for the offline fake, so results never blend
    cached: bool = False  # True when served from the brain response cache


class VisionProvider(Protocol):
    name: str
    model: str
    calls: int

    def available(self) -> bool:
        ...

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str],
                    system_instruction: str = "") -> ProviderReply:
        ...


class LiveCallBudget:
    """Shared live call cap and pacing across every live provider.

    One budget object can be injected into several providers so a run
    that falls back from OpenRouter to Gemini still stays inside the
    daily cap. Pacing keeps requests inside the per-minute free limit.
    """

    def __init__(self, config: Config = DEFAULT_CONFIG,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.config = config
        self.calls = 0
        self._clock = clock
        self._sleep = sleep
        self._last_call_at: float | None = None

    @property
    def remaining(self) -> int:
        return max(0, self.config.live_call_cap - self.calls)

    def reserve(self, provider_name: str) -> None:
        """Count one attempted live call, pacing it if needed.

        Raises ProviderUnavailable when the daily cap is reached.
        The call is counted before it is made, because failed calls
        count against free quota too.
        """
        if self.calls >= self.config.live_call_cap:
            raise ProviderUnavailable(
                f"live call cap {self.config.live_call_cap} reached, "
                f"stopping {provider_name} for today")
        if self._last_call_at is not None and self.config.requests_per_minute > 0:
            minimum_gap = 60.0 / self.config.requests_per_minute
            wait = minimum_gap - (self._clock() - self._last_call_at)
            if wait > 0:
                self._sleep(wait)
        self.calls += 1
        self._last_call_at = self._clock()


class FakeVisionProvider:
    """Offline deterministic provider for tests and CI. No network, no key."""

    name = "fake"
    model = "fake-offline"

    def __init__(self, script: list[Action] | None = None) -> None:
        self.script = list(script or [])
        self.calls = 0
        self.last_task = ""
        self.last_history: list[str] = []
        self.last_system_instruction = ""

    def available(self) -> bool:
        return True

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str],
                    system_instruction: str = "") -> ProviderReply:
        self.calls += 1
        self.last_task = task
        self.last_history = list(history)
        self.last_system_instruction = system_instruction
        if self.script:
            action = self.script.pop(0)
        else:
            from .actions import ActionType
            action = Action(ActionType.DONE, reasoning="fake script exhausted")
        return ProviderReply(action=action, raw_text=json.dumps(action.to_dict()),
                             model=self.model, live=False)


def parse_action_json(text: str) -> Action:
    """Parse and validate the model's JSON action.

    Raises ValueError on bad output. The first JSON object in the
    reply is used, so a model that wraps its answer in prose or a
    code fence still parses, but the object itself must fit the
    action schema exactly.
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("empty model reply")
    start = text.find("{")
    if start < 0:
        raise ValueError("no JSON object in model reply")
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"model reply is not valid JSON: {exc.msg}") from exc
    return Action.from_dict(data)


def build_user_prompt(task: str, history: list[str]) -> str:
    """Task and history block sent with every screenshot."""
    lines = [f"Task: {task}"]
    if history:
        lines.append("History of actions already taken, oldest first:")
        lines.extend(f"{i}. {entry}" for i, entry in enumerate(history, 1))
    else:
        lines.append("History: no actions taken yet.")
    lines.append(
        "Look at the screenshot and reply with one JSON action only, "
        "no prose, in exactly this shape: "
        '{"type": "click|type|scroll|wait|done", "x": 0, "y": 0, '
        '"text": "", "scroll_amount": 0, "wait_seconds": 1, '
        '"target_label": "", "app": "", "domain": "", "reasoning": ""}. '
        "Coordinates x and y are integers from 0 to 1000. "
        "Include only the fields the action needs.")
    return "\n".join(lines)


class OpenRouterProvider:
    """OpenRouter chat completions with a pinned free vision model."""

    name = "openrouter"

    def __init__(self, config: Config = DEFAULT_CONFIG,
                 budget: LiveCallBudget | None = None,
                 opener: Callable = urllib.request.urlopen) -> None:
        self.config = config
        self.model = config.openrouter_model
        self.budget = budget or LiveCallBudget(config)
        self._opener = opener

    @property
    def calls(self) -> int:
        return self.budget.calls

    def available(self) -> bool:
        return bool(self.config.api_key("openrouter"))

    def build_request(self, task: str, screenshot_png: bytes,
                      history: list[str],
                      system_instruction: str = "") -> dict:
        image_url = "data:image/png;base64," + base64.b64encode(screenshot_png).decode()
        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": [
            {"type": "text", "text": build_user_prompt(task, history)},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]})
        return {
            "model": self.model,
            "temperature": self.config.temperature,
            "messages": messages,
        }

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str],
                    system_instruction: str = "") -> ProviderReply:
        key = self.config.api_key("openrouter")
        if not key:
            raise ProviderUnavailable("OPENROUTER_API_KEY is not set")
        self.budget.reserve(self.name)
        payload = json.dumps(
            self.build_request(task, screenshot_png, history,
                               system_instruction)).encode()
        request = urllib.request.Request(
            f"{OPENROUTER_BASE_URL}/chat/completions", data=payload,
            headers={"Authorization": f"Bearer {key}",
                     "Content-Type": "application/json"})
        try:
            with self._opener(
                    request, timeout=self.config.request_timeout_seconds) as response:
                data = json.loads(response.read())
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderUnavailable(
                    "OpenRouter returned 429, free quota exhausted for today, "
                    "stopping this provider") from exc
            raise ProviderUnavailable(f"OpenRouter HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ProviderUnavailable(f"OpenRouter unreachable: {exc}") from exc
        try:
            text = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderUnavailable(
                "OpenRouter reply had no message content") from exc
        return ProviderReply(action=parse_action_json(text), raw_text=text,
                             model=self.model, live=True)


class GeminiProvider:
    """Gemini AI Studio free tier fallback, google-genai SDK.

    The SDK is imported lazily and the client factory is injectable,
    so tests run offline with a mock client and no key. The deprecated
    google-generativeai SDK is never used.
    """

    name = "gemini"

    def __init__(self, config: Config = DEFAULT_CONFIG,
                 budget: LiveCallBudget | None = None,
                 client_factory: Callable[[str], object] | None = None) -> None:
        self.config = config
        self.model = config.gemini_model
        self.budget = budget or LiveCallBudget(config)
        self._client_factory = client_factory
        self._client = None

    @property
    def calls(self) -> int:
        return self.budget.calls

    def available(self) -> bool:
        return bool(self.config.api_key("gemini"))

    def _make_client(self, key: str):
        if self._client_factory is not None:
            return self._client_factory(key)
        try:
            from google import genai
        except ImportError as exc:
            raise ProviderUnavailable(
                "google-genai SDK is not installed, "
                "install the gemini extra") from exc
        return genai.Client(api_key=key)

    def build_contents(self, task: str, screenshot_png: bytes,
                       history: list[str]) -> list:
        """Prompt plus screenshot parts, in google-genai content shape."""
        prompt = build_user_prompt(task, history)
        try:
            from google.genai import types
            image_part = types.Part.from_bytes(
                data=screenshot_png, mime_type="image/png")
        except ImportError:
            # SDK absent (offline tests with a mock client): pass a plain
            # description the mock can assert on. A real client is only
            # built when the SDK is installed, so this never goes live.
            image_part = {"mime_type": "image/png",
                          "data_bytes": len(screenshot_png)}
        return [prompt, image_part]

    def next_action(self, task: str, screenshot_png: bytes,
                    history: list[str],
                    system_instruction: str = "") -> ProviderReply:
        key = self.config.api_key("gemini")
        if not key:
            raise ProviderUnavailable("GEMINI_API_KEY is not set")
        if self._client is None:
            self._client = self._make_client(key)
        self.budget.reserve(self.name)
        config_kwargs = {
            "temperature": self.config.temperature,
            "response_mime_type": "application/json",
        }
        if system_instruction:
            config_kwargs["system_instruction"] = system_instruction
        try:
            from google.genai import types
            generate_config = types.GenerateContentConfig(**config_kwargs)
        except ImportError:
            generate_config = config_kwargs
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=self.build_contents(task, screenshot_png, history),
                config=generate_config)
        except ProviderUnavailable:
            raise
        except Exception as exc:  # SDK errors vary by version, surface plainly
            message = str(exc)
            if "429" in message or "RESOURCE_EXHAUSTED" in message:
                raise ProviderUnavailable(
                    "Gemini free quota exhausted for today, "
                    "stopping this provider") from exc
            raise ProviderUnavailable(f"Gemini call failed: {message}") from exc
        text = getattr(response, "text", "") or ""
        return ProviderReply(action=parse_action_json(text), raw_text=text,
                             model=self.model, live=True)


def make_provider(name: str, config: Config = DEFAULT_CONFIG,
                  budget: LiveCallBudget | None = None,
                  script: list[Action] | None = None) -> VisionProvider:
    """Build a provider by name. Live providers share one budget if given."""
    lowered = name.lower()
    if lowered == "fake":
        return FakeVisionProvider(script)
    if lowered == "openrouter":
        return OpenRouterProvider(config, budget=budget)
    if lowered == "gemini":
        return GeminiProvider(config, budget=budget)
    raise ValueError(f"unknown provider {name!r}")


def cached_reply(reply: ProviderReply) -> ProviderReply:
    return replace(reply, cached=True)
