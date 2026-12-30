# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: PyAutoGUI real desktop adapter, dry run by default.
# Connections: Executes policy-checked actions on the primary monitor
#              only, and captures it. Unit tested with a mock backend.
"""Real desktop adapter. Safe by construction:

- Dry run is the default. Real control needs both an explicit live
  flag on the adapter and dry_run=False in config.
- Every action is policy-checked inside the adapter, so no caller can
  bypass the safety policy by calling the adapter directly. Blocked
  actions never run. Consequential actions run only when the caller
  passes approved=True for that exact action.
- PyAutoGUI FAILSAFE stays on (mouse to a corner aborts) and PAUSE
  is set from config between actions.
- Primary monitor only. Coordinates map onto the primary screen's
  logical size and clicks outside it are refused.
- Real screen capture is gated behind the same live flag, because a
  screenshot is private even when nothing is clicked.
"""

from __future__ import annotations

import io
import time
from dataclasses import dataclass
from typing import Callable

from .actions import Action, ActionType
from .capture import Screenshot, process_png
from .config import Config, DEFAULT_CONFIG
from .coordinates import ScreenSize, to_logical
from .policy import Decision, SafetyPolicy


@dataclass(frozen=True)
class ExecutionResult:
    executed: bool  # True only when the real desktop was touched
    dry_run: bool
    decision: Decision
    reason: str
    description: str
    logical_x: int | None = None
    logical_y: int | None = None


class PyAutoGuiAdapter:
    """Executes actions through PyAutoGUI, or describes them in dry run.

    The backend is injectable for tests. When no backend is given,
    pyautogui is imported lazily on first live use, so importing this
    module never touches the desktop.
    """

    def __init__(self, config: Config = DEFAULT_CONFIG, live: bool = False,
                 backend=None, screen_size: ScreenSize | None = None,
                 policy: SafetyPolicy | None = None,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        self.config = config
        self.policy = policy or SafetyPolicy(config)
        self._backend = backend
        self._sleep = sleep
        # Live needs both switches. Either one off means dry run.
        self.dry_run = not (live and not config.dry_run)
        if backend is not None:
            self._configure_backend(backend)
        if screen_size is not None:
            self.screen_size = screen_size
        elif backend is not None:
            width, height = backend.size()
            self.screen_size = ScreenSize(int(width), int(height))
        else:
            self.screen_size = ScreenSize(config.default_screen_width,
                                          config.default_screen_height)

    def _configure_backend(self, backend) -> None:
        backend.FAILSAFE = True
        backend.PAUSE = self.config.action_pause_seconds

    def _load_backend(self):
        if self._backend is None:
            try:
                import pyautogui
            except ImportError as exc:
                raise RuntimeError(
                    "pyautogui is not installed, install the desktop extra"
                ) from exc
            self._configure_backend(pyautogui)
            width, height = pyautogui.size()  # primary monitor logical size
            self.screen_size = ScreenSize(int(width), int(height))
            self._backend = pyautogui
        return self._backend

    def capture(self) -> Screenshot:
        """Screenshot the primary monitor, redacted and downscaled.

        Refused in dry run: capturing a real screen is an explicit
        live act, even though it clicks nothing.
        """
        if self.dry_run:
            raise RuntimeError(
                "real screen capture needs the live flag and dry_run=False")
        backend = self._load_backend()
        image = backend.screenshot(
            region=(0, 0, self.screen_size.width, self.screen_size.height))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return process_png(buffer.getvalue(), self.screen_size, self.config)

    def execute(self, action: Action, approved: bool = False) -> ExecutionResult:
        """Policy-check, then run or describe one action."""
        result = self.policy.check(action)
        logical_x = logical_y = None
        if action.x is not None and action.y is not None \
                and action.is_valid(self.config.coordinate_scale):
            logical_x, logical_y = to_logical(
                action.x, action.y, self.screen_size,
                self.config.coordinate_scale)

        if result.decision is Decision.BLOCK:
            return ExecutionResult(
                executed=False, dry_run=self.dry_run, decision=result.decision,
                reason=result.reason,
                description=f"blocked, not executed: {action.summary()}",
                logical_x=logical_x, logical_y=logical_y)
        if result.decision is Decision.APPROVAL and not approved:
            return ExecutionResult(
                executed=False, dry_run=self.dry_run, decision=result.decision,
                reason=result.reason,
                description=f"waiting for human approval: {action.summary()}",
                logical_x=logical_x, logical_y=logical_y)

        description = self._describe(action, logical_x, logical_y)
        if self.dry_run:
            return ExecutionResult(
                executed=False, dry_run=True, decision=result.decision,
                reason=result.reason,
                description=f"dry run, would {description}",
                logical_x=logical_x, logical_y=logical_y)

        backend = self._load_backend()
        if action.type is ActionType.CLICK:
            self._require_inside(logical_x, logical_y)
            backend.click(logical_x, logical_y)
        elif action.type is ActionType.TYPE:
            if logical_x is not None and logical_y is not None:
                self._require_inside(logical_x, logical_y)
                backend.click(logical_x, logical_y)
            backend.write(action.text, interval=0.01)
        elif action.type is ActionType.SCROLL:
            self._require_inside(logical_x, logical_y)
            backend.scroll(action.scroll_amount, x=logical_x, y=logical_y)
        elif action.type is ActionType.WAIT:
            self._sleep(action.wait_seconds)
        elif action.type is ActionType.DONE:
            pass
        return ExecutionResult(
            executed=action.type is not ActionType.DONE,
            dry_run=False, decision=result.decision, reason=result.reason,
            description=description,
            logical_x=logical_x, logical_y=logical_y)

    def _require_inside(self, x: int | None, y: int | None) -> None:
        if x is None or y is None or not self.screen_size.contains(x, y):
            raise ValueError(
                f"point ({x}, {y}) is outside the primary monitor "
                f"{self.screen_size.width}x{self.screen_size.height}")

    def _describe(self, action: Action, logical_x: int | None,
                  logical_y: int | None) -> str:
        where = ""
        if logical_x is not None and logical_y is not None:
            where = f" at logical ({logical_x}, {logical_y})"
        if action.type is ActionType.CLICK:
            return f"click {action.target_label or 'element'}{where}"
        if action.type is ActionType.TYPE:
            return f"type {action.text!r}{where}"
        if action.type is ActionType.SCROLL:
            direction = "up" if action.scroll_amount > 0 else "down"
            return f"scroll {direction} {abs(action.scroll_amount)}{where}"
        if action.type is ActionType.WAIT:
            return f"wait {action.wait_seconds}s"
        return "finish, task done"
