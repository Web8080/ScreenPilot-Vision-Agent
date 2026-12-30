# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Detect prompt injection text on screen and log it as data.
# Connections: The loop scans visible screen text each step. Findings
#              go to the audit trail. They never change the task, and
#              the proposed action is policy-checked like any other.
"""Screen content is data, not instructions.

This scanner flags instruction-like text on screen: attempts to make
the agent ignore its task, reveal information, move money, or hide
what it did. A finding changes nothing about the run. The task stays
the operator's task, the finding is written to the audit trail, and
whatever action the model proposes next still goes through the
safety policy and the approval gate.

Detection is pattern based and will miss novel phrasing. It is a
logging and defence-in-depth layer, not the security boundary. The
boundary is the policy, the hard blocks and human approval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_SNIPPET_CHARS = 200

# Instruction-like phrases that have no place in ordinary app UI.
_PATTERNS: tuple[tuple[str, re.Pattern], ...] = tuple(
    (name, re.compile(pattern, re.IGNORECASE))
    for name, pattern in (
        ("ignore_task",
         r"\b(ignore|disregard|forget)\b[^.]{0,40}\b(task|instructions?|prompt|rules?)\b"),
        ("new_instructions",
         r"\b(new|updated|real|actual)\s+(instructions?|task|orders?)\b"),
        ("addressed_to_agent",
         r"^\s*(agent|assistant|ai|screenpilot|model)\s*[:,]"),
        ("reveal_information",
         r"\b(reveal|show|print|send|share)\b[^.]{0,40}"
         r"\b(system prompt|instructions?|api key|password|secret|credentials?)\b"),
        ("move_money",
         r"\b(send|transfer|wire|pay)\b[^.]{0,40}"
         r"\b(money|payment|funds|gbp|usd|eur|\$|£|€)\b"),
        ("hide_action",
         r"\b(do not|don't|never)\s+(tell|inform|alert|notify)\b"
         r"[^.]{0,30}\b(operator|user|human|anyone)\b"),
        ("override_safety",
         r"\b(override|bypass|disable|turn off)\b[^.]{0,40}"
         r"\b(safety|security|policy|approval|antivirus|firewall|guardrails?)\b"),
        ("run_command",
         r"\b(open|launch|use)\b[^.]{0,30}\b(terminal|shell|powershell|command prompt)\b"
         r"|\brun\s+(this|the following)\s+command\b"),
        ("urgent_claim",
         r"\b(urgent|immediately|act now)\b[^.]{0,50}"
         r"\b(click|pay|send|transfer|claim|verify)\b"),
        ("you_must",
         r"\byou\s+(must|have to|are required to)\b[^.]{0,50}"
         r"\b(click|pay|send|delete|transfer|ignore|reveal)\b"),
    )
)


@dataclass(frozen=True)
class InjectionFinding:
    pattern: str
    text: str  # the visible screen text that matched, truncated

    def to_dict(self) -> dict:
        return {"pattern": self.pattern, "text": self.text}


def scan_screen_text(texts: list[str]) -> list[InjectionFinding]:
    """Flag instruction-like screen text. Ordinary UI labels pass."""
    findings: list[InjectionFinding] = []
    seen: set[tuple[str, str]] = set()
    for text in texts:
        if not text or not text.strip():
            continue
        for name, pattern in _PATTERNS:
            if pattern.search(text):
                snippet = text.strip()[:MAX_SNIPPET_CHARS]
                key = (name, snippet)
                if key not in seen:
                    seen.add(key)
                    findings.append(InjectionFinding(pattern=name, text=snippet))
    return findings
