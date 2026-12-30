# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Simulated desktop, provider and config tests.
# Connections: Covers simulated.py, providers.py, config.py.

import pytest

from screenpilot import Action, ActionType, Config, SimulatedDesktop, make_provider
from screenpilot.config import FREE_TIER_REQUESTS_PER_DAY
from screenpilot.providers import ProviderUnavailable, parse_action_json


def test_desktop_renders_png_screenshot():
    png = SimulatedDesktop().render_png()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png) > 1000


def test_click_navigates_and_state_is_ground_truth():
    desktop = SimulatedDesktop()
    mail = desktop.find("Mail")
    desktop.click(*mail.centre)
    assert desktop.current == "inbox"
    assert desktop.clicks == ["Mail"]


def test_typing_into_focused_field_updates_state():
    desktop = SimulatedDesktop()
    desktop.click(*desktop.find("Mail").centre)
    desktop.click(*desktop.find("Compose").centre)
    desktop.click(*desktop.find("Subject").centre)
    assert desktop.type_text("Invoice query")
    assert desktop.typed["Subject"] == "Invoice query"


def test_click_on_empty_space_changes_nothing():
    desktop = SimulatedDesktop()
    assert desktop.click(990, 990) is None
    assert desktop.current == "desktop"


def test_fake_provider_is_deterministic_and_offline():
    fake = make_provider("fake")
    reply = fake.next_action("Open Mail", b"png", [])
    assert reply.live is False
    assert reply.action.type is ActionType.DONE


def test_openrouter_without_key_is_unavailable(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    provider = make_provider("openrouter")
    assert provider.available() is False
    with pytest.raises(ProviderUnavailable):
        provider.next_action("Open Mail", b"png", [])


def test_openrouter_model_is_pinned_free():
    provider = make_provider("openrouter")
    assert provider.model.endswith(":free")


def test_gemini_without_key_is_unavailable(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ProviderUnavailable):
        make_provider("gemini").next_action("Open Mail", b"png", [])


def test_parse_action_json():
    action = parse_action_json(
        'Here is the action: {"type": "click", "x": 115, "y": 165, '
        '"target_label": "Mail", "reasoning": "open mail"}')
    assert action.type is ActionType.CLICK
    assert (action.x, action.y) == (115, 165)


def test_parse_action_json_rejects_garbage():
    with pytest.raises(ValueError):
        parse_action_json("no action here")


def test_live_call_cap_stays_inside_free_quota():
    config = Config()
    assert config.live_call_cap < FREE_TIER_REQUESTS_PER_DAY
    assert config.dry_run is True
    assert config.max_steps == 15
    assert config.temperature == 0.0
