"""Failure impact analysis (SG-09, SG-12): what breaks, what can absorb it."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set

from mission_management.task_model import RUNNING
from .resource_registry import ResourceRegistry


@dataclass
class ImpactReport:
    failed_nodes: List[str]
    affected_tasks: List[str] = field(default_factory=list)
    dependants: List[str] = field(default_factory=list)
    critical_affected: List[str] = field(default_factory=list)
    displaced_cpu: float = 0.0
    displaced_cpu_by_prio: Dict[str, float] = field(default_factory=dict)
    remaining_cpu_headroom: float = 0.0
    absorbable: bool = True
    cascade_risk: str = "LOW"          # LOW | ELEVATED | HIGH


def analyze(failed: List[str], registry: ResourceRegistry, scheduler, headroom_fraction: float = 0.85) -> ImpactReport:
    rep = ImpactReport(failed_nodes=sorted(failed))
    fset: Set[str] = set(failed)
    for t in scheduler.tasks.values():
        if t.owner in fset and t.state == RUNNING:
            rep.affected_tasks.append(t.task_id)
            rep.displaced_cpu += t.cpu
            rep.displaced_cpu_by_prio[t.priority] = rep.displaced_cpu_by_prio.get(t.priority, 0.0) + t.cpu
            if t.priority == "CRITICAL":
                rep.critical_affected.append(t.task_id)
    dep: Set[str] = set()
    for tid in rep.affected_tasks:
        dep |= scheduler.deps.dependants(tid)
    rep.dependants = sorted(dep - set(rep.affected_tasks))
    for n in registry.nodes(("ACTIVE",)):
        if n in fset:
            continue
        rs = registry.state[n]
        used = sum(a.cpu for a in registry.allocs(n))
        rep.remaining_cpu_headroom += max(rs.cpu_total * headroom_fraction - used, 0.0)
    rep.absorbable = rep.displaced_cpu <= rep.remaining_cpu_headroom
    if not rep.absorbable:
        rep.cascade_risk = "HIGH"
    elif rep.remaining_cpu_headroom > 0 and rep.displaced_cpu / rep.remaining_cpu_headroom > 0.6:
        rep.cascade_risk = "ELEVATED"
    return rep
