"""A single UTC incident day with separate occurrence and observation clocks."""
import csv
from dataclasses import dataclass
import heapq
import json
import math
from pathlib import Path
import re

CLOCK = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")
KIND = {"fault": 1.0, "change": .52, "symptom": .32, "clear": 0.0}


def minute(value):
    if not CLOCK.fullmatch(value):
        raise ValueError(f"Bad UTC time {value}")
    return int(value[:2]) * 60 + int(value[3:])


def records(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


@dataclass(frozen=True)
class Route:
    gain: float
    nodes: tuple[str, ...]
    links: tuple[str, ...]


def paths(edges, source, blocked, depth):
    """Max-product routes. A cheaper but longer path cannot consume a shorter path's budget."""
    frontier = [(-1.0, (source,), ())]
    found = {}
    while frontier:
        cost, nodes, links = heapq.heappop(frontier)
        here = nodes[-1]
        if here in blocked:
            continue
        found.setdefault(here, Route(-cost, nodes, links))
        if len(links) >= depth:
            continue
        for edge in edges.get(here, []):
            nxt = edge["dependency"]
            if nxt not in nodes:
                weight = float(edge["weight"]) * 0.91
                heapq.heappush(frontier, (cost * weight, nodes + (nxt,), links + (edge["id"],)))
    return found


class Incident:
    def __init__(self, root: Path):
        self.links = records(root / "links.csv")
        self.events = records(root / "signals.csv")
        self.books = json.loads((root / "playbooks.json").read_text())
        rows = self.links + self.events + self.books
        self.by_id = {r["id"]: r for r in rows}
        if len(rows) != len(self.by_id):
            raise ValueError("Duplicate source ID")
        self.services = set()
        for edge in self.links:
            self.services.update((edge["caller"], edge["dependency"]))
            if (not 0 < float(edge["weight"]) <= 1 or
                    (edge["end"] and minute(edge["end"]) <= minute(edge["start"]))):
                raise ValueError("Invalid edge")
            minute(edge["known"])
            minute(edge["start"])
        for e in self.events:
            if (e["kind"] not in KIND or not 0 < float(e["strength"]) <= 1 or
                    minute(e["known"]) < minute(e["at"]) or e["service"] not in self.services):
                raise ValueError("Invalid signal")
            if e["kind"] == "clear":
                prior = self.by_id.get(e["clears"], {})
                if (prior.get("kind") not in {"fault", "change", "symptom"} or
                        prior["service"] != e["service"] or prior["at"] > e["at"]):
                    raise ValueError("Invalid recovery target")

    def investigate(self, targets, at, *, blocked=(), depth=5, omniscient=False):
        now = minute(at)
        edges = {}
        for row in self.links:
            if ((omniscient or row["known"] <= at) and row["start"] <= at
                    and (not row["end"] or at < row["end"])):
                edges.setdefault(row["caller"], []).append(row)
        routes = [paths(edges, source, blocked, depth) for source in targets]
        common = set.intersection(*(set(r) for r in routes)) if routes else set()
        visible = [e for e in self.events if e["at"] <= at and (omniscient or e["known"] <= at)]
        resolved = {e["clears"] for e in visible if e["kind"] == "clear"}
        scores = []
        for e in visible:
            node = e["service"]
            if node not in common or e["id"] in resolved or e["kind"] == "clear":
                continue
            trails = [r[node] for r in routes]
            fit = math.prod(t.gain for t in trails) ** (1 / len(trails))
            freshness = 2 ** (-(now - minute(e["at"])) / 32)
            strength = float(e["strength"]) * KIND[e["kind"]]
            score = fit * freshness * strength
            scores.append({"service": node, "signal": e["id"], "score": round(score, 5),
                           "fit": round(fit, 5), "freshness": round(freshness, 5),
                           "strength": round(strength, 5),
                           "paths": [list(t.nodes) for t in trails],
                           "links": [list(t.links) for t in trails]})
        return sorted(scores, key=lambda item: (-item["score"], item["signal"]))

    def explain(self, targets, at, blocked=(), depth=5):
        ranked = self.investigate(targets, at, blocked=blocked, depth=depth)
        trace = {"targets": targets, "at": at, "excluded": list(blocked), "candidates": ranked}
        if not ranked or ranked[0]["score"] < .12:
            return {"status": "abstained", "answer": "No shared path has sufficient active evidence.",
                    "evidence": [], "trace": trace}
        top = ranked[0]
        row = self.by_id[top["signal"]]
        text = f'{row["at"]} UTC · {row["service"]} · {row["detail"]}. Observed at {row["known"]}.'
        evidence = [{"id": row["id"], "title": f'{row["kind"]} signal', "text": text}]
        answer = [f'Leading hypothesis at {at} UTC — {row["service"]}. {row["detail"]}. [{row["id"]}]']
        used = set()
        for nodes, links in zip(top["paths"], top["links"]):
            if links:
                answer.append(" → ".join(nodes) + " " + " ".join(f"[{k}]" for k in links))
            for key in links:
                if key not in used:
                    edge = self.by_id[key]
                    evidence.append({"id": key, "title": "Routing manifest",
                                     "text": f'{edge["caller"]} depends on {edge["dependency"]}. '
                                             f'Valid from {edge["start"]}, known at {edge["known"]}.'})
                    used.add(key)
        for book in self.books:
            if book["service"] == row["service"]:
                evidence.append({"id": book["id"], "title": "Runbook", "text": book["text"]})
                answer.append(f'Next check — {book["text"]} [{book["id"]}]')
                break
        return {"status": "answered", "answer": "\n".join(answer), "evidence": evidence, "trace": trace}

    def ask(self, question, default="10:09", depth=5):
        query = question.lower().strip(" ?.")
        main, _, removed = query.partition(" without ")
        def entities(text):
            return list(dict.fromkeys(w for w in re.findall(r"[\w-]+", text) if w in self.services))
        targets, blocked = entities(main), entities(removed)
        times = re.findall(r"\b\d{1,2}:\d{2}\b", query)
        if (not targets or len(targets) > 4 or len(times) > 1 or
                (times and not CLOCK.fullmatch(times[0])) or (removed and not blocked)):
            return {"status": "clarify", "answer": "Name one to four services and a single HH:MM UTC time.",
                    "trace": {"services": sorted(self.services)}, "evidence": []}
        return self.explain(targets, times[0] if times else default, blocked, depth)
