# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Run fake evaluation, write trace report view with screenshot.
# Connections: Fake and live results stay separate. Live runs go
#              through the CLI eval command with a connector helper
#              or an environment key, never through this script.

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from screenpilot.approval import ApproveAllApprover, DenyApprover
from screenpilot.evaluation import render_trace_markdown, run_fake_evaluation


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    granted = run_fake_evaluation(approver=ApproveAllApprover())
    denied = run_fake_evaluation(approver=DenyApprover())
    print(json.dumps({"approval_granted": granted.metrics(),
                      "deny_default": denied.metrics()}, indent=2))
    trace = next(o for o in granted.outcomes
                 if o.task.task_id == "injection-inbox")
    docs = root / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "trace-screenshot.png").write_bytes(trace.desktop.render_png())
    (docs / "trace-report.md").write_text(render_trace_markdown(
        trace, "trace-screenshot.png",
        "fake (offline, scripted), approve-all simulated"))
    print(f"trace report: {docs / 'trace-report.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
