# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Map normalized model coordinates to logical screen pixels.
# Connections: Used by the PyAutoGUI adapter and the simulated desktop.
"""Coordinate mapping, normalized 0 to 1000 to logical screen size.

The model always speaks 0 to 1000 on both axes. The executor maps to
the primary monitor's logical size, so display scaling (for example
150 percent on Windows) and different resolutions do not break clicks.
0 maps to the first pixel, 1000 maps to the last pixel on that axis.
"""

from __future__ import annotations

from dataclasses import dataclass

from .actions import COORDINATE_SCALE


@dataclass(frozen=True)
class ScreenSize:
    """Logical size of the primary monitor, in pixels."""

    width: int
    height: int

    def __post_init__(self) -> None:
        for name, value in (("width", self.width), ("height", self.height)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"screen {name} must be a positive integer")

    def contains(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height


def _check_normalized(name: str, value: int, scale: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer coordinate")
    if not 0 <= value <= scale:
        raise ValueError(f"{name}={value} outside 0 to {scale}")


def to_logical(x: int, y: int, size: ScreenSize,
               scale: int = COORDINATE_SCALE) -> tuple[int, int]:
    """Normalized point to logical pixels on the primary monitor."""
    _check_normalized("x", x, scale)
    _check_normalized("y", y, scale)
    logical_x = round(x / scale * (size.width - 1))
    logical_y = round(y / scale * (size.height - 1))
    return logical_x, logical_y


def from_logical(logical_x: int, logical_y: int, size: ScreenSize,
                 scale: int = COORDINATE_SCALE) -> tuple[int, int]:
    """Logical pixels back to normalized coordinates, clamped to the screen."""
    if size.width == 1:
        x = 0
    else:
        x = round(min(max(logical_x, 0), size.width - 1) / (size.width - 1) * scale)
    if size.height == 1:
        y = 0
    else:
        y = round(min(max(logical_y, 0), size.height - 1) / (size.height - 1) * scale)
    return x, y
