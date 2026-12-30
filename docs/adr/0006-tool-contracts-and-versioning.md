# ADR 0006 — Tool contracts are versioned per tool, only one version is live

**Status:** proposed · **Date:** 2026-12

## Context
The agent's tools (`src/edge/agent/tools.py`) have contracts: one JSON schema
per tool for input and output, and `"v": 1` in every output. Three consumers
will soon depend on them:

- the **model**, which reads the schema and the result,
- the **evaluation**, which compares tool calls and facts with expected ones,
- the **traces**, which are read long after the run.

Without a rule, a harmless-looking change could make an evaluation compare two
different things. [docs/mqtt.md](../mqtt.md) already has a rule for MQTT
payloads: consumers ignore versions they do not know, additions keep the
version, removing or renaming raises it.

## Decision
The tool contracts follow the same rule as MQTT, with these details.

**What is additive (version stays).** A new output field, a new value in an open
text field such as `basis`, a higher input limit, or a new input that has a
default in the code and accepts `null`. Consumers ignore fields they do not know.

**What is breaking (version goes up).** Removing or renaming a field, changing
its type, unit or meaning, a new mandatory input, or a lower input limit.
Meaning counts even if the schema stays the same: making `until` inclusive or
returning local time instead of UTC is breaking.

**Who raises the version.** Whoever changes the contract, in the same commit as
code, schema and tests. Each tool has its own version, so a change to
`query_events` does not touch the others. The contract tests enforce the shape;
a change of meaning has to be caught in review.

**How long v1 lives.** Until v2 replaces it on `main`. Agent, tools and
evaluation ship together from this repository, so only one version of a tool is
live and no old version is kept in the code. Traces and evaluation results keep
their `v` and the commit they were made with, which is enough to read them later.

**Descriptions are part of the behaviour.** The model picks tools by their
descriptions. Changing one does not raise the version, but the evaluation has to
run again before results are compared.

## Rationale
- **One rule for both interfaces.** Nobody has to remember whether a payload
  comes from MQTT or from a tool.
- **No parallel versions without need.** MQTT consumers live in another
  repository and are updated separately; the tools' consumers are not.
- **Per tool instead of globally.** A global version would mark contracts as
  changed that are not.

## Consequences
- `tools.py` takes the version of each tool from its schema. The six first tools
  are at version 2: their times are no longer UTC but in the configured zone.
- `models_used` is at version 3: events without a model left the list `models` and
  are counted in `events_without_model`. The model had counted them as a model.
- Output schemas must not set `additionalProperties: false`, otherwise every
  addition would be breaking. A contract test covers the top level.
- Traces record the commit (`scripts/deploy.sh` writes it for the Pi). The
  evaluation report has to do the same.
- Revisit when a consumer outside this repository uses the tools, for example
  through an MCP server. Then the old version has to stay until that consumer
  has moved.

## Rejected alternatives
- **Semantic versions (`1.2.0`) in every result:** more precise, but consumers
  only need to know whether they can read the result, and it costs tokens in
  every call.
- **No versions, only tests:** enough for the code, but old traces and
  evaluation results could no longer be read safely.
- **Keeping v1 and v2 side by side:** the model would see two similar tools and
  could pick the wrong one.
