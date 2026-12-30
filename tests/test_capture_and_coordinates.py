# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Capture, downscale, redaction and coordinate mapping tests.
# Connections: Covers capture.py and coordinates.py on synthetic images.

import io

import pytest
from PIL import Image

from screenpilot import (
    CallableCapture, Config, ScreenSize, SimulatedDesktop, from_logical,
    process_png, to_logical,
)


def make_png(width, height, colour=(200, 30, 30)):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), colour).save(buffer, format="PNG")
    return buffer.getvalue()


def test_corners_and_centre_map_to_logical_pixels():
    size = ScreenSize(1920, 1080)
    assert to_logical(0, 0, size) == (0, 0)
    assert to_logical(1000, 1000, size) == (1919, 1079)
    assert to_logical(500, 500, size) == (960, 540)


def test_mapping_is_resolution_and_scaling_independent():
    # Same normalized point, different logical sizes (for example a
    # 150 percent scaled display reporting a smaller logical size).
    assert to_logical(250, 250, ScreenSize(1920, 1080)) == (480, 270)
    assert to_logical(250, 250, ScreenSize(1280, 720)) == (320, 180)


def test_from_logical_round_trips_and_clamps():
    size = ScreenSize(1920, 1080)
    for point in ((0, 0), (115, 165), (500, 500), (1000, 1000)):
        assert from_logical(*to_logical(*point, size), size) == point
    assert from_logical(-50, 99999, size) == (0, 1000)


@pytest.mark.parametrize("x,y", [(-1, 0), (0, 1001), (True, 0), (1.5, 0)])
def test_to_logical_rejects_bad_coordinates(x, y):
    with pytest.raises(ValueError):
        to_logical(x, y, ScreenSize(1920, 1080))


def test_screen_size_must_be_positive():
    with pytest.raises(ValueError):
        ScreenSize(0, 1080)


def test_downscale_fits_bounds_and_keeps_aspect():
    shot = process_png(make_png(2560, 1440), ScreenSize(2560, 1440))
    assert (shot.width, shot.height) == (1280, 720)
    assert shot.screen_size == ScreenSize(2560, 1440)
    assert len(shot.sha256) == 64


def test_small_screenshot_is_never_upscaled():
    shot = process_png(make_png(800, 600), ScreenSize(800, 600))
    assert (shot.width, shot.height) == (800, 600)


def test_redaction_zone_is_painted_out_before_sending():
    config = Config(redaction_zones=((0, 0, 500, 500),))
    shot = process_png(make_png(1000, 1000), ScreenSize(1000, 1000), config)
    image = Image.open(io.BytesIO(shot.png))
    # 1000x1000 downscales to 800x800, zones scale with the image
    assert (shot.width, shot.height) == (800, 800)
    assert image.getpixel((80, 80)) == (0, 0, 0)         # inside the zone
    assert image.getpixel((720, 720)) == (200, 30, 30)   # outside it


def test_bad_redaction_zone_rejected():
    with pytest.raises(ValueError):
        process_png(make_png(100, 100), ScreenSize(100, 100),
                    Config(redaction_zones=((900, 900, 200, 200),)))


def test_callable_capture_over_simulated_desktop():
    desktop = SimulatedDesktop()
    capture = CallableCapture(desktop.render_png, ScreenSize(1280, 800))
    shot = capture.capture()
    assert (shot.width, shot.height) == (1280, 800)
    assert shot.png[:8] == b"\x89PNG\r\n\x1a\n"
