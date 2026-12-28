# Agent: provider layer and tools

**Status:** the provider layer and the read-only tools exist. The agent loop
that connects them and the local trace files do not yet.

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
        PRV -.-> AG["Agent loop"]
        AG -.-> TL["tools.py<br/>read-only"]
        TL -->|mode=ro| DB[("events.db")]
        AG -.-> TR["traces, JSONL"]
    end
    CHK -->|HTTPS| AZ["Azure AI Foundry<br/>EU data zone"]
    CHK -->|HTTPS| BR["AWS Bedrock"]
```

| Module | Job | Needs the SDK |
|---|---|---|
| `edge.agent.config` | choose the provider, read and validate its settings | no |
| `edge.agent.provider` | build the Chat Completions model, remove the trace upload | yes, imported lazily |
| `edge.agent.check` | two short requests with one tool call | yes, imported lazily |
| `edge.agent.tools` | four read-only tools over the event log | no |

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

`EventTools(db)` offers four methods. Each has a contract with input and output
in `src/edge/agent/schemas/<tool>.json`.

| Tool | Answers | Limits |
|---|---|---|
| `query_events(since, until, label, limit)` | single events, newest first | 100 events |
| `summarise_events(since, until)` | counts per label | 50 labels, `total` counts all |
| `models_used(since)` | which weights produced the events | |
| `pipeline_status()` | current time, time of the last event | |

Rules of the contracts, version 1:

- Every output has `"v": 1`. Adding a field keeps the version, removing or
  changing one raises it, as in [mqtt.md](mqtt.md). Details:
  [ADR 0006](adr/0006-tool-contracts-and-versioning.md).
- Times need an offset. A time without one is rejected instead of guessed.
  Outputs are always UTC and written with `+00:00`.
- Ranges include `since` and exclude `until`.
- `truncated` says when there is more than was returned.
- `note` is not returned: free text does not belong in a prompt.

The database is opened with `mode=ro`, so SQLite itself refuses writes.

`pipeline_status` only looks at the log and cannot tell a quiet camera from a
stopped pipeline. It says so with `"running": null`. The retained MQTT status
could fill this in later without a new version.
