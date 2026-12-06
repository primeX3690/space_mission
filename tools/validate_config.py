"""Validate every configuration + scenario file. Exit 1 on any problem."""
from __future__ import annotations

import glob
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from mesh_ref.crypto import CryptoPolicy, PROFILES  # noqa: E402
from mission_management.priority_policy import load_policy as load_rp  # noqa: E402
from sim_orchestrator.config import ROOT, load_defaults, validate_defaults  # noqa: E402
from sim_orchestrator.scenario_loader import load_scenario  # noqa: E402


def main() -> int:
    errs = []
    d = load_defaults()
    errs += validate_defaults(d)
    try:
        load_rp(os.path.join(ROOT, "configs", "resource_policy.yaml"))
    except Exception as e:
        errs.append(f"resource_policy: {e}")
    c = d["cfg_crypto"]
    for k in ("approved_profiles", "deprecated_profiles", "forbidden_profiles"):
        for p in c.get(k, []):
            if p not in PROFILES:
                errs.append(f"crypto_policy.{k}: unknown profile {p}")
    pol = CryptoPolicy(c)
    for k in (pol.mesh_mac_profile, pol.ground_sig_profile, pol.kem_profile):
        if pol.classify(k) != "APPROVED":
            errs.append(f"crypto_policy: configured profile {k} is not APPROVED")
    for p in sorted(glob.glob(os.path.join(ROOT, "scenarios", "*.yaml"))):
        try:
            load_scenario(p)
        except Exception as e:
            errs.append(f"{os.path.basename(p)}: {e}")
    for e in errs:
        print("ERROR", e)
    print("config OK" if not errs else f"{len(errs)} problem(s)")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
