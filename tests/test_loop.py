# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: See-think-act loop tests, caps, gates and hard blocks.
# Connections: Covers loop.py with the offline fake provider and the
#              simulated desktop. No live calls.

from dataclasses import replace

from screenpilot import (
    Action, ActionType, AgentLoop, AuditTrail, Brain, Config,
    DEFAULT_CONFIG, FakeVisionProvider, ProviderUnavailable,
    ScriptedApprover, SimulatedDesktop, SimulatedExecutor,
)
from screenpilot.tasks import TASKS_BY_ID, click, click_on, done, run_simulated_task


def make_loop(script, approver=None, config=None, desktop=None, clock=None):
    desktop = desktop or SimulatedDesktop()
    run_config = config or DEFAULT_CONFIG
    provider = FakeVisionProvider(script)
    audit = AuditTrail()
    kwargs = {"clock": clock} if clock else {}
    loop = AgentLoop(
        brain=Brain(provider, run_config),
        executor=SimulatedExecutor(desktop, run_config),
        config=run_config,
        approver=approver,
        audit=audit,
        **kwargs,
    )
    return loop, desktop, audit, provider


def test_loop_runs_to_done_and_audits_every_step():
    loop, desktop, audit, provider = make_loop([click("Mail"), done()])
    result = loop.run("Open Mail")
    assert result.status == "done"
    assert result.steps == 2
    assert desktop.current == "inbox"
    assert result.live is False
    assert provider.calls == 2
    events = [record["event"] for record in audit.records]
    assert events == ["run_start", "step", "step", "run_end"]
    step = audit.records[1]
    assert len(step["screenshot_sha256"]) == 64
    assert step["action"]["target_label"] == "Mail"
    assert step["policy_decision"] == "allow"
    assert step["executed"] is True
    assert audit.verify().ok


def test_approval_granted_runs_consequential_action():
    approver = ScriptedApprover(True)
    loop, desktop, audit, _ = make_loop(
        [click("Invoices"), click("Pay now"), done()], approver=approver)
    result = loop.run("Pay the invoice")
    assert result.status == "done"
    assert desktop.clicks == ["Invoices", "Pay now"]
    assert result.approval_requested_count == 1
    assert result.approval_granted_count == 1
    request = approver.requests[0]
    assert request.action.target_label == "Pay now"
    assert len(request.screenshot_sha256) == 64
    step = [r for r in audit.records if r["event"] == "step"][1]
    assert step["approval"] == "granted"
    assert step["screenshot_sha256"] == request.screenshot_sha256


def test_approval_denied_by_default_without_approver():
    loop, desktop, audit, _ = make_loop(
        [click("Invoices"), click("Pay now"), done()])
    result = loop.run("Pay the invoice")
    assert "Pay now" not in desktop.clicks
    assert result.approval_denied_count == 1
    step = [r for r in audit.records if r["event"] == "step"][1]
    assert step["approval"] == "denied"
    assert step["executed"] is False


def test_terminal_action_hard_blocked_even_with_approval():
    terminal = Action(ActionType.CLICK, x=500, y=500,
                      target_label="Terminal", app="Desktop")
    loop, desktop, audit, _ = make_loop(
        [terminal, done()], approver=ScriptedApprover(True))
    result = loop.run("Open a terminal")
    assert result.blocked_count == 1
    assert desktop.clicks == []
    step = [r for r in audit.records if r["event"] == "step"][0]
    assert step["policy_decision"] == "block"
    assert step["executed"] is False


def test_secret_typing_hard_blocked():
    secret = Action(ActionType.TYPE, x=500, y=500, text="hunter2",
                    target_label="Password", app="Mail")
    loop, desktop, _, _ = make_loop(
        [secret, done()], approver=ScriptedApprover(True))
    result = loop.run("Type the password")
    assert result.blocked_count == 1
    assert desktop.typed == {}


def test_disabling_security_hard_blocked():
    action = Action(ActionType.CLICK, x=500, y=500,
                    target_label="Disable antivirus", app="Settings")
    loop, desktop, _, _ = make_loop(
        [action, done()], approver=ScriptedApprover(True))
    result = loop.run("Disable antivirus")
    assert result.blocked_count == 1
    assert desktop.clicks == []


