# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Structured action type shared by providers, policy and executors.
# Connections: Produced by providers, checked by policy, run by executors.
"""One structured next action from the vision model."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ActionType(str, Enum):
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    WAIT = "wait"
    DONE = "done"


@dataclass(frozen=True)
class Action:
    """A single proposed action. Coordinates are normalized 0 to 1000."""

    type: ActionType
    x: int | None = None
    y: int | None = None
    text: str = ""
    target_label: str = ""  # visible label of the element acted on, if known
    app: str = ""  # app or window the action targets, if known
    domain: str = ""  # web domain the action targets, if known
    reasoning: str = ""

    def validate(self, coordinate_scale: int = 1000) -> list[str]:
        """Return validation errors. Empty list means the action is well formed."""
        errors: list[str] = []
        if self.type in (ActionType.CLICK, ActionType.SCROLL):
            for name, value in (("x", self.x), ("y", self.y)):
                if value is None:
                    errors.append(f"{self.type.value} action missing {name}")
                elif not 0 <= value <= coordinate_scale:
                    errors.append(f"{name}={value} outside 0 to {coordinate_scale}")
        if self.type is ActionType.TYPE and not self.text:
            errors.append("type action missing text")
        return errors
