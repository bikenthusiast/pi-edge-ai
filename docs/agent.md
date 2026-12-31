# Agent

**Status:** the agent answers questions about the event log on the Pi. Azure
Foundry is the active provider, Bedrock is prepared but untested.

The agent loop will run on the Pi and only send model requests to the cloud
([ADR 0002](adr/0002-agent-runs-on-the-pi.md)). Which cloud answers is a matter
of configuration ([ADR 0005](adr/0005-choice-of-agent-framework.md)): solid
lines exist, dashed ones are planned.

```mermaid
flowchart LR
    subgraph Pi["Raspberry Pi"]
        ENV["azure.env / bedrock.env<br/>mode 600, outside the repo"] --> CFG["config.py<br/>load_settings()"]
        SEL["EDGE_AGENT_PROVIDER<br/>or --provider"] --> CFG
        CFG -->|ProviderSettings| PRV["provider.py<br/>build_model()"]
        PRV --> CHK["check.py<br/>end-to-end check"]
        PRV --> AG["ask.py<br/>agent loop"]
        AG --> TL["tools.py<br/>read-only"]
        TL -->|mode=ro| DB[("events.db")]
        AG --> TR["traces.jsonl"]
    end
    PRV -->|HTTPS| AZ["Azure AI Foundry<br/>EU data zone"]
    PRV -.->|HTTPS| BR["AWS Bedrock"]
```

| Module | Job | Needs the SDK |
|---|---|---|
| `edge.agent.config` | choose the provider, read and validate its settings | no |
| `edge.agent.provider` | build the Chat Completions model, remove the trace upload | yes, imported lazily |
| `edge.agent.check` | two short requests with one tool call | yes, imported lazily |
| `edge.agent.tools` | read-only tools over the event log | no |
| `edge.agent.ask` | the agent loop and its command line | yes, imported lazily |
| `edge.agent.tracing` | one JSON line per run | yes, imported lazily |
| `edge.agent.evaluation` | questions with known answers, scoring, report | yes, imported lazily |

## Ask a question

```bash
make ask-pi Q="What did the camera see this morning?"
make ask-pi Q="Was there unusual activity in the last 7 days?" DB=demo.db
```

or on the Pi `.venv/bin/python -m edge.agent.ask "..."`. Below the answer are the
tools and periods that were really queried. They come from the trace, not from
the model.

- At most six rounds per question, then the run stops with an error.
- Relative times are resolved by a tool in the zone `EDGE_AGENT_TIMEZONE`,
  default `Europe/Berlin`.
- The cloud receives the question and the tool results: labels, times, numbers.
  No images and no notes.
- Exit code 1 means that there is no answer, 2 that the configuration, the log or
  an installation is missing.

## Evaluation

```bash
make eval-pi NOTE="camera and mirror offline"
```

asks 19 questions about an invented, fixed event log and writes a report to
`docs/evaluation/`. The questions, the expected tools and the expected facts are
in `src/edge/agent/evaluation/questions.json`, next to the log (`fixture.py`).
"Now" is fixed at 2026-12-16 14:30, so every run asks the same thing.

| Figure | Meaning |
|---|---|
| Right tool and period | a suitable tool was asked for the expected period |
| Facts in the answers | expected facts found, by pattern |
| Latency, median and p95 | question to answer, without the waiting for the token limit |
| Cost per question | tokens times list price, see `PRICES` in `scoring.py` |
| Repeated requests | requests the client had to send again |

A run passes if tool, period and all facts are right and no known mistake is in the answer.
Other mistakes can slip through, so read the answers in the JSON file from time to
time.
The patterns can reject a correct answer in unusual words, so the report quotes
everything that did not pass.

With 19 runs p95 is simply the slowest one; `ARGS="--repeat 3"` gives a better figure.
`ARGS="--only last_swipe --repeat 5"` asks one question five times. Run the evaluation again
after every change to a tool description, the instructions or the model.

## Traces

Each run, failed ones included, appends one line to `traces.jsonl` in the
current directory (`--traces` changes that). Only the owner can read the file.

| Field | Content |
|---|---|
| `v`, `ts`, `commit` | trace version, time, deployed commit |
| `provider`, `model`, `db`, `question` | what was asked, with which model, about which log |
| `steps` | model calls with tokens, duration and number of requests, tool calls with arguments, result and duration |
| `input_tokens`, `output_tokens`, `latency_ms` | totals |
| `answer`, `error` | one of the two is `null` |

