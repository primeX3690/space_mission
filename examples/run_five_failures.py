"""Minimal example: build a constellation, kill five satellites, measure delivery."""
import os
import random
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from sim_orchestrator.harness import Constellation  # noqa: E402

c = Constellation(5, 6, seed=3)
c.settle(45)
dead = ["S01", "S12", "S23", "S34", "S40"]
c.kill(*dead)
c.run(30)
alive = [n for n in c.ids if n not in dead]
rng, msgs = random.Random(1), {}
for i in range(40):
    s, d = rng.sample(alive, 2)
    msgs[c.nodes[s].send_data(d, {"i": i})] = (s, d)
    c.run(1)
c.run(10)
print(c.delivery_stats(msgs))
