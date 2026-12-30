# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Package entry point.
# Connections: Re-exports config, actions, brain, capture, coordinates,
#              desktop adapter, policy, providers, simulated desktop.

"""ScreenPilot, a vision-powered computer-use agent with deny-by-default safety."""

from .actions import ACTION_SCHEMA, Action, ActionType
from .brain import SYSTEM_INSTRUCTION, Brain, HistoryEntry, InvalidActionError
from .capture import CallableCapture, Screenshot, process_png
from .config import DEFAULT_CONFIG, Config
from .coordinates import ScreenSize, from_logical, to_logical
from .desktop import ExecutionResult, PyAutoGuiAdapter
from .policy import Decision, PolicyResult, SafetyPolicy
from .providers import (
    FakeVisionProvider, GeminiProvider, LiveCallBudget, OpenRouterProvider,
    ProviderUnavailable, make_provider,
)
from .simulated import SimulatedDesktop

__version__ = "0.1.0"
__all__ = [
    "ACTION_SCHEMA", "Action", "ActionType", "Brain", "CallableCapture",
    "Config", "DEFAULT_CONFIG", "Decision", "ExecutionResult",
    "FakeVisionProvider", "GeminiProvider", "HistoryEntry",
    "InvalidActionError", "LiveCallBudget", "OpenRouterProvider",
    "PolicyResult", "ProviderUnavailable", "PyAutoGuiAdapter",
    "SYSTEM_INSTRUCTION", "SafetyPolicy", "ScreenSize", "Screenshot",
    "SimulatedDesktop", "from_logical", "make_provider", "process_png",
    "to_logical",
]
