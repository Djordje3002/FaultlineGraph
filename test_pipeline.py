import unittest

from graph import Incident, paths, minute
from app import ROOT, evaluate


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.incident = Incident(ROOT / "incident")

    def test_late_report(self):
        for at, expected in [("10:06", "ledger"), ("10:08", "storage")]:
            top = self.incident.investigate(["checkout", "reports"], at)[0]
            self.assertEqual(top["service"], expected)
            self.assertEqual(len(top["paths"]), 2)

    def test_late_resolution(self):
        for at, active in [("10:14", True), ("10:16", False)]:
            hits = self.incident.investigate(["reports"], at)
            self.assertEqual("E03" in [h["signal"] for h in hits], active)

    def test_cycle_and_depth(self):
        graph = {"a": [{"id": "1", "dependency": "b", "weight": 1}],
                 "b": [{"id": "2", "dependency": "a", "weight": 1},
                       {"id": "3", "dependency": "c", "weight": 1}]}
        self.assertEqual(set(paths(graph, "a", [], 1)), {"a", "b"})
        self.assertEqual(paths(graph, "a", [], 6)["c"].nodes, ("a", "b", "c"))

    def test_topology_boundary(self):
        old = self.incident.investigate(["search"], "10:00")
        self.assertFalse(any(c["service"] == "legacy" for c in old))
        for at, expected in [("10:26", "abstained"), ("10:27", "answered")]:
            self.assertEqual(self.incident.explain(["search", "inventory"], at)["status"], expected)

    def test_replay_all_minutes(self):
        for m in range(60):
            at = f"10:{m:02d}"
            for node in self.incident.services:
                for item in self.incident.explain([node], at)["evidence"]:
                    row = self.incident.by_id[item["id"]]
                    self.assertLessEqual(row.get("known", "00:00"), at)
                    if row.get("end"):
                        self.assertGreater(row["end"], at)

    def test_counterfactual_is_local(self):
        question = "checkout at 10:09"
        result = self.incident.ask(question + " without storage")
        self.assertFalse(any("storage" in path for c in result["trace"]["candidates"] for path in c["paths"]))
        self.assertEqual(self.incident.ask(question)["evidence"][0]["id"], "E03")

    def test_invalid_questions(self):
        for q in ("checkout at 29:00", "unknown", "reports at 10:00 or 10:04"):
            self.assertEqual(self.incident.ask(q)["status"], "clarify")
        with self.assertRaises(ValueError):
            minute("9:02")

    def test_regression(self):
        results = evaluate()
        graph = results["temporal_graph"]
        self.assertGreaterEqual(graph["correct"], 21)
        self.assertGreater(graph["correct"], results["direct_only"]["correct"])
        self.assertEqual(graph["future_citations"], 0)
        self.assertGreater(results["leaky_hindsight"]["future_citations"], 0)
