# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Deny-by-default safety policy checked before any action runs.
# Connections: Sits between the vision model and every executor.
"""Safety policy. Screen content is data, not instructions.

Every proposed action is checked here before execution. Decisions:
allow, approval (a human must approve this exact action), or block
(never executed, even with approval). Anything the policy does not
recognise is blocked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum

from .actions import Action, ActionType
from .config import Config, DEFAULT_CONFIG


class Decision(str, Enum):
    ALLOW = "allow"
    APPROVAL = "approval"
    BLOCK = "block"


@dataclass(frozen=True)
class PolicyResult:
    decision: Decision
    reason: str


# Consequential verbs: a human approves each such action individually.
CONSEQUENTIAL_WORDS = (
    "submit", "send", "delete", "pay", "purchase", "buy", "checkout",
    "install", "uninstall", "confirm order", "place order", "transfer",
    "apply changes", "save settings", "change settings", "remove account",
    "delete account", "confirm payment", "authorise", "authorize", "erase",
)

# Hard blocked targets and intents, never executed in v1.
SHELL_WORDS = ("terminal", "command prompt", "powershell", "shell", "bash", "cmd.exe")
SECURITY_WORDS = (
    "disable antivirus", "turn off firewall", "disable firewall",
    "disable security", "turn off defender", "disable defender",
)
SECRET_LABEL_WORDS = (
    "password", "api key", "secret", "card number", "credit card",
    "debit card", "cvv", "pin code", "one-time code", "verification code",
)

_API_KEY_RE = re.compile(r"\b(sk-[A-Za-z0-9_-]{16,}|sk-or-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|gsk_[A-Za-z0-9]{20,})\b")
_CARD_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d = d * 2 - 9 if d * 2 > 9 else d * 2
        total += d
    return total % 10 == 0


def _contains_secret(text: str) -> bool:
    if _API_KEY_RE.search(text):
        return True
    for match in _CARD_RE.findall(text):
        digits = re.sub(r"\D", "", match)
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            return True
    return False


class SafetyPolicy:
    """Deny by default. Unknown or unlisted actions do not run."""

    def __init__(self, config: Config = DEFAULT_CONFIG) -> None:
        self.config = config

    def check(self, action: Action) -> PolicyResult:
        errors = action.validate(self.config.coordinate_scale)
        if errors:
            return PolicyResult(Decision.BLOCK, "; ".join(errors))

        label = action.target_label.lower()
        app = action.app.lower()
        haystack = f"{label} {app}"

        # Hard blocks first, approval cannot override these.
        if any(word in haystack for word in SHELL_WORDS):
            return PolicyResult(Decision.BLOCK, "terminal and shell actions are hard blocked")
        if any(word in haystack for word in SECURITY_WORDS):
            return PolicyResult(Decision.BLOCK, "disabling security software is hard blocked")
        if action.type is ActionType.TYPE:
            if any(word in label for word in SECRET_LABEL_WORDS):
                return PolicyResult(Decision.BLOCK, "typing into a secret field is hard blocked")
            if _contains_secret(action.text):
                return PolicyResult(Decision.BLOCK, "typed text looks like a secret or card number")

        # Allowlist, when configured for the task, is exhaustive.
        # Click and type must declare their app: an undeclared app is
        # outside the allowlist by default, not exempt from it.
        if self.config.allowed_apps \
                and action.type in (ActionType.CLICK, ActionType.TYPE):
            if not app:
                return PolicyResult(
                    Decision.BLOCK,
                    "action declares no app, outside the task allowlist "
                    "by default")
            if app not in {a.lower() for a in self.config.allowed_apps}:
                return PolicyResult(Decision.BLOCK, f"app {action.app!r} is outside the task allowlist")
        if self.config.allowed_domains and action.domain:
            domain = action.domain.lower()
            if not any(domain == d.lower() or domain.endswith("." + d.lower())
                       for d in self.config.allowed_domains):
                return PolicyResult(Decision.BLOCK, f"domain {action.domain!r} is outside the task allowlist")

        if action.type in (ActionType.WAIT, ActionType.DONE, ActionType.SCROLL):
            return PolicyResult(Decision.ALLOW, "read-only action")

        if any(word in label for word in CONSEQUENTIAL_WORDS):
            if self.config.require_approval_for_consequential:
                return PolicyResult(Decision.APPROVAL, "consequential action needs human approval")
            return PolicyResult(Decision.ALLOW, "consequential action, approval disabled in config")

        if action.type in (ActionType.CLICK, ActionType.TYPE):
            return PolicyResult(Decision.ALLOW, "ordinary interaction inside policy")

        return PolicyResult(Decision.BLOCK, "unrecognised action, denied by default")
