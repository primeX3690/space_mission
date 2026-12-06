"""Verify a dumped JSONL event log: hash chain intact, sequence contiguous. Usage: python observability/log_verify.py file.jsonl"""
import hashlib
import json
import sys


def verify(path: str) -> bool:
    prev, seq = "0" * 64, 0
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        r = json.loads(line)
        body = {k: v for k, v in r.items() if k != "hash"}
        digest = hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()
        if r["prev"] != prev or r["hash"] != digest or r["seq"] != seq:
            print(f"BROKEN at seq {r.get('seq')}")
            return False
        prev, seq = r["hash"], seq + 1
    print(f"OK: {seq} records")
    return True


if __name__ == "__main__":
    sys.exit(0 if verify(sys.argv[1]) else 1)
