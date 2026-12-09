# ADR 0003 — MQTT as the event interface to other devices

**Status:** accepted · **Date:** 2026-09

## Context
A second project, a MagicMirror with sensor detection, should show what the
pipeline currently detects and react to it (e.g. switch the display on).
The mirror runs on a different device, in a different language (Node.js),
and has its own release cycle.

## Decision
The pipeline publishes closed events and current presence over MQTT
(Mosquitto on the edge Pi). SQLite remains the single source of truth;
MQTT is a notification channel with no delivery guarantee beyond what QoS 1
and the in-memory queue provide. Contract: [docs/mqtt.md](../mqtt.md).

## Rationale
- **Decoupling:** the mirror only knows topics and a versioned JSON schema,
  not file paths, tables or Python code.
- **Push instead of poll:** presence should be visible within seconds without
  the mirror querying the database.
- **Retained messages + Last Will** answer "what is in view right now?" and
  "is the pipeline alive?" without custom code on the broker side.
- **Extensible:** further sensors or a Home Assistant server can subscribe to
  the same topics without changing the pipeline.
- **Robust:** if the broker fails, the vision pipeline keeps running — the same
  principle ADR 0002 applies to the reasoning layer.

## Consequences
- New dependency `paho-mqtt` on the Pi, imported lazily; without
  `--mqtt-host` everything behaves as before.
- Security: anonymous access on loopback only; on the LAN a password and an
  ACL that gives the mirror read-only access. Credentials only via environment
  variables or files on the device, never in the repo.
- Unencrypted MQTT on the home network is accepted deliberately. As soon as
  data leaves the LAN, TLS on port 8883 is mandatory.
- Schema changes increment `v`; consumers ignore unknown versions.

## Rejected alternatives
- **Mirror reads `events.db` directly** (e.g. via a network mount): couples it
  to the table schema, SQLite over network file systems is unreliable, and
  presence is not in the database at all.
- **HTTP API on the Pi:** the mirror would have to poll; push would need
  WebSockets or SSE — more custom code for the same result.
- **Home Assistant as an intermediate layer:** useful later, but too heavy as a
  prerequisite. Since Home Assistant speaks MQTT, the path stays open.
