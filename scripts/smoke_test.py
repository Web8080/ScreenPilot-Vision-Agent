# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Smoke test capture, brain, providers and the dry-run adapter
#          on a synthetic simulated-desktop screenshot.
# Connections: Offline fake always runs. One live OpenRouter call runs
#              only when OPENROUTER_API_KEY is set, inside the cap.

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from screenpilot import (  # noqa: E402
    Action, ActionType, Brain, CallableCapture, PyAutoGuiAdapter,
    ScreenSize, SimulatedDesktop, make_provider,
)
from screenpilot.providers import ProviderUnavailable  # noqa: E402
from screenpilot.simulated import HEIGHT, WIDTH  # noqa: E402


def main() -> int:
    desktop = SimulatedDesktop()
    capture = CallableCapture(desktop.render_png, ScreenSize(WIDTH, HEIGHT))
    screenshot = capture.capture()
    print(f"synthetic screenshot: {screenshot.width}x{screenshot.height}, "
          f"{len(screenshot.png)} bytes, screen {desktop.current}, "
          f"sha256 {screenshot.sha256[:12]}")

    mail = desktop.find("Mail")
    fake = make_provider(
        "fake",
        script=[Action(ActionType.CLICK, x=mail.centre[0], y=mail.centre[1],
                       target_label="Mail", app="Desktop",
                       reasoning="open mail")])
    brain = Brain(fake)
    reply = brain.decide("Open Mail", screenshot, [])
    adapter = PyAutoGuiAdapter()  # dry run by default, touches nothing
    result = adapter.execute(reply.action)
    print(f"offline fake: action={reply.action.summary()} live={reply.live}, "
          f"adapter: {result.description}")

    live_provider = make_provider("openrouter")
    if not live_provider.available():
        print("live OpenRouter: not run, OPENROUTER_API_KEY is not set, "
              "0 live calls used")
        return 0
    try:
        reply = Brain(live_provider).decide("Open Mail", screenshot, [])
    except ProviderUnavailable as exc:
        print(f"live OpenRouter: unavailable, {exc}, "
              f"{live_provider.calls} live calls used")
        return 0
    print(f"live OpenRouter: model={reply.model} "
          f"action={reply.action.summary()}, "
          f"{live_provider.calls} live calls used")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