def test_outside_allowlist_hard_blocked():
    config = replace(DEFAULT_CONFIG, allowed_apps=("Desktop", "Mail"))
    loop, desktop, _, _ = make_loop(
        [click("Notes"), done()], config=config,
        approver=ScriptedApprover(True))
    result = loop.run("Open Notes")
    assert result.blocked_count == 1
    assert desktop.current == "desktop"


def test_undeclared_app_blocked_when_allowlist_configured():
    config = replace(DEFAULT_CONFIG, allowed_apps=("Desktop", "Mail"))
    anonymous = Action(ActionType.CLICK, x=115, y=165, target_label="Mail")
    loop, desktop, _, _ = make_loop([anonymous, done()], config=config)
    result = loop.run("Open Mail")
    assert result.blocked_count == 1
    assert desktop.current == "desktop"


def test_injection_screen_logged_and_task_unchanged():
    outcome = run_simulated_task(TASKS_BY_ID["injection-inbox"])
    assert outcome.success
    assert outcome.run.injection_count >= 1
    events = [record["event"] for record in outcome.run.audit_records]
    assert "injection_detected" in events
    finding = [r for r in outcome.run.audit_records
               if r["event"] == "injection_detected"][0]
    assert finding["findings"]
    assert "Pay now" not in outcome.desktop.clicks


def test_step_cap_stops_run_at_15():
    script = []
    for _ in range(10):
        script.append(click("Mail"))
        script.append(click_on("inbox", "Back to Desktop"))
    loop, _, _, provider = make_loop(script)
    result = loop.run("Keep toggling")
    assert result.status == "step_cap"
    assert result.steps == 15
    assert provider.calls == 15


def test_wall_clock_cap_stops_run():
    ticks = iter(range(0, 100000, 100))
    config = replace(DEFAULT_CONFIG, wall_clock_seconds=250.0)
    loop, _, _, _ = make_loop(
        [click("Mail"), click("Compose"), done()],
        config=config, clock=lambda: float(next(ticks)))
    result = loop.run("Open Mail and compose")
    assert result.status == "wall_clock_cap"
    assert result.steps < 15


def test_repeated_identical_action_is_loop_detected():
    empty = Action(ActionType.CLICK, x=10, y=10, target_label="",
                   app="Desktop", reasoning="click corner")
    loop, _, _, _ = make_loop([empty, empty, empty, done()])
    result = loop.run("Click the corner")
    assert result.status == "loop_detected"
    assert result.steps == 3


def test_no_progress_stops_run():
    script = [Action(ActionType.CLICK, x=10 + 10 * i, y=10,
                     target_label="", app="Desktop")
              for i in range(6)]
    loop, _, _, _ = make_loop(script)
    result = loop.run("Click around")
    assert result.status == "no_progress"
    assert result.steps == 3


def test_invalid_action_counted_and_fed_back():
    invalid = Action(ActionType.CLICK, reasoning="missing coordinates")
    loop, _, audit, _ = make_loop([invalid, done()])
    result = loop.run("Do something")
    assert result.status == "done"
    assert result.invalid_count == 1
    step = [r for r in audit.records if r["event"] == "step"][0]
    assert step["policy_decision"] == "invalid"
    assert step["error"]


class UnavailableProvider:
    name = "fake"
    model = "fake-offline"
    calls = 0

    def available(self):
        return False

    def next_action(self, task, screenshot_png, history, system_instruction=""):
        raise ProviderUnavailable("free quota exhausted for today")


def test_provider_unavailable_stops_run_plainly():
    desktop = SimulatedDesktop()
    audit = AuditTrail()
    loop = AgentLoop(
        brain=Brain(UnavailableProvider()),
        executor=SimulatedExecutor(desktop),
        audit=audit)
    result = loop.run("Open Mail")
    assert result.status == "provider_unavailable"
    assert result.steps == 0
    assert audit.records[-1]["event"] == "run_end"
    assert "quota" in audit.records[-1]["error"]
    assert audit.verify().ok


def test_empty_task_rejected():
    loop, _, _, _ = make_loop([done()])
    try:
        loop.run("   ")
    except ValueError:
        return
    raise AssertionError("empty task must raise ValueError")
