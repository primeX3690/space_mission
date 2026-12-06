"""Composition root: builds a fully wired Space Grid OS instance."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from .admission_control import AdmissionController
from .cascade_protection import CascadeProtection
from .fault_containment import Containment
from .lease_fencing import LeaseTable
from .node_rejoin import NodeRejoin
from .policy_audit import PolicyAudit
from .recovery_manager import RecoveryManager
from .resource_registry import ResourceRegistry
from .resource_state import ResourceState
from .retry_circuit_breaker import BreakerRegistry
from .safe_degradation import DegradationManager
from .task_priority import PriorityPolicy
from .workload_scheduler import WorkloadScheduler


@dataclass
class GridOS:
    registry: ResourceRegistry
    policy: PriorityPolicy
    audit: PolicyAudit
    admission: AdmissionController
    scheduler: WorkloadScheduler
    cascade: CascadeProtection
    degradation: DegradationManager
    containment: Containment
    rejoin: NodeRejoin
    recovery: RecoveryManager
    leases: LeaseTable


def build_grid(log, states: Iterable[ResourceState], policy: Optional[PriorityPolicy] = None, lease_ttl_s: float = 60.0,
               protect: bool = True, breaker_kw: Optional[dict] = None, cascade_kw: Optional[dict] = None) -> GridOS:
    policy = policy or PriorityPolicy()
    reg = ResourceRegistry()
    for s in states:
        reg.add(s)
    audit = PolicyAudit(log, policy.version)
    adm = AdmissionController(reg, policy, audit)
    leases = LeaseTable()
    sch = WorkloadScheduler(reg, adm, audit, policy, leases, BreakerRegistry(log, **(breaker_kw or {})), lease_ttl_s)
    casc = CascadeProtection(sch, audit, **(cascade_kw or {}))
    deg = DegradationManager(sch, reg, audit)
    if not protect:
        sch.cascade = None
        sch.degradation = None
    cont = Containment(reg, audit)
    rej = NodeRejoin(reg, audit, cont)
    rec = RecoveryManager(reg, sch, casc, deg if protect else None, cont, rej, audit)
    return GridOS(reg, policy, audit, adm, sch, casc, deg, cont, rej, rec, leases)


def make_states(n: int, prefix: str = "S", **over) -> list:
    return [ResourceState(**{"node": f"{prefix}{i:02d}", **over}) for i in range(n)]
