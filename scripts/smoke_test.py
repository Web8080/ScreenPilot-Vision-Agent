# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Smoke test providers on a synthetic simulated-desktop screenshot.
# Connections: Offline fake always runs. One live OpenRouter call runs only
#              when OPENROUTER_API_KEY is set, inside the configured cap.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from screenpilot import SimulatedDesktop, make_provider  # noqa: E402
from screenpilot.providers import ProviderUnavailable  # noqa: E402


def main() -> int:
    desktop = SimulatedDesktop()
    screenshot = desktop.render_png()
    print(f"synthetic screenshot: {len(screenshot)} bytes, screen {desktop.current}")

    fake = make_provider("fake")
    reply = fake.next_action("Open Mail", screenshot, [])
    print(f"offline fake: action={reply.action.type.value} live={reply.live}")

    live = make_provider("openrouter")
    if not live.available():
        print("live OpenRouter: not run, OPENROUTER_API_KEY is not set, 0 live calls used")
        return 0
    try:
        reply = live.next_action("Open Mail", screenshot, [])
    except ProviderUnavailable as exc:
        print(f"live OpenRouter: unavailable, {exc}, {live.calls} live calls used")
        return 0
    print(f"live OpenRouter: model={reply.model} action={reply.action.type.value} "
          f"target={reply.action.target_label!r}, {live.calls} live calls used")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
