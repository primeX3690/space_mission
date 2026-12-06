"""Append-only, hash-chained event log (ZG-16, SG-20 evidence).

Each record carries the SHA-256 of the previous record, so truncation or edits are detectable with
``verify_chain``. This is tamper-*evidence*, not tamper-proofing.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Optional


class EventLog:
    GENESIS = "0" * 64

    def __init__(self, clock, node: str = "sim"):
        self.clock = clock
        self.node = node
        self.records: List[Dict[str, Any]] = []
        self._prev = self.GENESIS

    def emit(self, kind: str, req: Optional[str] = None, **fields: Any) -> Dict[str, Any]:
        rec = {"seq": len(self.records), "t": round(self.clock.now(), 6), "node": fields.pop("node", self.node),
               "kind": kind, "req": req, "data": fields, "prev": self._prev}
        rec["hash"] = self._digest(rec)
        self._prev = rec["hash"]
        self.records.append(rec)
        return rec

    @staticmethod
    def _digest(rec: Dict[str, Any]) -> str:
        body = {k: v for k, v in rec.items() if k != "hash"}
        return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()

    def verify_chain(self) -> bool:
        prev = self.GENESIS
        for r in self.records:
            if r["prev"] != prev or self._digest(r) != r["hash"]:
                return False
            prev = r["hash"]
        return True

    def of_kind(self, *kinds: str) -> List[Dict[str, Any]]:
        ks = set(kinds)
        return [r for r in self.records if r["kind"] in ks]

    def requirements_covered(self) -> set:
        return {r["req"] for r in self.records if r["req"]}

    def dump_jsonl(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as f:
            for r in self.records:
                f.write(json.dumps(r, sort_keys=True, default=str) + "\n")

    @classmethod
    def load_records(cls, path: str) -> Iterable[Dict[str, Any]]:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
