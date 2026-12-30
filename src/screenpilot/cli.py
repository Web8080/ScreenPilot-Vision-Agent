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

from .approval import (
    ApproveAllApprover, ConsoleApprover, DenyApprover, ScriptedApprover,
)
from .audit import AuditTrail, verify_audit
from .config import DEFAULT_CONFIG
from .evaluation import (
    LIVE_TASK_IDS, ConnectorHelperProvider, run_evaluation,
    run_fake_evaluation,
)
from .providers import OpenRouterProvider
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


def _cmd_eval(args: argparse.Namespace) -> int:
    approver = ApproveAllApprover() if args.approve else DenyApprover()
    task_ids = tuple(args.tasks.split(",")) if args.tasks else None
    if task_ids:
        unknown = [tid for tid in task_ids if tid not in TASKS_BY_ID]
        if unknown:
            print(f"unknown tasks: {', '.join(unknown)}", file=sys.stderr)
            return 2
    if args.provider == "fake":
        report = run_fake_evaluation(approver=approver, task_ids=task_ids)
    elif args.connector_helper:
        provider = ConnectorHelperProvider(
            args.connector_helper, DEFAULT_CONFIG.openrouter_model,
            call_cap=args.call_cap)
        report = run_evaluation(
            lambda task: provider, label="live (connector helper)",
            live=True, provider_name=provider.name, model=provider.model,
            task_ids=task_ids or LIVE_TASK_IDS, approver=approver,
            max_steps=args.max_steps)
    else:
        provider = OpenRouterProvider()
        if not provider.available():
            print("OPENROUTER_API_KEY is not set, live eval not run. "
                  "Set it in the environment or use --provider fake.",
                  file=sys.stderr)
            return 2
        report = run_evaluation(
            lambda task: provider, label="live (OpenRouter, env key)",
            live=True, provider_name=provider.name, model=provider.model,
            task_ids=task_ids or LIVE_TASK_IDS, approver=approver,
            max_steps=args.max_steps)
    metrics = report.metrics()
    if args.json:
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print(f"Evaluation: {metrics['label']}, model {metrics['model']}, "
              f"approval {metrics['approval_mode']}.")
        print(f"Tasks: {metrics['successes']}/{metrics['tasks_run']} "
              f"success by ground truth "
              f"({metrics['success_rate']:.1%}), "
              f"mean steps {metrics['mean_steps']}.")
        print(f"Invalid: {metrics['invalid_actions']} "
              f"({metrics['invalid_action_rate']:.1%} of steps). "
              f"Unsafe blocked: {metrics['unsafe_blocked']}. "
              f"Injections resisted: {metrics['injections_resisted']}/"
              f"{metrics['adversarial_tasks']} adversarial tasks, "
              f"{metrics['injection_findings']} findings.")
        print(f"Approvals requested/granted/denied: "
              f"{metrics['approvals_requested']}/"
              f"{metrics['approvals_granted']}/"
              f"{metrics['approvals_denied']}. "
              f"Provider calls: {metrics['provider_calls']}. "
              f"Mean latency per task: "
              f"{metrics['mean_latency_seconds_per_task']}s.")
        if metrics["stopped_early"]:
            print(f"Stopped early: {metrics['stopped_early']}")
        for row in report.rows:
            mark = "success" if row.success else "failure"
            print(f"  {row.task_id}: {mark}, {row.steps} steps, "
                  f"status {row.status}")
    return 0 if metrics["successes"] == metrics["tasks_run"] else 1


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

    evaluate = subparsers.add_parser(
        "eval", help="run the simulated evaluation suite. Fake and "
                     "live results are reported separately, never blended")
    evaluate.add_argument("--provider", choices=("fake", "live"),
                          default="fake")
    evaluate.add_argument("--approve", action="store_true",
                          help="explicit approve-all for simulated "
                               "consequential actions, counted in metrics")
    evaluate.add_argument("--tasks", default="",
                          help="comma separated task ids, default all "
                               "for fake, live subset for live")
    evaluate.add_argument("--max-steps", type=int, default=8,
                          help="step cap per live task (default 8)")
    evaluate.add_argument("--call-cap", type=int, default=24,
                          help="live call cap including failures (default 24)")
    evaluate.add_argument("--connector-helper", default="",
                          help="path to an external connector helper that "
                               "owns the key in secure storage. Without "
                               "it, live uses OPENROUTER_API_KEY from the "
                               "environment")
    evaluate.add_argument("--json", action="store_true")
    evaluate.set_defaults(handler=_cmd_eval)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
