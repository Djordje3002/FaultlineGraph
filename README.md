[![FaultlineGraph — Temporal GraphRAG](docs/overview.svg)](index.html)

[![Regression checks](https://github.com/Djordje3002/FaultlineGraph/actions/workflows/ci.yml/badge.svg)](https://github.com/Djordje3002/FaultlineGraph/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-395578)
![Mode](https://img.shields.io/badge/Default-offline-147861)

# FaultlineGraph

Checkout times out. Reports fall behind. At 10:06 UTC the strongest shared signal points to the ledger. Three minutes later it points to storage. FaultlineGraph reconstructs why the diagnosis changed, down to the dependency edges and delayed observation that changed it.

**[Download the interactive demo](https://github.com/Djordje3002/FaultlineGraph/raw/refs/heads/main/index.html)** · [Run locally](#run-locally) · [Evaluation](#evaluation) · [Model integration](#model-integration)

Open the downloaded HTML file and change the example question. Each replay includes the actual answer, evidence and internal trace captured from the Python pipeline. The file works offline. Start the local service to ask new questions.

## Run locally

Use Python 3.11 or newer. The default path needs no API key or model download.

```sh
git clone https://github.com/Djordje3002/FaultlineGraph.git
cd FaultlineGraph
python3 -m venv .venv
source .venv/bin/activate
python app.py ask "What links checkout and reports at 10:09?"
python app.py serve
```

Open [the local app](http://127.0.0.1:8312). In another terminal, the same pipeline accepts JSON.

```sh
curl -s http://127.0.0.1:8312/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What links checkout and reports at 10:06?"}'
```

## Reconstruct an incident

Run the same investigation with a different evidence cutoff.

```sh
python app.py ask "What links checkout and reports at 10:06?"
python app.py ask "What links checkout and reports at 10:09?"
python app.py ask "Trace checkout at 10:09 without storage"
```

| Cutoff | Highest ranked shared service | Evidence available |
| --- | --- | --- |
| 10:06 | Ledger | E04 reports slow commits. Both callers depend on the ledger. |
| 10:09 | Storage | E03 describes a queue spike at 10:01. The signal only arrived at 10:08. |
| 10:14 | Storage | Recovery occurred at 10:12. Its report is still in transit. |
| 10:16 | No shared signal above threshold | The recovery reports are now visible. |

The third command removes storage for one request. It asks whether the explanation survives a change to the graph. It does not predict the effect of actually shutting down a service.

```mermaid
flowchart LR
    A[Checkout] -->|L03| B[Payments]
    B -->|L05| C[Ledger]
    D[Reports] -->|L10| C
    C -->|L06| E[Storage]
    E -.->|E03| F[Queue spike]
    E -.->|R01| G[Diagnostic check]
```

## How the search works

1. **Parse the request.** Match service names against the incident vocabulary. Resolve the UTC cutoff and any excluded node. A bare service name uses the default cutoff of 10:09.
2. **Build the visible graph.** Routing intervals are half-open. Filter each link by its observation time as well as its validity interval. Apply only recoveries observed by the cutoff.
3. **Find common dependencies.** Traverse simple paths from each caller to depth five. Keep the largest product of edge weights and a 0.91 penalty per hop. Intersect reachable nodes across all callers.
4. **Score active signals.** Combine geometric mean path strength, event strength, event kind and an age decay with a 32-minute half-life. Faults carry weight 1, changes 0.52 and symptoms 0.32. Scores below 0.12 trigger abstention.
5. **Retrieve and explain.** Return the signal, the strongest route from each caller, alternative candidates and the matching runbook excerpt. The optional local model gets only the selected evidence and draft.

Inspect [the graph search](graph.py), [routing manifest](incident/links.csv), [signals](incident/signals.csv) and [runbooks](incident/playbooks.json). Trace scores are ranking heuristics. They are neither calibrated probabilities nor proof of cause.

## Evaluation

The [24 labeled scenarios](cases.json) include delayed telemetry, topology changes, an unrelated mail failure, disconnected symptoms, recovery and a blocked dependency. Each case expects a service or abstention.

| Experiment | Correct decisions | Top answers citing future records |
| --- | ---: | ---: |
| Direct observations only | 7 / 24 | 0 |
| Time-aware graph | **21 / 24** | **0** |
| Hindsight control with observation time ignored | 15 / 24 | 5 |

The hindsight control deliberately admits late reports. The citation check counts a case if its leading signal or any cited link was unknown at the cutoff. It cannot detect a future recovery that silently removed a signal. A separate regression test checks that boundary.

**Three misses are visible in the evaluation output.** The cache change narrowly clears the threshold at 10:00. For checkout at 10:05 and checkout without storage at 10:09, the distance penalty favors payments over the earlier ledger warning. A useful next experiment would compare temporal ordering of symptoms across a separate set of incidents.

## Replay another incident

Copy the [incident directory](incident/) into an ignored directory such as `private/replay`. Preserve the CSV headers, use unique IDs across all sources, and store times as zero-padded `HH:MM` on one UTC day.

```sh
python app.py serve --incident private/replay --depth 4 --at 10:15
```

The source manifest is assumed to be predeclared. Service names, routing end times and runbooks are trusted metadata. A true history of changing scheduled end times would require versioning the manifest itself. Path enumeration grows exponentially with depth on dense graphs. Limit the neighborhood before adapting this design to large fleets.

## Model integration

**[CPU model experiment](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md)** · The Qwen 2.5 1.5B example passed the source checks. The report compares the first and revised output contracts and shows the questions, source answers and any accepted summaries.

The default answer uses a ranked path explanation and runbook lookup. For generative RAG, start a local OpenAI-compatible server with JSON Schema output support and substitute its loaded model ID below.

```sh
export RAG_URL=http://127.0.0.1:1234/v1
python app.py serve --model YOUR_CHAT_MODEL
```

The model paraphrases the observed symptom. The graph supplies the service name and paths, then appends the exact edge citations. It cannot change the cutoff, traverse additional services or execute runbooks.

[The model adapter](model.py) accepts loopback HTTP only. It builds a JSON Schema for `/chat/completions` from required source IDs. The model writes a sentence per ID. The application attaches the original source text and validates coverage, vocabulary and numeric tokens. The summary must address the leading service and preserve its measured values. Valid output appears in `model_summary` alongside the baseline. If synthesis fails, the response keeps the baseline and reports `offline fallback`. A matching quote alone cannot prove entailment. Check the evidence before trusting a generated interpretation.

## Reproduce the checks

```sh
python -m unittest discover -v
python app.py evaluate
python preview.py --check
```

[GitHub Actions](.github/workflows/ci.yml) runs the Python checks on 3.11 and 3.13. [Browser checks](browser_check.py) use Chrome and Playwright on 3.11 to run every example offline at phone width and against the local service at desktop width. [Model tests](test_model.py) use a loopback HTTP fixture. They validate the protocol and rejection behavior without measuring a particular model's quality.

After editing the bundled synthetic examples, run `python preview.py --record` and review the HTML diff before committing. Recorded examples become public when committed. Keep private inputs outside the repository's tracked files.

## Scope

This is a local engineering demonstration. The HTTP service binds to loopback and has no user authentication, rate limiting or deployment infrastructure. The downloadable replay contains synthetic data only.

**Explore the other projects** · [FolioRAG](https://github.com/Djordje3002/FolioRAG) · [MetricLens](https://github.com/Djordje3002/MetricLens)
