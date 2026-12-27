# FaultlineGraph guide

[Back to the project](../README.md) · [HTTP API](#http-api) · [Local model](#local-model) · [Checks](#checks)

Run these commands from the repository root after completing the [quick start](../README.md#run-locally). Use one server at a time on the default port.

## Ask a time-specific question

Name one to four services and a single UTC cutoff in `HH:MM` format. The bundled incident uses one synthetic day. Without an explicit cutoff, the service uses 10:09 unless you set `--at`.

```sh
python3 app.py ask "Trace mobile and reports at 10:14"
python3 app.py ask "Trace checkout at 10:09 without storage"
python3 app.py ask "Why are search and inventory slow at 10:26?"
python3 app.py ask "Why are search and inventory slow at 10:27?"
```

The last pair isolates a routing change. A replica appears in the graph at 10:27 because the manifest arrives two minutes after the route becomes effective. The earlier query cannot use that path. Removing a dependency with `without` tests the sensitivity of the ranking. It cannot simulate the effects of an outage.

## How the score is calculated

The [search](../graph.py) enumerates simple paths up to a depth of five by default. `--depth` accepts 0 through 6. A depth of zero restricts the search to direct observations.

| Component | Calculation |
| --- | --- |
| Route strength | Multiply edge weights and apply a factor of 0.91 per hop. Keep the largest product for each destination. |
| Shared path fit | Take the geometric mean of the strongest route from each named service. Only dependencies reachable from all targets qualify. |
| Signal weight | Multiply strength by 1.00 for faults, 0.52 for changes or 0.32 for symptoms. |
| Freshness | Halve the contribution for every 32 minutes since the event occurred. |
| Decision | Multiply fit, signal weight and freshness. Abstain below 0.12. |

The trace exposes each component and every candidate path. At 10:09, storage scores **0.59066** for checkout and reports. The ledger scores **0.16428**. These values express a ranking for this fixture. They do not estimate the probability of a root cause.

## Replay another incident

Copy [the incident directory](../incident/) to `private/replay` and preserve the file headers. Assign unique IDs across all three sources.

| File | Important fields |
| --- | --- |
| [links.csv](../incident/links.csv) | `caller` depends on `dependency`. A link is active from `start` up to but excluding `end`. A blank end leaves it open. `known` determines when it becomes visible. |
| [signals.csv](../incident/signals.csv) | `at` records occurrence and `known` records arrival. A recovery uses `kind=clear` and points `clears` to an earlier signal for the same service. |
| [playbooks.json](../incident/playbooks.json) | Each runbook has an ID, a service and a suggested check. The system returns the first matching runbook. |

```sh
python3 app.py serve --incident private/replay --depth 4 --at 10:15
```

The replay treats service names, scheduled route end times and playbooks as predeclared metadata. Changes to those facts would require versioned manifests. Path enumeration can grow exponentially, so keep the graph and depth bounded.

## HTTP API

Start `python3 app.py serve`. In a second terminal, request the built-in examples or submit a question of up to 480 characters.

```sh
curl -s http://127.0.0.1:8312/examples
curl -s http://127.0.0.1:8312/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What links checkout and reports at 10:09?"}'
```

The [HTTP service](../runtime.py) returns the answer, evidence, trace, generation mode and elapsed time. It binds to loopback and defaults to port 8312. Set `--port` to choose another port. The demo has no user authentication or rate limiting. Keep it local.

## Local model

The default pipeline runs without a model. For a generated summary, start an OpenAI-compatible server on loopback with JSON Schema support. The [recorded CPU run](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md) used Ollama with Qwen 2.5 1.5B. With that model already installed and the server listening on port 11434, run the following command.

```sh
RAG_URL=http://127.0.0.1:11434/v1 python3 app.py serve --model qwen2.5:1.5b
```

The chat model receives the observed symptom to paraphrase. The application checks the measurement and assembles the service name, dependency paths and edge citations from the trace. This separation keeps the model from inventing connections.

[The adapter](../model.py) checks required source IDs, word overlap and numeric tokens. On success, `model_summary` appears alongside the original answer. On a failed generation check the original answer remains available and `generation` reads `offline fallback`. These checks cannot establish the meaning of every sentence. Compare the interpretation with its evidence.

## Checks

```sh
python3 -m unittest discover -v
python3 app.py evaluate
python3 preview.py --check
```

- [Pipeline tests](../test_pipeline.py) cover cycle handling, delayed telemetry, time boundaries and graph citations.
- [Model tests](../test_model.py) exercise the HTTP contract with a local fixture. The separate [CPU report](https://github.com/Djordje3002/FolioRAG/blob/main/docs/inference.md) records real model output on the synthetic examples.
- [GitHub Actions](../.github/workflows/ci.yml) runs Python 3.11 and 3.13. The 3.11 job also runs [Chrome checks](../browser_check.py) on the offline file at phone width and the live server at desktop width.

After changing the bundled examples, use `python3 preview.py --record` to regenerate the offline demo. Review the HTML diff before committing because recorded examples are public. Keep private data outside the tracked files.
