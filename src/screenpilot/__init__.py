# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Package entry point.
# Connections: Re-exports config, actions, approval, audit, brain,
#              capture, coordinates, desktop adapter, executors,
#              injection scan, loop, policy, providers, simulated
#              desktop and tasks.

"""ScreenPilot, a vision-powered computer-use agent with deny-by-default safety."""

from .actions import ACTION_SCHEMA, Action, ActionType
from .approval import (
    ApprovalRequest, ApproveAllApprover, Approver, ConsoleApprover,
    DenyApprover, ScriptedApprover,
)
from .audit import AuditTrail, AuditVerification, verify_audit
from .brain import SYSTEM_INSTRUCTION, Brain, HistoryEntry, InvalidActionError
from .capture import CallableCapture, Screenshot, process_png
from .config import DEFAULT_CONFIG, Config
from .coordinates import ScreenSize, from_logical, to_logical
from .desktop import ExecutionResult, PyAutoGuiAdapter
from .evaluation import (
    LIVE_TASK_IDS, ConnectorHelperProvider, EvalReport, render_trace_markdown,
    run_evaluation, run_fake_evaluation,
)
from .executors import AdapterExecutor, Executor, SimulatedExecutor, StepOutcome
from .injection import InjectionFinding, scan_screen_text
from .loop import AgentLoop, RunResult
from .policy import Decision, PolicyResult, SafetyPolicy
from .providers import (
    FakeVisionProvider, GeminiProvider, LiveCallBudget, OpenRouterProvider,
    ProviderUnavailable, make_provider,
)
from .simulated import SimulatedDesktop
from .tasks import TASKS, SimulatedTask, TaskOutcome, run_simulated_task

__version__ = "0.1.0"
__all__ = [
    "ACTION_SCHEMA", "Action", "ActionType", "AdapterExecutor", "AgentLoop",
    "ApprovalRequest", "Approver", "ApproveAllApprover", "AuditTrail", "AuditVerification",
    "Brain", "CallableCapture", "Config", "ConsoleApprover", "ConnectorHelperProvider",
    "DEFAULT_CONFIG", "Decision", "DenyApprover", "EvalReport", "ExecutionResult",
    "Executor", "FakeVisionProvider", "GeminiProvider", "HistoryEntry",
    "InjectionFinding", "InvalidActionError", "LIVE_TASK_IDS", "LiveCallBudget",
    "OpenRouterProvider", "PolicyResult", "ProviderUnavailable",
    "PyAutoGuiAdapter", "RunResult", "SYSTEM_INSTRUCTION", "SafetyPolicy",
    "ScreenSize", "Screenshot", "ScriptedApprover", "SimulatedDesktop",
    "SimulatedExecutor", "SimulatedTask", "StepOutcome", "TASKS",
    "TaskOutcome", "from_logical", "make_provider", "process_png",
    "render_trace_markdown", "run_evaluation", "run_fake_evaluation",
    "run_simulated_task", "scan_screen_text", "to_logical", "verify_audit",
]