The file is not rotated. The last run, readable:
`tail -n 1 traces.jsonl | python3 -m json.tool`.

## Configuration

One file per provider in `~/.config/pi-edge-ai/` on the Pi. Variables set in the
process environment win over the file.

| | Azure (`azure.env`) | Bedrock (`bedrock.env`) |
|---|---|---|
| Endpoint | `AZURE_FOUNDRY_BASE_URL` | `BEDROCK_BASE_URL` |
| Model | `AZURE_FOUNDRY_DEPLOYMENT` | `BEDROCK_MODEL` |
| Key | `AZURE_FOUNDRY_API_KEY` | `BEDROCK_API_KEY` |

The provider is chosen by `--provider`, then `EDGE_AGENT_PROVIDER`, then
`azure`. Loading fails with a clear message if

- the file can be read by other users (`chmod 600` fixes it),
- a value is missing,
- the file names a different provider than the selected one,
- the endpoint is not `https://`.

## Check a provider

On the Pi, in the project directory:

```bash
.venv/bin/python -m edge.agent.check
.venv/bin/python -m edge.agent.check --provider bedrock
```

Exit code 0 means the model called the tool and used its result, 1 means the
request or the answer failed, 2 means the configuration or an installation is
missing.

## Tools

`EventTools(db)` offers seven methods. Each has a contract with input and output
in `src/edge/agent/schemas/<tool>.json`.

| Tool | Answers | Limits |
|---|---|---|
| `query_events(since, until, label, limit, order)` | single events, newest or oldest first | 100 events |
| `summarise_events(since, until)` | counts per label | 50 labels, `total` counts all |
| `models_used(since)` | which weights produced the events, and since when each is in use; gestures are counted apart | |
| `pipeline_status()` | current time, time of the last event | |
| `event_rate(since, until, bucket, label)` | events per 15 minutes, hour or day | 168 buckets |
| `unusual_periods(since, until, bucket, label)` | buckets with clearly more or fewer events than usual, and whole quiet days | 168 buckets, 20 results |
| `resolve_period(period, date)` | "this morning", "last week" or a weekday as `since` and `until` | |

A label that was never recorded is reported as `label_never_recorded`, together
with the `known_labels`. Otherwise a guessed label would look like "it never
happened".

Rules of the contracts:

- Every output has its version in `"v"`. Adding a field keeps the version, removing or
  changing one raises it, as in [mqtt.md](mqtt.md). Details:
  [ADR 0006](adr/0006-tool-contracts-and-versioning.md).
- Times need an offset. A time without one is rejected instead of guessed.
  Outputs have the offset of the configured zone (UTC until version 1).
- Ranges include `since` and exclude `until`.
- `truncated` says when there is more than was returned.
- `note` is not returned: free text does not belong in a prompt.

The database is opened with `mode=ro`, so SQLite itself refuses writes.

`pipeline_status` only looks at the log and cannot tell a quiet camera from a
stopped pipeline. It says so with `"running": null`. The retained MQTT status
could fill this in later without a new version.

### Time series

The tools compute, the model only explains. `unusual_periods` uses a fixed rule:

1. **Usual** is the median. With at least five complete days, a 15-minute or
   hourly bucket is compared with the same time on the other days, otherwise
   with all buckets. `baseline` says which.
2. **Unusual** is more than three spreads away. The spread is the largest of the
   robust deviation (1.4826 × MAD), the square root of the median and 1.
3. Incomplete buckets and the time before the first event are left out. Below
   five buckets the answer is `"enough_data": false`.

4. Whole days are always checked as well and reported in `quiet_days`. With one or
   two events per hour no single empty hour stands out, but an empty day does.
   Fewer than five complete days give `null`.

Limits to know:

- `low` can mean a quiet day or a stopped pipeline, the log does not tell.
- With a median of nine or less, a bucket can never be reported as `low`. The same
  holds for `quiet_days`: below about ten events per day an empty day is not found.
- Weekdays and weekends are not told apart.
- Chance alone produces up to about one report per week of hourly buckets
  (simulated with random events). A single hit is a hint, not a proof.
- Buckets are counted from `since`. Pass local midnight to get local days; on the
  days when the clocks change, a `day` is still 24 hours.

### Trying it without a camera

`python -m edge.events.demo demo.db` writes seven days of invented events, marked
with `source="demo"`, including one burst.
