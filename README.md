# FaultlineGraph

Reconstruct an incident using only the signals that had arrived by a given minute. FaultlineGraph traces service dependencies, ranks possible explanations and shows which observation changed the diagnosis.

**[Download the offline demo](https://github.com/Djordje3002/FaultlineGraph/raw/refs/heads/main/index.html)** &nbsp; · &nbsp; [Run locally](#run-locally) &nbsp; · &nbsp; [Evaluation](#evaluation) &nbsp; · &nbsp; [API and models](docs/guide.md)

[![FaultlineGraph shows checkout and reports converging on storage through the ledger](docs/overview.svg)](https://github.com/Djordje3002/FaultlineGraph/raw/refs/heads/main/index.html)

[![Regression checks](https://github.com/Djordje3002/FaultlineGraph/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/FaultlineGraph/actions/workflows/ci.yml) &nbsp; Python 3.11+ &nbsp; · &nbsp; GraphRAG · Python standard library &nbsp; · &nbsp; No API key required

## What changed in three minutes?

> **What links checkout and reports at 10:09?**  
> The leading hypothesis is **storage**. Both services depend on the ledger, which writes to storage. A disk queue spike was reported at 10:08. [See signal E03](incident/signals.csv#L4)

Ask at **10:06** and the answer is **ledger**. The storage problem had already happened, but its report was still two minutes away.

| Replay time, UTC | Leading hypothesis | What the operator could see |
| --- | --- | --- |
| 10:06 | Ledger | [E04](incident/signals.csv#L5) shows commits taking over two seconds. |
| 10:09 | Storage | [E03](incident/signals.csv#L4) arrived at 10:08 and describes a spike at 10:01. |
| 10:14 | Storage | The disk queue recovered at 10:12, but the recovery report had yet to arrive. |
| 10:16 | Insufficient evidence | [Five recovery reports](incident/signals.csv#L11-L15) clear the active signals. |

Open the downloaded HTML and switch between the first two questions to replay the change. The six recorded examples include a missing dependency and a late routing update.

## Run locally

```sh
git clone https://github.com/Djordje3002/FaultlineGraph.git
cd FaultlineGraph
python3 app.py ask "What links checkout and reports at 10:06?"
python3 app.py ask "What links checkout and reports at 10:09?"
python3 app.py serve
```

Open [FaultlineGraph on port 8312](http://127.0.0.1:8312). Try `Trace checkout at 10:09 without storage` to see which explanation ranks next. Removing a node affects that query alone.

## Follow the evidence

```mermaid
flowchart LR
    A[Checkout] -->|L03| B[Payments]
    B -->|L05| C[Ledger]
    D[Reports] -->|L10| C
    C -->|L06| E[Storage]
    E -.->|E03| F[Queue spike]
    E -.->|R01| G[Runbook]
```

The labels map directly to the [routing manifest](incident/links.csv), [event log](incident/signals.csv) and [runbooks](incident/playbooks.json).

1. **Rebuild the graph at the cutoff.** Each signal has an event time and an observation time. Late arrivals and recovery reports affect the replay only when they become visible.
2. **Find shared dependencies.** [The search](graph.py) follows paths of up to five hops from each named service, avoids cycles and keeps the strongest route to each common dependency.
3. **Rank competing explanations.** The score combines path strength, signal type, severity and age. Weak evidence triggers abstention. The winning answer includes the signal, the exact dependency paths and a suggested diagnostic check.

The graph supplies service names and paths. An [optional local model](docs/guide.md#local-model) can paraphrase the observation. A shared dependency is a lead for investigation. Proving the cause still requires operational evidence.

## Evaluation

The [24 synthetic scenarios](cases.json) cover late arrivals, recovery events, changing routes, unrelated outages and missing dependencies. Each case expects a service name or an abstention.

| Method | Correct decisions | Answers citing future evidence |
| --- | ---: | ---: |
| Direct observations only | 7 / 24 | 0 |
| Graph using event time alone | 15 / 24 | 5 |
| Graph using both clocks | **21 / 24** | **0** |

**Why two clocks matter.** Ignoring arrival times lets five answers cite a signal or route the operator could not yet see. Late recovery reports can also erase a valid lead too early. A [separate test](test_pipeline.py) checks that boundary.

**Where it fails.** One cache change narrowly clears the threshold. In two checkout scenarios, a nearby payments symptom outranks an earlier ledger warning. Run `python3 app.py evaluate` to inspect all three misses.

[Scoring, custom incidents and API](docs/guide.md) · [How a model missed the leading signal](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md)

---

**Related projects** &nbsp; [FolioRAG](https://github.com/Djordje3002/FolioRAG) for document retrieval · [MetricLens](https://github.com/Djordje3002/MetricLens) for verified analytics
