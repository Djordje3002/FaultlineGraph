"""Replay a synthetic incident and quantify two common investigation errors."""
import json
from pathlib import Path

from graph import Incident, minute
from runtime import ROOT, run

EXAMPLES = [
    "What links checkout and reports at 10:09?",
    "What links checkout and reports at 10:06?",
    "Trace checkout at 10:09 without storage",
    "Why are search and inventory slow at 10:26?",
    "Why are search and inventory slow at 10:27?",
    "Trace mobile and reports at 10:14"
]


def configure(p):
    p.add_argument("--incident", type=Path, default=ROOT / "incident")
    p.add_argument("--at", default="10:09", help="Default observation cutoff in HH:MM UTC")
    p.add_argument("--depth", type=int, choices=range(7), default=5)


def engine(args):
    minute(args.at)
    incident = Incident(args.incident)
    return lambda question: incident.ask(question, args.at, args.depth)


def evaluate():
    incident = Incident(ROOT / "incident")
    cases = json.loads((ROOT / "cases.json").read_text())
    reports = {}
    for mode in ("direct_only", "temporal_graph", "leaky_hindsight"):
        errors, future, ignored = [], [], 0
        for question, expected in cases:
            trace = incident.ask(question)["trace"]
            at = trace["at"]
            predictions = incident.investigate(
                trace["targets"], at, blocked=trace["excluded"],
                depth=0 if mode == "direct_only" else 5,
                omniscient=mode == "leaky_hindsight"
            )
            best = predictions[0] if predictions and predictions[0]["score"] >= .12 else None
            actual = best["service"] if best else None
            if actual != expected:
                errors.append({"question": question, "expected": expected, "predicted": actual})
            if best:
                keys = [best["signal"], *(k for path in best["links"] for k in path)]
                if any(incident.by_id[k]["known"] > at for k in keys):
                    future.append(question)
            elif expected is not None:
                ignored += 1
        reports[mode] = {"correct": len(cases) - len(errors), "cases": len(cases),
                         "future_citations": len(future), "missed_answers": ignored, "errors": errors}
    return reports


if __name__ == "__main__":
    run("FaultlineGraph", 8312, EXAMPLES, engine, configure, evaluate)
