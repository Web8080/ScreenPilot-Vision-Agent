# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Screenshot capture, downscale and redaction before any model call.
# Connections: Feeds the brain. Real capture goes through the PyAutoGUI
#              adapter, primary monitor only. Tests use synthetic images.
"""Screenshot handling.

Screenshots are downscaled before they leave the machine, which cuts
provider cost and limits what a free-tier provider can see. Optional
redaction zones, in normalized 0 to 1000 coordinates, are painted out
before downscaling. Free-tier providers may review or train on
submitted images, so live testing uses synthetic screenshots only.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass
from typing import Protocol

from .actions import COORDINATE_SCALE
from .config import Config, DEFAULT_CONFIG
from .coordinates import ScreenSize

# A redaction zone is (x, y, width, height) in normalized coordinates.
RedactionZone = tuple[int, int, int, int]


@dataclass(frozen=True)
class Screenshot:
    """A captured screen, ready for the model, with its provenance."""

    png: bytes
    width: int  # pixels in the image sent to the model
    height: int
    screen_size: ScreenSize  # logical size of the screen it came from
    sha256: str  # hash of the PNG, for audit without storing the image

    @classmethod
    def from_png(cls, png: bytes, screen_size: ScreenSize) -> "Screenshot":
        from PIL import Image

        with Image.open(io.BytesIO(png)) as image:
            width, height = image.size
        return cls(png=png, width=width, height=height,
                   screen_size=screen_size,
                   sha256=hashlib.sha256(png).hexdigest())


class ScreenCapture(Protocol):
    """Anything that can produce a Screenshot of the primary screen."""

    def capture(self) -> Screenshot:
        ...


def _validate_zone(zone: RedactionZone) -> None:
    if len(zone) != 4:
        raise ValueError("redaction zone must be (x, y, width, height)")
    x, y, w, h = zone
    for name, value in (("x", x), ("y", y), ("width", w), ("height", h)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"redaction zone {name} must be an integer")
    if not (0 <= x <= COORDINATE_SCALE and 0 <= y <= COORDINATE_SCALE
            and w > 0 and h > 0
            and x + w <= COORDINATE_SCALE and y + h <= COORDINATE_SCALE):
        raise ValueError(f"redaction zone {zone} outside the 0 to 1000 screen")


def process_png(png: bytes, screen_size: ScreenSize,
                config: Config = DEFAULT_CONFIG,
                redaction_zones: tuple[RedactionZone, ...] = ()) -> Screenshot:
    """Redact, then downscale a PNG to fit the configured bounds.

    Aspect ratio is preserved and the image is never upscaled.
    """
    from PIL import Image, ImageDraw

    zones = redaction_zones or config.redaction_zones
    for zone in zones:
        _validate_zone(zone)

    with Image.open(io.BytesIO(png)) as opened:
        image = opened.convert("RGB")
    if zones:
        draw = ImageDraw.Draw(image)
        for x, y, w, h in zones:
            x0 = x * image.width // COORDINATE_SCALE
            y0 = y * image.height // COORDINATE_SCALE
            x1 = (x + w) * image.width // COORDINATE_SCALE
            y1 = (y + h) * image.height // COORDINATE_SCALE
            draw.rectangle([x0, y0, max(x0, x1 - 1), max(y0, y1 - 1)],
                           fill=(0, 0, 0))
    if image.width > config.screenshot_max_width \
            or image.height > config.screenshot_max_height:
        image.thumbnail((config.screenshot_max_width,
                         config.screenshot_max_height),
                        Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return Screenshot.from_png(buffer.getvalue(), screen_size)


class CallableCapture:
    """Capture from a callable returning PNG bytes, for example the
    simulated desktop. The screen size is the logical size the PNG
    represents, so coordinate mapping stays correct after downscale."""

    def __init__(self, render_png, screen_size: ScreenSize,
                 config: Config = DEFAULT_CONFIG) -> None:
        self._render_png = render_png
        self.screen_size = screen_size
        self.config = config

    def capture(self) -> Screenshot:
        return process_png(self._render_png(), self.screen_size, self.config)
