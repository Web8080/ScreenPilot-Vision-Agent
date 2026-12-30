# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Executors the loop can act through, simulated and real.
# Connections: The loop policy-checks before calling execute, and each
#              executor checks again, so no caller can bypass policy
#              by reaching an executor directly.
"""Executors behind one interface: capture, screen text, execute."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .actions import Action, ActionType
from .capture import CallableCapture, Screenshot
from .config import Config, DEFAULT_CONFIG
from .coordinates import ScreenSize
from .desktop import PyAutoGuiAdapter
from .policy import Decision, SafetyPolicy
from .simulated import HEIGHT, WIDTH, SimulatedDesktop


@dataclass(frozen=True)
class StepOutcome:
    executed: bool  # True only when the action actually ran
    description: str


class Executor(Protocol):
    name: str
    dry_run: bool

    def capture(self) -> Screenshot:
        ...

    def screen_text(self) -> list[str]:
        """Visible text for injection scanning. Empty if unknown."""
        ...

    def execute(self, action: Action, approved: bool = False) -> StepOutcome:
        ...


class SimulatedExecutor:
    """Acts on the simulated desktop. Synthetic screens, real state."""

    name = "simulated"
    dry_run = False  # state really changes, on the simulated desktop

    def __init__(self, desktop: SimulatedDesktop,
                 config: Config = DEFAULT_CONFIG,
                 policy: SafetyPolicy | None = None) -> None:
        self.desktop = desktop
        self.config = config
        self.policy = policy or SafetyPolicy(config)
        self._capture = CallableCapture(
            desktop.render_png, ScreenSize(WIDTH, HEIGHT), config)
        self.scroll_offset = 0

    def capture(self) -> Screenshot:
        return self._capture.capture()

    def screen_text(self) -> list[str]:
        screen = self.desktop.screen
        return [screen.title, *(element.label for element in screen.elements)]

    def execute(self, action: Action, approved: bool = False) -> StepOutcome:
        result = self.policy.check(action)
        if result.decision is Decision.BLOCK:
            return StepOutcome(False, f"blocked, not executed: {result.reason}")
        if result.decision is Decision.APPROVAL and not approved:
            return StepOutcome(
                False, "waiting for human approval, not executed")

        if action.type is ActionType.CLICK:
            element = self.desktop.click(action.x, action.y)
            if element is None:
                return StepOutcome(
                    True, f"clicked empty space at ({action.x}, {action.y}), "
                          f"screen still {self.desktop.current}")
            return StepOutcome(
                True, f"clicked {element.label!r}, "
                      f"screen now {self.desktop.current}")
        if action.type is ActionType.TYPE:
            if action.x is not None and action.y is not None:
                self.desktop.click(action.x, action.y)
            if self.desktop.type_text(action.text):
                field_label = self.desktop.focused.label \
                    if self.desktop.focused else "field"
                return StepOutcome(True, f"typed into {field_label!r}")
            return StepOutcome(
                False, "type failed, no field is focused on screen "
                       f"{self.desktop.current}")
        if action.type is ActionType.SCROLL:
            self.scroll_offset += action.scroll_amount
            return StepOutcome(
                True, f"scrolled {action.scroll_amount}, "
                      f"offset now {self.scroll_offset}")
        if action.type is ActionType.WAIT:
            # Simulated wait is instant. A real wait would only slow
            # tests, and the step cap still bounds waiting loops.
            return StepOutcome(True, f"waited {action.wait_seconds}s (simulated)")
        return StepOutcome(False, "model claims the task is done")


class AdapterExecutor:
    """Acts through the PyAutoGUI adapter, dry run by default.

    Screen text is empty: there is no OCR in v1, so injection
    scanning covers simulated screens only. The policy, hard blocks
    and approval gate still apply to every proposed action.
    """

    name = "pyautogui"

    def __init__(self, adapter: PyAutoGuiAdapter) -> None:
        self.adapter = adapter

    @property
    def dry_run(self) -> bool:
        return self.adapter.dry_run

    def capture(self) -> Screenshot:
        return self.adapter.capture()

    def screen_text(self) -> list[str]:
        return []

    def execute(self, action: Action, approved: bool = False) -> StepOutcome:
        result = self.adapter.execute(action, approved=approved)
        return StepOutcome(executed=result.executed,
                           description=result.description)
