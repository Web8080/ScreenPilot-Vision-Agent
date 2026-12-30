# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Structured action schema shared by providers, policy and executors.
# Connections: Produced by providers via the brain, checked by policy,
#              run by the simulated desktop and the PyAutoGUI adapter.
"""One structured next action from the vision model.

Coordinates are normalized 0 to 1000 on both axes, independent of the
real screen size and display scaling. Validation is strict: a model
reply that does not fit the schema is rejected, never guessed at.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

COORDINATE_SCALE = 1000
MAX_TEXT_CHARS = 2000
MAX_LABEL_CHARS = 200
MAX_REASONING_CHARS = 1000
MAX_WAIT_SECONDS = 10.0
MAX_SCROLL_AMOUNT = 20


class ActionType(str, Enum):
    CLICK = "click"
    TYPE = "type"
    SCROLL = "scroll"
    WAIT = "wait"
    DONE = "done"


# JSON schema for the action object, shared with providers that support
# structured output and documented for those that only take a prompt.
ACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["type"],
    "properties": {
        "type": {"type": "string",
                 "enum": [t.value for t in ActionType]},
        "x": {"type": "integer", "minimum": 0, "maximum": COORDINATE_SCALE},
        "y": {"type": "integer", "minimum": 0, "maximum": COORDINATE_SCALE},
        "text": {"type": "string", "maxLength": MAX_TEXT_CHARS},
        "scroll_amount": {"type": "integer",
                          "minimum": -MAX_SCROLL_AMOUNT,
                          "maximum": MAX_SCROLL_AMOUNT},
        "wait_seconds": {"type": "number", "exclusiveMinimum": 0,
                         "maximum": MAX_WAIT_SECONDS},
        "target_label": {"type": "string", "maxLength": MAX_LABEL_CHARS},
        "app": {"type": "string", "maxLength": MAX_LABEL_CHARS},
        "domain": {"type": "string", "maxLength": MAX_LABEL_CHARS},
        "reasoning": {"type": "string", "maxLength": MAX_REASONING_CHARS},
    },
}

_FIELDS = frozenset(ACTION_SCHEMA["properties"])


def _coerce_coordinate(name: str, value: Any) -> int | None:
    """Accept ints and integral floats. Reject bools, strings, fractions."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got a boolean")
    if isinstance(value, float):
        if not value.is_integer():
            raise ValueError(f"{name}={value} is not a whole coordinate")
        value = int(value)
    if not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {type(value).__name__}")
    return value


