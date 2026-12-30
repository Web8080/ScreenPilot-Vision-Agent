# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: Hash-linked audit trail, one JSON record per line.
# Connections: Written by the agent loop, checked by the verify-audit
#              command. Screenshot hashes only, never screenshots.
"""Hash-linked audit trail.

Every record carries the hash of the record before it, so editing,
deleting or reordering a past record breaks verification from that
point on. This is tamper evidence, not tamper proofing: anyone with
write access to the file could rewrite the whole chain, which is why
the trail belongs in storage the operator controls.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

GENESIS_HASH = "0" * 64


def _canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, default=str)


def compute_hash(prev_hash: str, payload: dict) -> str:
    """Hash one record payload chained to the previous record hash."""
    material = prev_hash + _canonical(payload)
    return hashlib.sha256(material.encode()).hexdigest()


@dataclass(frozen=True)
class AuditVerification:
    ok: bool
    records: int
    errors: list[str] = field(default_factory=list)


def verify_records(records: list[dict]) -> AuditVerification:
    """Recompute the chain. Any edit, gap or reorder fails here."""
    errors: list[str] = []
    prev_hash = GENESIS_HASH
    for index, record in enumerate(records, 1):
        if not isinstance(record, dict):
            errors.append(f"record {index} is not a JSON object")
            continue
        if record.get("seq") != index:
            errors.append(
                f"record {index} has seq {record.get('seq')!r}, expected {index}")
        if record.get("prev_hash") != prev_hash:
            errors.append(f"record {index} prev_hash does not match the chain")
        payload = {key: value for key, value in record.items() if key != "hash"}
        expected = compute_hash(str(record.get("prev_hash", "")), payload)
        if record.get("hash") != expected:
            errors.append(f"record {index} hash mismatch, record was edited")
        prev_hash = str(record.get("hash", ""))
    return AuditVerification(ok=not errors, records=len(records), errors=errors)


def read_audit(path: str | Path) -> list[dict]:
    """Read every record from a JSONL audit file."""
    records = []
    for line_number, line in enumerate(
            Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"audit line {line_number} is not valid JSON: {exc.msg}"
            ) from exc
    return records


def verify_audit(path: str | Path) -> AuditVerification:
    """Verify an audit file on disk. A missing file never verifies."""
    audit_path = Path(path)
    if not audit_path.exists():
        return AuditVerification(
            ok=False, records=0, errors=[f"audit file not found: {audit_path}"])
    try:
        records = read_audit(audit_path)
    except ValueError as exc:
        return AuditVerification(ok=False, records=0, errors=[str(exc)])
    if not records:
        return AuditVerification(ok=False, records=0, errors=["audit file is empty"])
    return verify_records(records)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditTrail:
    """Append-only hash-linked trail, in memory and optionally on disk.

    When the file already holds records, appending resumes the chain
    from the last record. A corrupt existing file is refused rather
    than extended, so a broken trail is never quietly papered over.
    """

    def __init__(self, path: str | Path | None = None,
                 clock: Callable[[], str] = _utc_now) -> None:
        self.path = Path(path) if path is not None else None
        self._clock = clock
        self.records: list[dict] = []
        self._prev_hash = GENESIS_HASH
        if self.path is not None and self.path.exists() \
                and self.path.stat().st_size > 0:
            existing = read_audit(self.path)
            check = verify_records(existing)
            if not check.ok:
                raise ValueError(
                    f"existing audit trail {self.path} fails verification: "
                    f"{'; '.join(check.errors)}")
            self.records = existing
            if existing:
                self._prev_hash = str(existing[-1]["hash"])

    @property
    def last_hash(self) -> str:
        return self._prev_hash

    def append(self, event: dict) -> dict:
        """Chain one event onto the trail and persist it if on disk."""
        payload = {
            "seq": len(self.records) + 1,
            "ts": self._clock(),
            "prev_hash": self._prev_hash,
            **event,
        }
        record = {**payload, "hash": compute_hash(self._prev_hash, payload)}
        self.records.append(record)
        self._prev_hash = record["hash"]
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(_canonical(record) + "\n")
                handle.flush()
        return record

    def verify(self) -> AuditVerification:
        return verify_records(self.records)
