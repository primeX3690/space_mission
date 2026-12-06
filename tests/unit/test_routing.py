"""ZG-04 / ZG-05 routing unit tests."""
import unittest
from mesh_ref.routing import build_graph, shortest_path, next_hop, components


def lsa(t, **links):
    return {"inc": 0, "seq": 1, "t_origin": t, "links": links}


class TestRouting(unittest.TestCase):
    def test_bidirectional_check_removes_phantom_links(self):
        g = build_graph({"A": lsa(0, B=1.0), "B": lsa(0)}, 1.0, 16.0)
        self.assertNotIn("B", g["A"])

    def test_stale_lsa_ignored(self):
        self.assertEqual(build_graph({"A": lsa(0, B=1.0), "B": lsa(0, A=1.0)}, 100.0, 16.0), {})

    def test_cheapest_path_and_reroute(self):
        g = {"A": {"B": 1, "C": 5}, "B": {"A": 1, "D": 1}, "C": {"A": 5, "D": 1}, "D": {"B": 1, "C": 1}}
        self.assertEqual(shortest_path(g, "A", "D")[1], ["A", "B", "D"])
        del g["A"]["B"]; del g["B"]["A"]
        self.assertEqual(shortest_path(g, "A", "D")[1], ["A", "C", "D"])
        self.assertEqual(next_hop(g, "A", "D"), "C")

    def test_no_route_returns_none(self):
        g = {"A": {}, "B": {}}
        self.assertIsNone(shortest_path(g, "A", "B"))
        self.assertEqual(components(g), [["A"], ["B"]])

    def test_deterministic_tie_break(self):
        g = {"A": {"B": 1, "C": 1}, "B": {"A": 1, "D": 1}, "C": {"A": 1, "D": 1}, "D": {"B": 1, "C": 1}}
        self.assertEqual(len({tuple(shortest_path(g, "A", "D")[1]) for _ in range(20)}), 1)

    def test_split_horizon_avoids_bouncing_back(self):
        g = {"A": {"B": 1, "C": 3}, "B": {"A": 1, "C": 1}, "C": {"A": 3, "B": 1}}
        self.assertEqual(next_hop(g, "B", "A"), "A")
        self.assertEqual(next_hop(g, "B", "A", avoid="A"), "C")       # never send it straight back to where it came from


if __name__ == "__main__":
    unittest.main()
