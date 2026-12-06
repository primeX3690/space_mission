"""Degradation level -> what stays allowed (SG-14, ZG-15)."""
from __future__ import annotations

from space_grid_os.safe_degradation import SHED_CLASSES

DESCRIPTION = {
    "NORMAL": "all classes run",
    "SHED_DEFERRABLE": "DEFERRABLE shed; priority data still stored and forwarded",
    "SHED_NORMAL": "DEFERRABLE and NORMAL shed",
    "MIN_SAFE": "only CRITICAL (minimum safe services) remain; no delivery guarantee is claimed",
}


def allowed_classes(level: int):
    return [c for c in ("CRITICAL", "HIGH", "NORMAL", "DEFERRABLE") if c not in SHED_CLASSES[level]]
