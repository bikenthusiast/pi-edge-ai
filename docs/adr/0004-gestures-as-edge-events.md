# ADR 0004 — Gesture recognition lives in pi-edge-ai and is published as an edge event

**Status:** proposed · **Date:** 2026-10

## Context
The MagicMirror should react to hand gestures; first use case: swipe →
QR code for the guest Wi-Fi. The chosen sensor is a DFRobot SEN0628
(VL53L7CX, 8×8 distance matrix, UART5), deliberately **without a camera** for
privacy (decision in the MagicMirror project, 2026-09-29). The sensor has no
built-in gesture function; the 8×8 frames must be classified on the Pi.

The open question was which repository sensor reading and classification
belong in: directly in the MagicMirror (like `presence.py` for the radar) or here.

## Decision
Perception here, reaction in the mirror:

- **pi-edge-ai** reads the sensor, classifies, writes each gesture as a row in
  `events.db` and publishes it on `edge/<device>/gesture`
  (contract: [docs/mqtt.md](../mqtt.md), schema v1).
- **raspberrypi-magicmirror** subscribes to the topic, maps gestures to actions
  and triggers them through its existing mechanism (ADR-001 and ADR-008 there).

Frames come through a common interface from three sources: synthetic,
recording (JSONL) or sensor. The first classifier is rule-based
(`rules-v1`, centroid path of the near zones).

## Rationale
- **Same job as the vision pipeline:** sensor data → inference → one event per
  episode → event log + MQTT. Store, publisher, deploy boundary and
  hardware-free tests already exist here.
- **Decoupling through a contract:** the mirror only knows the topic and the
  JSON, not the classification. A later learned classifier (TinyML on recorded
  frames) changes nothing for the mirror except `model`.
- **Testable without hardware:** synthetic frames and recordings allow an
  end-to-end slice before the sensor is wired up.
- **Own topic instead of `events`:** gestures are commands, not observations.
  Consumers of `events` should not suddenly have to interpret swipes.

## Consequences
- `gesture` is **not retained**; consumers discard stale messages (QoS 1
  redelivery after reconnect) and duplicates via `id`.
- Gestures go into the same `events` table as image classifications,
  distinguishable by `source` (`sen0628`, `synthetic`, `replay`) and `model`.
- The sample payload `tests/fixtures/contract/gesture_v1.json` exists in both
  repositories and must be changed in both together.
- Today the pipeline and the mirror run on the **same** Pi 4 B (see README,
  benchmark with MagicMirror). ADR 0003 mentions a different device; the
  contract works either way because host and port are configurable on the
  consumer side.
- The sensor's orientation in the frame is calibrated via `--rotate`/`--mirror`,
  not in code.

## Rejected alternatives
- **Everything in the MagicMirror repo** (a script like `presence.py`): fewer
  parts, but classification would be coupled to the mirror, with no event log
  and without the existing test infrastructure.
- **Camera with hand detection (MediaPipe):** contradicts the privacy decision,
  costs CPU (inference already halves with the mirror running) and would be
  throwaway work once the sensor is in place.
- **Gesture code on the sensor's RP2040:** possible (ST STSW-IMG035), but custom
  firmware is a project of its own; can be revisited later, the contract would stay.
