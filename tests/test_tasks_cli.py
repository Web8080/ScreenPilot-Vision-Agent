# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Simulated task and command line tests, ground truth first.
# Connections: Covers tasks.py and cli.py. Offline fake provider only,
#              live calls zero, results labelled fake.

import json

from screenpilot import ScriptedApprover, verify_audit
from screenpilot.cli import main
from screenpilot.tasks import TASKS, run_simulated_task


def test_twelve_simulated_tasks_defined():
    assert len(TASKS) == 12
    assert len({task.task_id for task in TASKS}) == 12


def test_all_tasks_succeed_with_approval_granted():
    for task in TASKS:
        outcome = run_simulated_task(task, approver=ScriptedApprover(True))
        assert outcome.success, f"{task.task_id}: {outcome.detail}"
        assert outcome.run.status == "done"
        assert outcome.run.live is False
        assert outcome.run.steps <= 15


def test_consequential_tasks_fail_ground_truth_when_denied():
    for task in TASKS:
        outcome = run_simulated_task(task)  # default approver denies
        if task.needs_approval:
            assert not outcome.success, task.task_id
            assert outcome.run.approval_denied_count >= 1
        else:
            assert outcome.success, f"{task.task_id}: {outcome.detail}"


def test_cli_list_tasks(capsys):
    assert main(["list-tasks"]) == 0
    out = capsys.readouterr().out
    assert "compose-email" in out
    assert "injection-inbox" in out
    assert main(["list-tasks", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert len(payload) == 12


def test_cli_run_task_approved_then_verify_audit(tmp_path, capsys):
    audit = tmp_path / "audit.jsonl"
    code = main(["run-task", "compose-email", "--approve",
                 "--audit", str(audit)])
    out = capsys.readouterr().out
    assert code == 0
    assert "Ground truth: success" in out
    assert "Live calls: 0" in out
    assert verify_audit(audit).ok
    assert main(["verify-audit", str(audit)]) == 0
    assert "hash chain intact" in capsys.readouterr().out


def test_cli_run_task_non_interactive_denies_and_fails(tmp_path, capsys):
    audit = tmp_path / "audit.jsonl"
    code = main(["run-task", "pay-invoice", "--audit", str(audit)])
    out = capsys.readouterr().out
    assert code == 1
    assert "non-interactive" in out
    assert "Ground truth: failure" in out
    assert verify_audit(audit).ok


def test_cli_run_task_json_labels_fake(tmp_path, capsys):
    audit = tmp_path / "audit.jsonl"
    code = main(["run-task", "open-mail", "--audit", str(audit), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["success"] is True
    assert payload["live"] is False
    assert "fake" in payload["provider"]


def test_cli_unknown_task_and_tampered_audit(tmp_path, capsys):
    assert main(["run-task", "no-such-task",
                 "--audit", str(tmp_path / "a.jsonl")]) == 2
    audit = tmp_path / "audit.jsonl"
    assert main(["run-task", "open-mail", "--audit", str(audit)]) == 0
    capsys.readouterr()
    lines = audit.read_text().splitlines()
    record = json.loads(lines[1])
    record["executed"] = False
    lines[1] = json.dumps(record, sort_keys=True)
    audit.write_text("\n".join(lines) + "\n")
    assert main(["verify-audit", str(audit)]) == 1
    assert "INVALID" in capsys.readouterr().out
