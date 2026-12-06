"""Configuration loading with validation (tools/validate_config.py uses the same code)."""
from __future__ import annotations

import hashlib
import json
import os
from typing import Any, Dict

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def load_yaml(path: str) -> Dict[str, Any]:
    p = path if os.path.isabs(path) else os.path.join(ROOT, path)
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict):
        raise ValueError(f"{path}: top level must be a mapping")
    return data


def config_hash(*objs: Any) -> str:
    return hashlib.sha256(json.dumps(objs, sort_keys=True, default=str).encode()).hexdigest()[:16]


def load_defaults() -> Dict[str, Any]:
    d = load_yaml("configs/default.yaml")
    for k, p in d.get("files", {}).items():
        d[f"cfg_{k}"] = load_yaml(p)
    return d


def validate_defaults(d: Dict[str, Any]) -> list:
    errs = []
    n = d["node"]
    if not n["hello_s"] < n["neighbor_timeout_s"]:
        errs.append("node.hello_s must be < neighbor_timeout_s")
    if n["neighbor_timeout_s"] < 2 * n["hello_s"]:
        errs.append("neighbor_timeout_s should be >= 2*hello_s to tolerate one lost hello")
    if not n["lsa_s"] < n["lsa_max_age_s"]:
        errs.append("lsa_s must be < lsa_max_age_s")
    if n["lsa_max_age_s"] < 2 * n["lsa_s"]:
        errs.append("lsa_max_age_s should be >= 2*lsa_s")
    if n["store_bytes"] <= 0 or n["store_packets"] <= 0:
        errs.append("store limits must be positive")
    if d["simulation"]["tick_s"] <= 0:
        errs.append("tick_s must be positive")
    c = d.get("cfg_crypto", {})
    if c.get("mesh_mac_profile") not in c.get("approved_profiles", []):
        errs.append("mesh_mac_profile must be an approved profile")
    if set(c.get("approved_profiles", [])) & set(c.get("forbidden_profiles", [])):
        errs.append("a profile cannot be both approved and forbidden")
    return errs
