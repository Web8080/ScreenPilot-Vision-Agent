# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: PyAutoGUI adapter tests with a mock backend, dry run first.
# Connections: Covers desktop.py. No real mouse, keyboard or screen
#              is touched in this file.

import pytest
from PIL import Image

from screenpilot import Action, ActionType, Config, Decision, PyAutoGuiAdapter


class MockBackend:
    """Records every call the adapter would make on a real desktop."""

    def __init__(self, width=1920, height=1080):
        self._size = (width, height)
        self.FAILSAFE = False
        self.PAUSE = 0
        self.calls = []

    def size(self):
        return self._size

    def click(self, x, y):
        self.calls.append(("click", x, y))

    def write(self, text, interval=0):
        self.calls.append(("write", text, interval))

    def scroll(self, amount, x=None, y=None):
        self.calls.append(("scroll", amount, x, y))

    def screenshot(self, region=None):
        self.calls.append(("screenshot", region))
        return Image.new("RGB", (region[2], region[3]), (10, 20, 30))


CLICK_MAIL = Action(ActionType.CLICK, x=115, y=165, target_label="Mail",
                    app="Desktop")


def live_adapter(backend, **kwargs):
    return PyAutoGuiAdapter(Config(dry_run=False), live=True,
                            backend=backend, **kwargs)


def test_dry_run_is_the_default_and_touches_nothing():
    backend = MockBackend()
    adapter = PyAutoGuiAdapter(backend=backend)
    assert adapter.dry_run is True
    result = adapter.execute(CLICK_MAIL)
    assert result.executed is False
    assert result.decision is Decision.ALLOW
    assert "dry run, would click Mail" in result.description
    assert backend.calls == []


def test_live_needs_both_switches():
    backend = MockBackend()
    # Live flag alone is not enough while config says dry run.
    assert PyAutoGuiAdapter(live=True, backend=backend).dry_run is True
    # Config alone is not enough without the explicit live flag.
    assert PyAutoGuiAdapter(Config(dry_run=False),
                            backend=backend).dry_run is True
    assert live_adapter(backend).dry_run is False


def test_failsafe_and_pause_are_configured_on_the_backend():
    backend = MockBackend()
    PyAutoGuiAdapter(Config(action_pause_seconds=0.5), backend=backend)
    assert backend.FAILSAFE is True
    assert backend.PAUSE == 0.5


def test_live_click_maps_to_primary_monitor_pixels():
    backend = MockBackend(1920, 1080)
    result = live_adapter(backend).execute(CLICK_MAIL)
    assert result.executed is True
    assert (result.logical_x, result.logical_y) == (221, 178)
    assert backend.calls == [("click", 221, 178)]


def test_live_type_scroll_wait_and_done():
    backend = MockBackend()
    sleeps = []
    adapter = live_adapter(backend, sleep=sleeps.append)
    adapter.execute(Action(ActionType.TYPE, x=500, y=300,
                           text="Invoice query", target_label="Subject"))
    adapter.execute(Action(ActionType.SCROLL, x=500, y=500, scroll_amount=-3))
    adapter.execute(Action(ActionType.WAIT, wait_seconds=2))
    done = adapter.execute(Action(ActionType.DONE, reasoning="visible"))
    assert backend.calls[0] == ("click", 960, 324)
    assert backend.calls[1][0:2] == ("write", "Invoice query")
    assert backend.calls[2] == ("scroll", -3, 960, 540)
    assert sleeps == [2]
    assert done.executed is False


def test_blocked_action_never_runs_even_live_and_approved():
    backend = MockBackend()
    adapter = live_adapter(backend)
    result = adapter.execute(
        Action(ActionType.CLICK, x=100, y=100, target_label="Terminal"),
        approved=True)
    assert result.decision is Decision.BLOCK
    assert result.executed is False
    assert backend.calls == []


def test_consequential_action_needs_per_action_approval():
    backend = MockBackend()
    adapter = live_adapter(backend)
    send = Action(ActionType.CLICK, x=100, y=100, target_label="Send")
    refused = adapter.execute(send)
    assert refused.decision is Decision.APPROVAL
    assert refused.executed is False
    assert backend.calls == []
    approved = adapter.execute(send, approved=True)
    assert approved.executed is True
    assert backend.calls == [("click", 192, 108)]


def test_invalid_action_is_blocked_not_executed():
    backend = MockBackend()
    result = live_adapter(backend).execute(
        Action(ActionType.CLICK, x=5000, y=10, target_label="Mail"))
    assert result.decision is Decision.BLOCK
    assert backend.calls == []


def test_capture_is_primary_monitor_only_and_downscaled():
    backend = MockBackend(1920, 1080)
    shot = live_adapter(backend).capture()
    assert backend.calls == [("screenshot", (0, 0, 1920, 1080))]
    assert (shot.width, shot.height) == (1280, 720)
    assert shot.screen_size.width == 1920


def test_capture_refused_in_dry_run():
    adapter = PyAutoGuiAdapter(backend=MockBackend())
    with pytest.raises(RuntimeError, match="live flag"):
        adapter.capture()
