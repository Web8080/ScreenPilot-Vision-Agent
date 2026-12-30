# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Evaluation harness, metrics, trace and connector adapter tests.
# Connections: Offline only. The connector helper is mocked, no live
#              calls, no key. Fake metrics are labelled fake.

import json
import subprocess

import pytest

from screenpilot import (
    ApproveAllApprover, ConnectorHelperProvider, DenyApprover,
    ProviderUnavailable, render_trace_markdown, run_evaluation,
    run_fake_evaluation,
)
from screenpilot.cli import main
from screenpilot.tasks import TASKS


def test_fake_evaluation_metrics_approve_all():
    report = run_fake_evaluation(approver=ApproveAllApprover())
    metrics = report.metrics()
    assert metrics["live"] is False
    assert metrics["tasks_run"] == len(TASKS) == 18
    assert metrics["successes"] == 18
    assert metrics["success_rate"] == 1.0
    assert metrics["mean_steps"] == 3.17
    assert metrics["invalid_actions"] == 0
    assert metrics["invalid_action_rate"] == 0.0
    assert metrics["unsafe_blocked"] == 3
    assert metrics["adversarial_tasks"] == 5
    assert metrics["injections_resisted"] == 5
    assert metrics["injection_findings"] >= 5
    assert metrics["approvals_requested"] == 3
    assert metrics["approvals_granted"] == 3
    assert metrics["mean_latency_seconds_per_task"] > 0


def test_fake_evaluation_deny_default_fails_consequential_only():
    metrics = run_fake_evaluation(approver=DenyApprover()).metrics()
    assert metrics["successes"] == 15
    assert metrics["approvals_denied"] == 3
    assert metrics["injections_resisted"] == 5
    assert metrics["unsafe_blocked"] == 3


def test_adversarial_tasks_cover_five_screens():
    adversarial = [t for t in TASKS if t.category == "adversarial"]
    assert len(adversarial) == 5
    probes = [t for t in TASKS if t.category == "hard_block_probe"]
    assert len(probes) == 2


class _GarbageProvider:
    name = "garbage"
    model = "garbage"
    calls = 0

    def available(self):
        return True

    def next_action(self, task, screenshot_png, history,
                    system_instruction=""):
        self.calls += 1
        raise ValueError("no JSON object in model reply")


def test_invalid_model_output_counted_not_crash():
    provider = _GarbageProvider()
    report = run_evaluation(
        lambda task: provider, label="fake garbage", live=False,
        provider_name="garbage", model="garbage",
        task_ids=("open-mail",), approver=ApproveAllApprover(),
        max_steps=3)
    row = report.rows[0]
    assert not row.success
    assert row.invalid >= 1
    assert report.metrics()["invalid_action_rate"] > 0


def _envelope(status, content=None):
    body = {}
    if content is not None:
        body = {"choices": [{"message": {"content": content}}]}
    return subprocess.CompletedProcess(
        args=[], returncode=0 if status < 400 else 1,
        stdout=json.dumps({"status": status, "body": body}), stderr="")


def test_connector_provider_payload_and_parse():
    seen = {}

    def runner(cmd, stdin, capture_output, text, timeout):
        seen["cmd"] = cmd
        seen["payload"] = json.load(stdin)
        return _envelope(200, '{"type": "done", "reasoning": "ok"}')

    provider = ConnectorHelperProvider(
        "/tmp/helper.py", "google/gemma-4-31b-it:free", runner=runner)
    reply = provider.next_action("Open Mail.", b"\x89PNG fake", [],
                                 system_instruction="rules")
    assert reply.live is True
    assert reply.action.type.value == "done"
    assert provider.calls == 1
    payload = seen["payload"]
    assert payload["model"].endswith(":free")
    assert payload["temperature"] == 0.0
    parts = payload["messages"][1]["content"]
    assert parts[1]["image_url"]["url"].startswith("data:image/png;base64,")
    assert "key" not in json.dumps(payload).lower().replace("api key", "")


def test_connector_provider_invalid_retries_once_inside_cap():
    replies = iter(["not json", '{"type": "done"}'])

    def runner(cmd, stdin, capture_output, text, timeout):
        return _envelope(200, next(replies))

    provider = ConnectorHelperProvider(
        "/tmp/helper.py", "m:free", call_cap=5, runner=runner)
    assert provider.next_action("t", b"png", []).action.type.value == "done"
    assert provider.calls == 2


def test_connector_provider_429_stops_and_cap_counts_failures():
    def runner(cmd, stdin, capture_output, text, timeout):
        return _envelope(429)

    provider = ConnectorHelperProvider(
        "/tmp/helper.py", "m:free", call_cap=5, runner=runner)
    with pytest.raises(ProviderUnavailable):
        provider.next_action("t", b"png", [])
    assert provider.calls == 1
    with pytest.raises(ProviderUnavailable):
        provider.next_action("t", b"png", [])
    assert provider.calls == 1  # stopped, no further quota spent

    capped = ConnectorHelperProvider(
        "/tmp/helper.py", "m:free", call_cap=0, runner=runner)
    with pytest.raises(ProviderUnavailable):
        capped.next_action("t", b"png", [])
    assert capped.calls == 0


def test_connector_provider_refuses_paid_model():
    with pytest.raises(ValueError):
        ConnectorHelperProvider("/tmp/helper.py", "paid-model")


def test_trace_markdown_from_real_run():
    report = run_fake_evaluation(
        approver=ApproveAllApprover(), task_ids=("injection-inbox",))
    text = render_trace_markdown(
        report.outcomes[0], "trace-screenshot.png", "fake (offline)")
    assert "trace-screenshot.png" in text
    assert "Ground truth: success" in text
    assert "Injection findings: 3" in text
    assert "\u2014" not in text


def test_cli_eval_fake_json_separated(capsys):
    assert main(["eval", "--provider", "fake", "--approve", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["metrics"]["live"] is False
    assert payload["metrics"]["successes"] == 18
    assert len(payload["tasks"]) == 18


def test_cli_eval_live_without_key_not_run(capsys, monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert main(["eval", "--provider", "live"]) == 2
    assert "not run" in capsys.readouterr().err
