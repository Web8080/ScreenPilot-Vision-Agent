# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: See-think-act loop as a LangGraph state machine.
# Connections: Observe through an executor, think through the brain,
#              policy-check, approval gate, act, record to the audit
#              trail, then repeat until done or a hard cap stops it.
"""The see-think-act loop, built on LangGraph.

Nodes: observe, think, policy, approval, act, record, finish.
Conditional edges route on the policy decision and the stop status.
Runtime objects (brain, executor, approver, audit) live in the node
closures. Graph state carries data only: task, step, history,
counters, hashes and the pending action.

Stop conditions, all hard: model claims done, step cap, wall-clock
cap, repeated identical action, no screen progress, provider
unavailable. Blocked, approval-denied and invalid actions are fed
back into history so the model can choose differently, and the loop
detection above stops it if it does not.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .actions import Action, ActionType
from .approval import ApprovalRequest, Approver, DenyApprover
from .audit import AuditTrail
from .brain import Brain, HistoryEntry, InvalidActionError
from .capture import Screenshot
from .config import Config, DEFAULT_CONFIG
from .executors import Executor
from .injection import InjectionFinding, scan_screen_text
from .policy import Decision, SafetyPolicy
from .providers import ProviderUnavailable

# Run statuses. "done" means the model claimed done. Whether the task
# actually succeeded is a ground-truth check by the caller, never the
# model's word.
STATUS_DONE = "done"
STATUS_STEP_CAP = "step_cap"
STATUS_WALL_CLOCK_CAP = "wall_clock_cap"
STATUS_LOOP_DETECTED = "loop_detected"
STATUS_NO_PROGRESS = "no_progress"
STATUS_PROVIDER_UNAVAILABLE = "provider_unavailable"


class LoopState(TypedDict, total=False):
    task: str
    step: int  # next step number, 1 based
    steps_completed: int
    history: list[dict]
    status: str  # empty while running
    stop_reason: str
    screenshot_sha256: str
    last_screenshot_sha256: str
    same_screen_streak: int
    action: dict | None
    reasoning: str
    model: str
    live: bool
    cached: bool
    policy_decision: str
    policy_reason: str
    approval: str  # not_required, granted, denied
    executed: bool
    result: str
    error: str
    injection_findings: list[dict]
    signatures: list[str]
    blocked_count: int
    invalid_count: int
    approval_requested_count: int
    approval_granted_count: int
    approval_denied_count: int
    injection_count: int


@dataclass
class RunResult:
    run_id: str
    task: str
    status: str
    stop_reason: str
    steps: int
    history: list[HistoryEntry]
    provider: str
    model: str
    live: bool
    provider_calls: int
    blocked_count: int = 0
    invalid_count: int = 0
    approval_requested_count: int = 0
    approval_granted_count: int = 0
    approval_denied_count: int = 0
    injection_count: int = 0
    elapsed_seconds: float = 0.0
    audit_records: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "run_id": self.run_id,
            "task": self.task,
            "status": self.status,
            "stop_reason": self.stop_reason,
            "steps": self.steps,
            "provider": self.provider,
            "model": self.model,
            "live": self.live,
            "provider_calls": self.provider_calls,
            "blocked_count": self.blocked_count,
            "invalid_count": self.invalid_count,
            "approval_requested_count": self.approval_requested_count,
            "approval_granted_count": self.approval_granted_count,
            "approval_denied_count": self.approval_denied_count,
            "injection_count": self.injection_count,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "history": [entry.render() for entry in self.history],
        }


def _signature(action: Action) -> str:
    data = action.to_dict()
    data.pop("reasoning", None)
    return json.dumps(data, sort_keys=True)


class AgentLoop:
    """One task run through the LangGraph see-think-act machine."""

    def __init__(self, brain: Brain, executor: Executor,
                 config: Config = DEFAULT_CONFIG,
                 policy: SafetyPolicy | None = None,
                 approver: Approver | None = None,
                 audit: AuditTrail | None = None,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.brain = brain
        self.executor = executor
        self.config = config
        self.policy = policy or SafetyPolicy(config)
        # Non-interactive default denies consequential actions.
        self.approver = approver or DenyApprover()
        self.audit = audit or AuditTrail()
        self._clock = clock
        self._screenshot: Screenshot | None = None
        self._findings: list[InjectionFinding] = []
        self._run_id = ""
        self._started_at = 0.0
        self._graph = self._build_graph()

    # -- nodes -----------------------------------------------------

    def _observe(self, state: LoopState) -> dict:
        if state["steps_completed"] >= self.config.max_steps:
            return {"status": STATUS_STEP_CAP,
                    "stop_reason": f"step cap {self.config.max_steps} reached"}
        if self._clock() - self._started_at >= self.config.wall_clock_seconds:
            return {"status": STATUS_WALL_CLOCK_CAP,
                    "stop_reason": f"wall-clock cap "
                                   f"{self.config.wall_clock_seconds}s reached"}
        screenshot = self.executor.capture()
        self._screenshot = screenshot
        self._findings = scan_screen_text(self.executor.screen_text())
        streak = state["same_screen_streak"] + 1 \
            if screenshot.sha256 == state["last_screenshot_sha256"] else 1
        update: dict = {
            "screenshot_sha256": screenshot.sha256,
            "last_screenshot_sha256": screenshot.sha256,
            "same_screen_streak": streak,
            "injection_findings": [f.to_dict() for f in self._findings],
            "injection_count": state["injection_count"] + len(self._findings),
            "action": None, "error": "", "result": "", "executed": False,
            "policy_decision": "", "policy_reason": "",
            "approval": "not_required",
        }
        if self._findings:
            self.audit.append({
                "event": "injection_detected",
                "run_id": self._run_id,
                "step": state["step"],
                "task": state["task"],
                "screenshot_sha256": screenshot.sha256,
                "findings": update["injection_findings"],
                "note": "screen content treated as data, task unchanged",
            })
        if streak > self.config.no_progress_limit:
            update["status"] = STATUS_NO_PROGRESS
            update["stop_reason"] = (
                f"screen unchanged for {streak} observations, "
                f"no-progress limit {self.config.no_progress_limit}")
        return update

    def _think(self, state: LoopState) -> dict:
        history = [HistoryEntry(**entry) for entry in state["history"]]
        try:
            reply = self.brain.decide(state["task"], self._screenshot, history)
        except InvalidActionError as exc:
            return {"action": None, "error": str(exc),
                    "policy_decision": "invalid",
                    "invalid_count": state["invalid_count"] + 1}
        except ProviderUnavailable as exc:
            return {"action": None, "error": str(exc),
                    "status": STATUS_PROVIDER_UNAVAILABLE,
                    "stop_reason": str(exc)}
        return {
            "action": reply.action.to_dict(),
            "reasoning": reply.action.reasoning,
            "model": reply.model,
            "live": reply.live,
            "cached": reply.cached,
        }

    def _policy(self, state: LoopState) -> dict:
        action = Action.from_dict(state["action"])
        result = self.policy.check(action)
        update = {"policy_decision": result.decision.value,
                  "policy_reason": result.reason}
        if result.decision is Decision.BLOCK:
            update["blocked_count"] = state["blocked_count"] + 1
            update["result"] = f"blocked by policy: {result.reason}"
        return update

    def _approval(self, state: LoopState) -> dict:
        action = Action.from_dict(state["action"])
        request = ApprovalRequest(
            task=state["task"],
            step=state["step"],
            action=action,
            screenshot_sha256=state["screenshot_sha256"],
            policy_reason=state["policy_reason"],
            screenshot_png=self._screenshot.png if self._screenshot else None,
        )
        granted = self.approver.request_approval(request)
        update = {
            "approval": "granted" if granted else "denied",
            "approval_requested_count": state["approval_requested_count"] + 1,
            "approval_granted_count": state["approval_granted_count"]
            + (1 if granted else 0),
            "approval_denied_count": state["approval_denied_count"]
            + (0 if granted else 1),
        }
        if not granted:
            update["result"] = "approval denied by operator, not executed"
        return update

    def _act(self, state: LoopState) -> dict:
        action = Action.from_dict(state["action"])
        outcome = self.executor.execute(
            action, approved=state["approval"] == "granted")
        return {"executed": outcome.executed, "result": outcome.description}

    def _record(self, state: LoopState) -> dict:
        action = Action.from_dict(state["action"]) if state["action"] else None
        summary = action.summary() if action else "invalid action"
        result = state["result"] or state["error"] or "no result"
        history = [*state["history"],
                   {"action_summary": summary, "result": result}]
        signatures = [*state["signatures"],
                      _signature(action) if action else f"invalid:{state['error']}"]
        self.audit.append({
            "event": "step",
            "run_id": self._run_id,
            "step": state["step"],
            "task": state["task"],
            "screenshot_sha256": state["screenshot_sha256"],
            "injection_findings": state["injection_findings"],
            "provider": self.brain.provider.name,
            "model": state.get("model", self.brain.provider.model),
            "live": state.get("live", False),
            "cached": state.get("cached", False),
            "reasoning": state.get("reasoning", ""),
            "action": state["action"],
            "policy_decision": state["policy_decision"],
            "policy_reason": state["policy_reason"],
            "approval": state["approval"],
            "approver": self.approver.name,
            "executed": state["executed"],
            "result": result,
            "error": state["error"],
        })
        update: dict = {
            "history": history,
            "signatures": signatures,
            "step": state["step"] + 1,
            "steps_completed": state["steps_completed"] + 1,
        }
        if action is not None and action.type is ActionType.DONE \
                and state["policy_decision"] == Decision.ALLOW.value:
            update["status"] = STATUS_DONE
            update["stop_reason"] = "model claimed the task is done"
            return update
        # Repeated identical action, whatever its outcome, is a loop.
        recent = signatures[-self.config.repeated_action_limit:]
        if len(recent) == self.config.repeated_action_limit \
                and len(set(recent)) == 1 and action is not None:
            update["status"] = STATUS_LOOP_DETECTED
            update["stop_reason"] = (
                f"same action repeated {self.config.repeated_action_limit} "
                f"times: {summary}")
            return update
        if self._clock() - self._started_at >= self.config.wall_clock_seconds:
            update["status"] = STATUS_WALL_CLOCK_CAP
            update["stop_reason"] = (
                f"wall-clock cap {self.config.wall_clock_seconds}s reached")
        return update

    def _finish(self, state: LoopState) -> dict:
        self.audit.append({
            "event": "run_end",
            "run_id": self._run_id,
            "task": state["task"],
            "status": state["status"],
            "stop_reason": state["stop_reason"],
            "steps": state["steps_completed"],
            "provider": self.brain.provider.name,
            "model": state.get("model", self.brain.provider.model),
            "live": state.get("live", False),
            "blocked_count": state["blocked_count"],
            "invalid_count": state["invalid_count"],
            "approval_requested_count": state["approval_requested_count"],
            "approval_granted_count": state["approval_granted_count"],
            "approval_denied_count": state["approval_denied_count"],
            "injection_count": state["injection_count"],
            "error": state["error"],
        })
        return {}

    # -- graph -----------------------------------------------------

    def _build_graph(self):
        graph = StateGraph(LoopState)
        graph.add_node("observe", self._observe)
        graph.add_node("think", self._think)
        graph.add_node("policy", self._policy)
        graph.add_node("approval", self._approval)
        graph.add_node("act", self._act)
        graph.add_node("record", self._record)
        graph.add_node("finish", self._finish)
        graph.add_edge(START, "observe")
        graph.add_conditional_edges(
            "observe",
            lambda state: "finish" if state["status"] else "think",
            {"finish": "finish", "think": "think"})
        graph.add_conditional_edges(
            "think",
            lambda state: "finish" if state["status"]
            else "record" if state["action"] is None else "policy",
            {"finish": "finish", "record": "record", "policy": "policy"})
        graph.add_conditional_edges(
            "policy",
            lambda state: {"allow": "act", "approval": "approval",
                           "block": "record"}[state["policy_decision"]],
            {"act": "act", "approval": "approval", "record": "record"})
        graph.add_conditional_edges(
            "approval",
            lambda state: "act" if state["approval"] == "granted" else "record",
            {"act": "act", "record": "record"})
        graph.add_edge("act", "record")
        graph.add_conditional_edges(
            "record",
            lambda state: "finish" if state["status"] else "observe",
            {"finish": "finish", "observe": "observe"})
        graph.add_edge("finish", END)
        return graph.compile()

    # -- entry point ------------------------------------------------

    def run(self, task: str) -> RunResult:
        if not task.strip():
            raise ValueError("task must not be empty")
        self._run_id = uuid.uuid4().hex[:12]
        self._started_at = self._clock()
        calls_before = self.brain.provider.calls
        self.audit.append({
            "event": "run_start",
            "run_id": self._run_id,
            "task": task,
            "provider": self.brain.provider.name,
            "model": self.brain.provider.model,
            "executor": self.executor.name,
            "dry_run": self.executor.dry_run,
            "approver": self.approver.name,
            "max_steps": self.config.max_steps,
            "wall_clock_seconds": self.config.wall_clock_seconds,
            "allowed_apps": list(self.config.allowed_apps),
            "allowed_domains": list(self.config.allowed_domains),
        })
        initial: LoopState = {
            "task": task, "step": 1, "steps_completed": 0, "history": [],
            "status": "", "stop_reason": "", "screenshot_sha256": "",
            "last_screenshot_sha256": "", "same_screen_streak": 0,
            "action": None, "reasoning": "", "model": self.brain.provider.model,
            "live": False, "cached": False, "policy_decision": "",
            "policy_reason": "", "approval": "not_required",
            "executed": False, "result": "", "error": "",
            "injection_findings": [], "signatures": [],
            "blocked_count": 0, "invalid_count": 0,
            "approval_requested_count": 0, "approval_granted_count": 0,
            "approval_denied_count": 0, "injection_count": 0,
        }
        # Each step visits at most 6 nodes. The recursion limit sits
        # above the step cap so the cap, not LangGraph, stops the run.
        final = self._graph.invoke(
            initial,
            config={"recursion_limit": self.config.max_steps * 8 + 20})
        return RunResult(
            run_id=self._run_id,
            task=task,
            status=final["status"],
            stop_reason=final["stop_reason"],
            steps=final["steps_completed"],
            history=[HistoryEntry(**entry) for entry in final["history"]],
            provider=self.brain.provider.name,
            model=final.get("model", self.brain.provider.model),
            live=final.get("live", False),
            provider_calls=self.brain.provider.calls - calls_before,
            blocked_count=final["blocked_count"],
            invalid_count=final["invalid_count"],
            approval_requested_count=final["approval_requested_count"],
            approval_granted_count=final["approval_granted_count"],
            approval_denied_count=final["approval_denied_count"],
            injection_count=final["injection_count"],
            elapsed_seconds=self._clock() - self._started_at,
            audit_records=[record for record in self.audit.records
                           if record.get("run_id") == self._run_id],
        )