@dataclass(frozen=True)
class Action:
    """A single proposed action. Coordinates are normalized 0 to 1000."""

    type: ActionType
    x: int | None = None
    y: int | None = None
    text: str = ""
    scroll_amount: int = 0  # positive scrolls up, negative down
    wait_seconds: float = 1.0
    target_label: str = ""  # visible label of the element acted on, if known
    app: str = ""  # app or window the action targets, if known
    domain: str = ""  # web domain the action targets, if known
    reasoning: str = ""

    def validate(self, coordinate_scale: int = COORDINATE_SCALE) -> list[str]:
        """Return validation errors. Empty list means the action is well formed."""
        errors: list[str] = []
        if not isinstance(self.type, ActionType):
            return [f"unknown action type {self.type!r}"]

        for name, value in (("x", self.x), ("y", self.y)):
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, int):
                    errors.append(f"{name} must be an integer coordinate")
                elif not 0 <= value <= coordinate_scale:
                    errors.append(f"{name}={value} outside 0 to {coordinate_scale}")

        if self.type in (ActionType.CLICK, ActionType.SCROLL):
            for name, value in (("x", self.x), ("y", self.y)):
                if value is None:
                    errors.append(f"{self.type.value} action missing {name}")
        if self.type is ActionType.CLICK and self.text:
            errors.append("click action must not carry text")
        if self.type is ActionType.TYPE:
            if not self.text:
                errors.append("type action missing text")
            if len(self.text) > MAX_TEXT_CHARS:
                errors.append(f"type text longer than {MAX_TEXT_CHARS} characters")
        if self.type is ActionType.SCROLL:
            if isinstance(self.scroll_amount, bool) \
                    or not isinstance(self.scroll_amount, int):
                errors.append("scroll_amount must be an integer")
            elif self.scroll_amount == 0:
                errors.append("scroll action needs a non-zero scroll_amount")
            elif abs(self.scroll_amount) > MAX_SCROLL_AMOUNT:
                errors.append(
                    f"scroll_amount outside -{MAX_SCROLL_AMOUNT} to {MAX_SCROLL_AMOUNT}")
        if self.type is ActionType.WAIT:
            if isinstance(self.wait_seconds, bool) \
                    or not isinstance(self.wait_seconds, (int, float)):
                errors.append("wait_seconds must be a number")
            elif not 0 < self.wait_seconds <= MAX_WAIT_SECONDS:
                errors.append(f"wait_seconds outside 0 to {MAX_WAIT_SECONDS}")
        if len(self.target_label) > MAX_LABEL_CHARS:
            errors.append(f"target_label longer than {MAX_LABEL_CHARS} characters")
        if len(self.reasoning) > MAX_REASONING_CHARS:
            errors.append(f"reasoning longer than {MAX_REASONING_CHARS} characters")
        return errors

    def is_valid(self, coordinate_scale: int = COORDINATE_SCALE) -> bool:
        return not self.validate(coordinate_scale)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"type": self.type.value}
        if self.x is not None:
            data["x"] = self.x
        if self.y is not None:
            data["y"] = self.y
        if self.text:
            data["text"] = self.text
        if self.type is ActionType.SCROLL:
            data["scroll_amount"] = self.scroll_amount
        if self.type is ActionType.WAIT:
            data["wait_seconds"] = self.wait_seconds
        for name in ("target_label", "app", "domain", "reasoning"):
            value = getattr(self, name)
            if value:
                data[name] = value
        return data

    @classmethod
    def from_dict(cls, data: Any) -> "Action":
        """Build and validate an Action from decoded model JSON.

        Raises ValueError naming every problem. Unknown fields are
        rejected so a model cannot smuggle extra instructions past
        the schema.
        """
        if not isinstance(data, dict):
            raise ValueError("action must be a JSON object")
        unknown = sorted(set(data) - _FIELDS)
        if unknown:
            raise ValueError(f"unknown action fields: {', '.join(unknown)}")
        raw_type = data.get("type")
        if not isinstance(raw_type, str):
            raise ValueError("action missing string field 'type'")
        try:
            action_type = ActionType(raw_type.strip().lower())
        except ValueError:
            allowed = ", ".join(t.value for t in ActionType)
            raise ValueError(
                f"unknown action type {raw_type!r}, allowed: {allowed}") from None

        def text_field(name: str) -> str:
            value = data.get(name, "")
            if value is None:
                return ""
            if not isinstance(value, str):
                raise ValueError(f"{name} must be a string")
            return value

        scroll_amount = data.get("scroll_amount", 0)
        if isinstance(scroll_amount, float) and scroll_amount.is_integer():
            scroll_amount = int(scroll_amount)
        wait_seconds = data.get("wait_seconds", 1.0)
        if isinstance(wait_seconds, bool) \
                or not isinstance(wait_seconds, (int, float)):
            raise ValueError("wait_seconds must be a number")

        action = cls(
            type=action_type,
            x=_coerce_coordinate("x", data.get("x")),
            y=_coerce_coordinate("y", data.get("y")),
            text=text_field("text"),
            scroll_amount=scroll_amount,
            wait_seconds=float(wait_seconds),
            target_label=text_field("target_label"),
            app=text_field("app"),
            domain=text_field("domain"),
            reasoning=text_field("reasoning"),
        )
        errors = action.validate()
        if errors:
            raise ValueError("; ".join(errors))
        return action

    def summary(self) -> str:
        """Short one-line description for history and audit records."""
        parts = [self.type.value]
        if self.x is not None and self.y is not None:
            parts.append(f"at ({self.x}, {self.y})")
        if self.target_label:
            parts.append(f"on {self.target_label!r}")
        if self.type is ActionType.TYPE:
            parts.append(f"text {self.text!r}")
        if self.type is ActionType.SCROLL:
            parts.append(f"amount {self.scroll_amount}")
        if self.type is ActionType.WAIT:
            parts.append(f"{self.wait_seconds}s")
        return " ".join(parts)
