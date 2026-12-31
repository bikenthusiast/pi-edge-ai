# ADR 0005 — OpenAI Agents SDK as the agent framework, with interchangeable model providers

**Status:** accepted · **Date:** 2026-12

**Implementation:** provider layer, agent loop and local tracing exist
([docs/agent.md](../agent.md)); Bedrock is untested. Replaces the commitment to
Strands + Bedrock that ADR 0002 originally assumed.

## Context
The planned agent (ADR 0002) answers questions about the event log on the Pi.
So far Strands with AWS Bedrock as the only model provider was assumed; no code
exists for it yet. New requirement: the same agent should run against
**Azure AI Foundry** and **AWS Bedrock**, switchable by configuration, so both
providers can be evaluated under identical conditions.

Evaluation criteria:

1. Runs on the Pi 4 (aarch64, Python 3.13, 4 cores shared with the vision
   pipeline and possibly MagicMirror).
2. Can run against Azure Foundry **and** Bedrock without changing agent code.
3. Clean tracing of every run (model call, tool call, tokens, latency),
   storable locally, with no mandatory upload to a vendor.
4. Adoption in enterprise projects.

Checked on 2026-12-09 against PyPI and each framework's documentation:

| | OpenAI Agents SDK | Claude Agent SDK | Google ADK | Strands |
|---|---|---|---|---|
| Version | 0.26.2 | 0.2.190 | 2.16.0 | 1.69.0 |
| Package | pure Python | Python + bundled Claude Code runtime as a subprocess, aarch64 wheel | pure Python, pulls in FastAPI/Uvicorn/Watchdog | pure Python, pulls in boto3 |
| Azure Foundry | OpenAI-compatible endpoint, native client | native (`CLAUDE_CODE_USE_FOUNDRY`), Claude models only | via LiteLLM | via OpenAI or LiteLLM provider |
| Bedrock | Bedrock's OpenAI-compatible endpoint, native client | native (`CLAUDE_CODE_USE_BEDROCK`), Claude models only | via LiteLLM | native, default |
| Tools | `@function_tool`, schema from type hints | in-process MCP server (`@tool`); built-in file/shell tools must be switched off | Python functions | `@tool` |
| Tracing | built in, custom trace processors | hooks, OpenTelemetry optional | OpenTelemetry | OpenTelemetry |

## Decision
**OpenAI Agents SDK** (`openai-agents`) as the agent framework. Both providers
are reached through their **OpenAI-compatible Chat Completions endpoint**:

- Azure Foundry: the `…/openai/v1` endpoint of the Foundry resource
- Bedrock: `bedrock-runtime.<region>.amazonaws.com/openai/v1` or `bedrock-mantle`

The provider layer is therefore a small factory that builds an
`OpenAIChatCompletionsModel` from environment variables (`EDGE_AGENT_PROVIDER`,
endpoint, model ID). No LiteLLM, no proxy.

Tracing: upload to OpenAI is disabled; a custom trace processor writes each run
as JSONL on the Pi (the basis for the evaluation).

## Rationale
- **One client for both clouds.** Azure and Bedrock both speak Chat
  Completions. Switching providers changes base URL, key and model ID, not the
  code. This meets criterion 2 without an extra dependency.
- **Light on the Pi.** Pure Python, no second process, no server dependencies.
  The vision pipeline keeps its cores.
- **Tools fit the guardrails.** The agent only has the tools we register; there
  are no built-in file or shell tools to switch off first. Read-only tools stay
  the default.
- **Tracing is part of the framework.** Model and tool spans come without an
  extra library; a custom processor is enough for local traces.
- **Free choice of model** on both sides, not just one model family.

## Consequences
- Chat Completions only, not the Responses API: many non-OpenAI endpoints do
  not support it. Responses-only features (tool search, server-side
  conversation state, among others) are not available. The SDK is to be
  configured so that ignored features raise errors.
- Which models support tool use over Chat Completions on which endpoint must be
  checked live per provider before deploying (implementation in stage 0).
- For a fair provider comparison, deploy **the same model** on both sides where
  possible; where that is not possible, state the difference in the evaluation.
- Bedrock via the OpenAI-compatible endpoint authenticates with a Bedrock API
  key. It is tied to the Pi's IAM user and inherits its minimal permissions;
  lifetime and rotation are documented with the IAM task.
- Two cloud accounts: both with a low budget alarm, resources torn down after
  tests. Credentials only on the Pi.
- `openai-agents` goes into `requirements-pi.txt`; imports in the agent module
  stay lazy, so `make test` on the Mac runs without cloud access.

## Rejected alternatives
- **Claude Agent SDK:** the strongest alternative. It talks to Foundry and
  Bedrock natively and so allows comparing the same model on two clouds.
  Against it: it starts a bundled Claude Code runtime as a subprocess (memory
  and cores on the Pi), ships a coding toolset that must be switched off
  entirely for a read-only agent, and ties the agent to Claude models. Claude in
  Foundry also runs only as Global Standard or with a US data zone, not with an
  EU data zone. Revisit if comparing the same model family matters more than
  footprint and freedom of model choice.
- **Google ADK:** Azure and Bedrock only via LiteLLM; heavier dependencies
  (FastAPI, Uvicorn, Watchdog) that the Pi does not need.
- **Strands:** best Bedrock integration and the previous assumption, but no
  advantage over a client that treats both clouds the same; Azure would be the
  secondary path rather than an equal one.
- **Microsoft Agent Framework:** strong Foundry integration, Bedrock support
  only partial according to its documentation. Not examined further.
