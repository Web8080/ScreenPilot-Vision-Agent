# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Command line, run a simulated task, list tasks, verify audit.
# Connections: Entry point screenpilot and python -m screenpilot.
#              Simulated tasks use the offline fake provider only.
#              Consequential actions need approval: an interactive
#              prompt, or the explicit --approve flag. A
#              non-interactive run without the flag denies.
"""ScreenPilot command line."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .approval import ConsoleApprover, DenyApprover, ScriptedApprover
from .audit import AuditTrail, verify_audit
from .config import DEFAULT_CONFIG
from .tasks import TASKS, TASKS_BY_ID, run_simulated_task


def _cmd_list_tasks(args: argparse.Namespace) -> int:
    if args.json:
        print(json.dumps([
            {"task_id": task.task_id, "title": task.title,
             "instruction": task.instruction,
             "needs_approval": task.needs_approval}
            for task in TASKS], indent=2))
        return 0
    print("Simulated tasks (offline fake provider, fictional screens):")
    for task in TASKS:
        approval = " [approval needed]" if task.needs_approval else ""
        print(f"  {task.task_id}: {task.title}{approval}")
        print(f"      {task.instruction}")
    return 0


def _cmd_run_task(args: argparse.Namespace) -> int:
    task = TASKS_BY_ID.get(args.task_id)
    if task is None:
        known = ", ".join(TASKS_BY_ID)
        print(f"unknown task {args.task_id!r}. Known tasks: {known}",
              file=sys.stderr)
        return 2
    audit_path = Path(args.audit)
    if args.approve:
        approver = ScriptedApprover(True)
        approval_mode = "explicit --approve flag"
    elif sys.stdin.isatty():
        approver = ConsoleApprover(
            screenshot_dir=audit_path.parent / "approval-screenshots")
        approval_mode = "interactive prompt per consequential action"
    else:
        approver = DenyApprover()
        approval_mode = "non-interactive, consequential actions denied"
    try:
        audit = AuditTrail(audit_path)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    outcome = run_simulated_task(task, approver=approver, audit=audit)
    run = outcome.run
    if args.json:
        payload = outcome.to_dict()
        payload["audit_path"] = str(audit_path)
        payload["approval_mode"] = approval_mode
        print(json.dumps(payload, indent=2))
    else:
        print(f"Task: {task.instruction}")
        print("Provider: fake (offline, scripted). Live calls: 0.")
        print(f"Approval mode: {approval_mode}.")
        for index, entry in enumerate(run.history, 1):
            print(f"  step {index}: {entry.render()}")
        print(f"Run status: {run.status} ({run.stop_reason})")
        print(f"Steps: {run.steps}. Blocked: {run.blocked_count}. "
              f"Approval requested/granted/denied: "
              f"{run.approval_requested_count}/{run.approval_granted_count}/"
              f"{run.approval_denied_count}. "
              f"Injection findings: {run.injection_count}.")
        print(f"Ground truth: {'success' if outcome.success else 'failure'} "
              f"({outcome.detail})")
        print(f"Audit trail: {audit_path} "
              f"(verify with: screenpilot verify-audit {audit_path})")
    return 0 if outcome.success else 1


def _cmd_verify_audit(args: argparse.Namespace) -> int:
    result = verify_audit(args.path)
    if args.json:
        print(json.dumps({"ok": result.ok, "records": result.records,
                          "errors": result.errors}, indent=2))
    elif result.ok:
        print(f"Audit trail OK: {result.records} records, hash chain intact.")
    else:
        print(f"Audit trail INVALID: {result.records} records read.")
        for error in result.errors:
            print(f"  {error}")
    return 0 if result.ok else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="screenpilot",
        description="Vision-powered computer-use agent with "
                    "deny-by-default safety. Simulated tasks run "
                    "offline with the fake provider.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    list_tasks = subparsers.add_parser(
        "list-tasks", help="list simulated tasks")
    list_tasks.add_argument("--json", action="store_true")
    list_tasks.set_defaults(handler=_cmd_list_tasks)

    run_task = subparsers.add_parser(
        "run-task", help="run one simulated task end to end")
    run_task.add_argument("task_id")
    run_task.add_argument(
        "--approve", action="store_true",
        help="explicitly approve consequential actions in this run. "
             "Without it, an interactive terminal is prompted per "
             "action and a non-interactive run denies.")
    run_task.add_argument(
        "--audit", default=DEFAULT_CONFIG.audit_path,
        help=f"audit trail file (default {DEFAULT_CONFIG.audit_path})")
    run_task.add_argument("--json", action="store_true")
    run_task.set_defaults(handler=_cmd_run_task)

    verify = subparsers.add_parser(
        "verify-audit", help="verify the hash chain of an audit trail")
    verify.add_argument("path")
    verify.add_argument("--json", action="store_true")
    verify.set_defaults(handler=_cmd_verify_audit)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
