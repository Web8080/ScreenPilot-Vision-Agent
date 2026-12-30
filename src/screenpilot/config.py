# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Single source of truth for every cap, threshold and default.
# Connections: Used by policy, providers, simulated desktop and the agent loop.
"""Central configuration. Every cap and threshold lives in this file only."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# Pinned free vision model, verified against the live OpenRouter model list
# on 2026-12-30. A pinned id, never the random free router, so runs repeat.
OPENROUTER_MODEL = "google/gemma-4-31b-it:free"
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"

# Free tier limits, OpenRouter, account with under 10 credits bought:
# 20 requests a minute, 50 a day, failed calls count. The live call cap
# below keeps a full build day inside quota with headroom.
FREE_TIER_REQUESTS_PER_MINUTE = 20
FREE_TIER_REQUESTS_PER_DAY = 50


@dataclass(frozen=True)
class Config:
    """All run caps and thresholds. Change values here, nowhere else."""

    # Agent loop caps
    max_steps: int = 15
    wall_clock_seconds: float = 300.0
    action_pause_seconds: float = 0.5
    no_progress_limit: int = 3
    repeated_action_limit: int = 3

    # Live provider budget
    live_call_cap: int = 30
    requests_per_minute: int = FREE_TIER_REQUESTS_PER_MINUTE
    temperature: float = 0.0
    request_timeout_seconds: float = 60.0

    # Screenshot handling: downscale to fit these bounds before sending
    screenshot_max_width: int = 1280
    screenshot_max_height: int = 800
    coordinate_scale: int = 1000  # model coordinates are 0 to 1000
    # Zones painted out before a screenshot leaves the machine, each
    # (x, y, width, height) in normalized 0 to 1000 coordinates.
    redaction_zones: tuple[tuple[int, int, int, int], ...] = field(default_factory=tuple)

    # Dry-run mapping target when no real screen size is known yet
    default_screen_width: int = 1920
    default_screen_height: int = 1080

    # Safety defaults: dry run unless a live flag and approval say otherwise
    dry_run: bool = True
    require_approval_for_consequential: bool = True
    allowed_apps: tuple[str, ...] = field(default_factory=tuple)
    allowed_domains: tuple[str, ...] = field(default_factory=tuple)

    # Audit trail file, hash-linked JSONL. Screenshot hashes only.
    audit_path: str = "screenpilot-audit.jsonl"

    # Providers
    provider: str = "openrouter"
    openrouter_model: str = OPENROUTER_MODEL
    gemini_model: str = GEMINI_MODEL

    def api_key(self, provider: str | None = None) -> str:
        """Read a provider key from the environment. Never stored in code."""
        name = (provider or self.provider).lower()
        env_name = {"openrouter": "OPENROUTER_API_KEY", "gemini": "GEMINI_API_KEY"}.get(name)
        if env_name is None:
            return ""
        return os.environ.get(env_name, "").strip()


DEFAULT_CONFIG = Config()
