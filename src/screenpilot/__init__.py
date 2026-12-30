# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Package entry point.
# Connections: Re-exports config, actions, policy, providers, simulated.

"""ScreenPilot, a vision-powered computer-use agent with deny-by-default safety."""

from .actions import Action, ActionType
from .config import DEFAULT_CONFIG, Config
from .policy import Decision, PolicyResult, SafetyPolicy
from .providers import FakeVisionProvider, ProviderUnavailable, make_provider
from .simulated import SimulatedDesktop

__version__ = "0.1.0"
__all__ = [
    "Action", "ActionType", "Config", "DEFAULT_CONFIG", "Decision",
    "FakeVisionProvider", "PolicyResult", "ProviderUnavailable",
    "SafetyPolicy", "SimulatedDesktop", "make_provider",
]
