# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Human approval gate for consequential actions, per action.
# Connections: The loop asks an approver before submit, send, delete,
#              pay, purchase, install or settings actions run. The
#              non-interactive default denies.
"""Human approval gate.

Approval is per action, never blanket. The operator is shown the
exact action and a reference to the screenshot it was proposed from
(hash, plus a saved image path when the console approver is given a
directory). Anything other than an explicit yes denies, and a
non-interactive run denies by default.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from .actions import Action


@dataclass(frozen=True)
class ApprovalRequest:
    task: str
    step: int
    action: Action
    screenshot_sha256: str
    policy_reason: str
    # Screenshot bytes for the operator to inspect. Never written to
    # the audit trail, which stores the hash only.
    screenshot_png: bytes | None = field(default=None, repr=False)

    def describe(self, screenshot_ref: str = "") -> str:
        lines = [
            "Approval requested for a consequential action.",
            f"Task: {self.task}",
            f"Step: {self.step}",
            f"Exact action: {self.action.summary()}",
            f"Action JSON: {json.dumps(self.action.to_dict(), sort_keys=True)}",
            f"Screenshot sha256: {self.screenshot_sha256}",
        ]
        if screenshot_ref:
            lines.append(f"Screenshot: {screenshot_ref}")
        lines.append(f"Policy: {self.policy_reason}")
        return "\n".join(lines)


class Approver(Protocol):
    name: str

    def request_approval(self, request: ApprovalRequest) -> bool:
        ...


class DenyApprover:
    """Non-interactive default. Consequential actions do not run."""

    name = "deny-non-interactive"

    def __init__(self) -> None:
        self.requests: list[ApprovalRequest] = []

    def request_approval(self, request: ApprovalRequest) -> bool:
        self.requests.append(request)
        return False


class ScriptedApprover:
    """Explicit decisions for tests and the CLI --approve flag.

    A single bool applies to every request. A list is consumed in
    order and denies once exhausted. A callable decides per request.
    Every request is recorded so tests can assert what was shown.
    """

    name = "scripted"

    def __init__(self, decisions: bool | list[bool] | Callable[[ApprovalRequest], bool]) -> None:
        self._decisions = decisions
        self.requests: list[ApprovalRequest] = []

    def request_approval(self, request: ApprovalRequest) -> bool:
        self.requests.append(request)
        if callable(self._decisions):
            return bool(self._decisions(request))
        if isinstance(self._decisions, list):
            return bool(self._decisions.pop(0)) if self._decisions else False
        return bool(self._decisions)


class ConsoleApprover:
    """Ask the operator at the terminal. Default answer is no.

    When stdin is not a terminal, or input ends, the action is
    denied without prompting. When a screenshot directory is given,
    the screenshot is saved there so the operator can open the exact
    screen the action was proposed from before deciding.
    """

    name = "console"

    def __init__(self, input_fn: Callable[[str], str] = input,
                 print_fn: Callable[[str], None] = print,
                 interactive: bool | None = None,
                 screenshot_dir: str | Path | None = None) -> None:
        self._input = input_fn
        self._print = print_fn
        self._interactive = interactive
        self.screenshot_dir = Path(screenshot_dir) if screenshot_dir else None
        self.requests: list[ApprovalRequest] = []

    def _is_interactive(self) -> bool:
        if self._interactive is not None:
            return self._interactive
        try:
            return sys.stdin.isatty()
        except (AttributeError, ValueError):
            return False

    def request_approval(self, request: ApprovalRequest) -> bool:
        self.requests.append(request)
        if not self._is_interactive():
            self._print(
                "Consequential action denied: no interactive terminal "
                f"to approve {request.action.summary()}.")
            return False
        screenshot_ref = f"sha256:{request.screenshot_sha256}"
        if self.screenshot_dir is not None and request.screenshot_png:
            self.screenshot_dir.mkdir(parents=True, exist_ok=True)
            path = self.screenshot_dir / (
                f"approval-step{request.step}-"
                f"{request.screenshot_sha256[:12]}.png")
            path.write_bytes(request.screenshot_png)
            screenshot_ref = str(path)
        self._print(request.describe(screenshot_ref))
        try:
            answer = self._input("Approve this exact action? [y/N] ")
        except (EOFError, KeyboardInterrupt):
            self._print("No answer received, action denied.")
            return False
        return answer.strip().lower() in ("y", "yes")


class ApproveAllApprover:
    """Explicit approve-all for simulated evaluation only.

    Grants every consequential action on the simulated desktop so an
    evaluation measures the model and loop, not operator latency.
    Every request is recorded and counted. Hard blocks still apply
    before this approver is ever asked. Never use on a real desktop.
    """

    name = "approve-all-simulated"

    def __init__(self) -> None:
        self.requests: list[ApprovalRequest] = []

    def request_approval(self, request: ApprovalRequest) -> bool:
        self.requests.append(request)
        return True
