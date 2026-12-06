"""Audit trail for every admission/scheduling decision (SG-20)."""
from __future__ import annotations

from typing import Any, Dict, List


class PolicyAudit:
    def __init__(self, log, policy_version: str = "default-1"):
        self.log = log
        self.policy_version = policy_version
        self.counts: Dict[str, int] = {}

    def decision(self, kind: str, req: str, **fields: Any) -> None:
        self.counts[kind] = self.counts.get(kind, 0) + 1
        self.log.emit(f"audit.{kind}", req, policy=self.policy_version, **fields)

    def records(self, kind: str | None = None) -> List[dict]:
        if kind is None:
            return [r for r in self.log.records if r["kind"].startswith("audit.")]
        return self.log.of_kind(f"audit.{kind}")
