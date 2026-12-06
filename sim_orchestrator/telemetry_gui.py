"""Text dashboard (no GUI dependency): render a Constellation snapshot to terminal or HTML."""
from __future__ import annotations

import html
from typing import List


def snapshot_lines(c) -> List[str]:
    now = c.clock.now()
    L = [f"t={now:8.1f}s  nodes={len(c.nodes)}  up={sum(c.net.node_up.values())}  partitions={len(c.net.components())}",
         f"{'node':6} {'up':3} {'mode':10} {'nbrs':4} {'part':6} {'quorum':6} {'leader':6} {'store':5}"]
    for nid in c.ids:
        n = c.nodes[nid]
        L.append(f"{nid:6} {'Y' if c.net.node_up[nid] else 'N':3} {n.autonomy.mode:10} {len(n.neighbors):4d} "
                 f"{str(n.partition_id):6} {'no' if n.in_minority else 'yes':6} {str(n.election.leader_at(now)):6} {len(n.store):5d}")
    return L


def render_text(c) -> str:
    return "\n".join(snapshot_lines(c))


def render_html(c) -> str:
    return "<html><body><pre>" + html.escape(render_text(c)) + "</pre></body></html>"
