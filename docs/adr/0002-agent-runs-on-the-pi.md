# ADR 0002 — The agent runs on the Pi, not in the cloud

**Status:** accepted · **Date:** 2026-08 · **Revised:** 2026-12

**Implementation:** `edge.agent.ask` runs the loop on the Pi with read-only
tools and a local trace per run, see [docs/agent.md](../agent.md). GPIO and
camera tools and retrieval do not exist yet.

## Context
The Edge Ops Copilot agent could run on the Pi or in the cloud (Lambda,
Bedrock AgentCore Runtime, Foundry Agent Service).

The first version assumed Strands with AWS Bedrock as the only model provider.
Since 2026-12 the same agent is meant to run against Azure AI Foundry and AWS
Bedrock; framework and provider wiring are covered by
[ADR 0005](0005-choice-of-agent-framework.md).

## Decision
The agent loop runs on the Pi; only model inference (later also retrieval)
goes to the cloud, to Azure Foundry or Bedrock depending on configuration.

## Rationale
- Tools need local access: GPIO, camera, the SQLite event log.
- A cloud-side agent would have to reach the Pi over an inbound connection —
  extra attack surface, NAT problems.
- The edge/cloud split is the project's core architectural argument.
- With the loop on the Pi, the model provider is just an outbound HTTPS
  endpoint and can be swapped without touching the tools.

## Consequences
- The Pi needs credentials for each active provider: a dedicated IAM user with
  minimal permissions for Bedrock, a Foundry resource with a minimal role for
  Azure. Both live only on the Pi, never in the repo; rotation is documented
  with the implementation.
- Two cloud accounts mean twice the cost risk: budget alarms in both.
- If the network is down, the vision pipeline keeps working and only the
  reasoning layer fails. This is intended; a test covers the agent's side: it
  reports the unreachable endpoint and traces the run.

## Rejected alternatives
- **Bedrock Agents Classic:** closed to new customers since 2026-07-30.
- **Everything in Lambda:** loses the edge aspect, forces frame uploads.
- **Hosted agent service (Foundry Agent Service, AgentCore Runtime):** same
  objections as Lambda, plus lock-in to one cloud.
