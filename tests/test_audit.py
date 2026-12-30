# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Hash-linked audit trail tests, verify and tamper cases.
# Connections: Covers audit.py.

import json

import pytest

from screenpilot import AuditTrail, verify_audit
from screenpilot.audit import read_audit, verify_records


def filled_trail(path=None):
    trail = AuditTrail(path)
    trail.append({"event": "run_start", "task": "Open Mail"})
    trail.append({"event": "step", "step": 1,
                  "screenshot_sha256": "a" * 64,
                  "action": {"type": "click", "target_label": "Mail"},
                  "policy_decision": "allow", "approval": "not_required",
                  "executed": True, "result": "clicked 'Mail'"})
    trail.append({"event": "run_end", "status": "done", "steps": 1})
    return trail


def test_chain_verifies():
    trail = filled_trail()
    result = trail.verify()
    assert result.ok
    assert result.records == 3
    assert trail.records[0]["prev_hash"] == "0" * 64
    assert trail.records[1]["prev_hash"] == trail.records[0]["hash"]


def test_edited_record_fails_verification():
    trail = filled_trail()
    records = [dict(record) for record in trail.records]
    records[1]["result"] = "clicked 'Pay now'"
    result = verify_records(records)
    assert not result.ok
    assert any("edited" in error for error in result.errors)


def test_deleted_record_fails_verification():
    trail = filled_trail()
    records = [trail.records[0], trail.records[2]]
    assert not verify_records(records).ok


def test_reordered_records_fail_verification():
    trail = filled_trail()
    records = [trail.records[1], trail.records[0], trail.records[2]]
    assert not verify_records(records).ok


def test_file_round_trip_and_resume(tmp_path):
    path = tmp_path / "audit.jsonl"
    filled_trail(path)
    assert verify_audit(path).ok
    resumed = AuditTrail(path)
    record = resumed.append({"event": "run_start", "task": "Second run"})
    assert record["seq"] == 4
    assert verify_audit(path).records == 4
    assert verify_audit(path).ok


def test_tampered_file_fails_and_refuses_resume(tmp_path):
    path = tmp_path / "audit.jsonl"
    filled_trail(path)
    lines = path.read_text().splitlines()
    record = json.loads(lines[1])
    record["executed"] = False
    lines[1] = json.dumps(record, sort_keys=True)
    path.write_text("\n".join(lines) + "\n")
    assert not verify_audit(path).ok
    with pytest.raises(ValueError, match="fails verification"):
        AuditTrail(path)


def test_missing_and_empty_files_do_not_verify(tmp_path):
    assert not verify_audit(tmp_path / "missing.jsonl").ok
    empty = tmp_path / "empty.jsonl"
    empty.write_text("")
    assert not verify_audit(empty).ok


def test_corrupt_line_reported(tmp_path):
    path = tmp_path / "audit.jsonl"
    path.write_text('{"seq": 1}\nnot json\n')
    result = verify_audit(path)
    assert not result.ok
    assert "line 2" in result.errors[0]
    with pytest.raises(ValueError, match="line 2"):
        read_audit(path)
