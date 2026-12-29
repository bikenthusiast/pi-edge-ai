# pi-edge-ai

Real-time image classification on a Raspberry Pi 4, turned into a clean event
stream that other devices can consume, and that an LLM agent can query.

The Pi runs a quantised MobileNet on a USB webcam feed, collapses thousands of
per-frame predictions into a handful of meaningful events, stores them in
SQLite and publishes them over MQTT. The reasoning layer — an agent that
answers questions like *"what did the camera see this morning?"* — runs its loop
on the device and only calls the model in the cloud (Azure AI Foundry; AWS
Bedrock is prepared but untested). It can read the event log, not change it. See
[docs/agent.md](docs/agent.md).

The project is as much about **engineering the edge/cloud boundary** as about
the model: what runs where, what gets deployed, what keeps working when the
network is gone.

## Architecture

```mermaid
flowchart LR
    subgraph Pi["Raspberry Pi 4 (aarch64)"]
        CAM[USB webcam<br/>MJPG 640×480] --> GRAB[CameraStream<br/>grabber thread]
        GRAB --> INF[LiteRT<br/>MobileNet v2 uint8]
        INF --> DEB[Debouncer<br/>hysteresis + cooldown]
        DEB --> DB[(SQLite<br/>events.db)]
        DEB --> MQ[MQTT publisher]
        AG[Agent loop<br/>OpenAI Agents SDK] -->|read-only| DB
    end
    MQ --> BROKER[[Mosquitto]]
    BROKER --> MM[MagicMirror<br/>MMM-EdgeEvents]
    AG -.->|inference| LLM[Azure AI Foundry<br/>or AWS Bedrock]
```

| Zone | Contents | How it gets there |
|---|---|---|
| Mac | everything | `git clone` |
| Git | everything except model weights and secrets | `git push` |
| Pi | `src/`, `models/`, `tests/`, runtime requirements | `make deploy` (rsync filter) |
| Azure (AWS planned) | no files, API calls only | from the Pi at runtime, when the agent is asked |

## Highlights

- **One event per episode, not per frame.** A 15 FPS classifier would write
  over a million rows a day. The `Debouncer` needs a label to hold for several
  frames to open an episode, keeps it alive with a lower exit threshold
  (hysteresis), and closes it after a cooldown. It records the peak score and
  the true duration, including the confirmation window.
- **Hardware-free core, tested on the Mac.** Preprocessing, dequantisation,
  debouncing, the event store and the MQTT payloads are pure Python. OpenCV,
  LiteRT and paho are imported lazily, so the suite runs on an Intel Mac where
  LiteRT has no wheels; hardware tests are marked and run on the Pi.
- **Deployment boundary as code.** `scripts/deploy.sh` is an explicit rsync
  allow-list — what is not listed never reaches the device.
- **Built for long unattended runs.** Threaded capture so camera latency and
  inference overlap, SQLite in WAL mode with `synchronous=NORMAL` to spare the
  SD card, graceful shutdown on SIGTERM, model provenance on every row.
- **Decoupled consumers.** Events and live presence go out over MQTT with a
  versioned JSON schema, retained state and a Last Will, so a display knows
  both *what is in view* and *whether the Pi is alive*.

## Performance

Median latency on a Raspberry Pi 4 B, 4 threads, XNNPACK, after warm-up:

| Model | Input | Size | Median | p95 | FPS |
|---|---|---|---|---|---|
| MobileNet v2 1.0 (uint8) | 224×224 | 3,526 KB | 17.4 ms | 20.2 ms | 57.5 |
| MobileNet v1 0.25 (uint8) | 128×128 | 513 KB | 1.4 ms | 1.5 ms | 713.6 |

MobileNet v1 0.25 is ~12.4× faster, but agrees with v2 on only 4 of 5 sample
images and with far lower confidence (28–86 % vs. 64–100 %). v2 stays the
default. Agreement is not accuracy; see `edge/vision/benchmark.py`.

**With MagicMirror running on the same Pi**, inference roughly halves and gets
noisier, because the mirror's Electron UI competes for the same four cores:

| Model | Median | p95 | FPS | Median range (3 runs) |
|---|---|---|---|---|
| MobileNet v2 1.0 (uint8) | 32.2 ms | 42.8 ms | 31.0 | 29.9–49.0 ms |
| MobileNet v1 0.25 (uint8) | 2.0 ms | 4.3 ms | 510.3 | 1.9–3.0 ms |

FPS here is pure inference (`1000 / median`). The end-to-end live pipeline
(webcam 640×480 → preprocessing → v2 → debouncer → SQLite/MQTT) runs at
~13–14 FPS with MagicMirror stopped.

**Measurement conditions:** `make bench-pi` (5 sample images × 20 runs =
100 inferences per model, `fit=crop`), 3 runs 30 s apart per condition; the
tables show the middle run. Raspberry Pi 4 Model B Rev 1.4, active cooling
(fan), no throttling (`vcgencmd get_throttled` = 0x0 after the runs).
Debian GNU/Linux 13 (trixie), Python 3.13.5, ai-edge-litert 2.2.0,
measured 2026-09-27. With MagicMirror stopped, the median varied by <1 %
between runs.

## Hardware

| Component | Notes |
|---|---|
| Raspberry Pi 4 B | 64-bit Raspberry Pi OS (Trixie); `uname -m` must print `aarch64` |
| Power supply | official 5 V / 3 A recommended |
| Storage | microSD (A2) or USB 3 SSD, ≥ 16 GB free |
| USB webcam | any UVC camera that offers **MJPG** — with YUYV only, USB bandwidth caps 640×480 at 5–10 FPS |

## Quick start

On the Mac (Python ≥ 3.11):

```bash
make setup        # venv with dev tools
make models       # download weights listed in models/manifest.txt
make test         # hardware-free test suite
```

First deployment to the Pi (set its SSH host and project path in `pi.env`):

```bash
make deploy                                        # runs the tests, then rsync
make bootstrap-pi                                  # one-time setup on the Pi
make run-pi                                        # classify a sample image
```

Day to day:

```bash
make test-pi        # full suite on the device, including camera tests
make bench-pi       # compare all models in models/
make pipeline       # live pipeline for 60 s
make report         # events of the last 24 h
make mqtt-watch     # follow the MQTT stream
```

To check the camera on the Pi: `v4l2-ctl --list-devices` and
`v4l2-ctl -d /dev/video0 --list-formats-ext` (MJPG should be listed).

## Project layout

```
src/edge/vision/    model loading, preprocessing, camera, live pipeline, benchmark
src/edge/events/    SQLite event log, CLI report, MQTT publisher
src/edge/gesture/   8×8 depth frames → swipe gestures (synthetic, replay, SEN0628)
src/edge/agent/     agent: provider layer, read-only tools, loop with local traces
tests/              runs on the Mac; hardware-marked tests run on the Pi
scripts/            deploy, one-time Pi bootstrap, model download
docs/adr/           architecture decision records
docs/mqtt.md        MQTT topics, payload schema, broker setup
docs/agent.md       agent: usage, provider configuration, tool contracts, traces
```

## Design decisions

- [ADR 0001](docs/adr/0001-litert-instead-of-tflite-runtime.md) — LiteRT instead of `tflite-runtime`
- [ADR 0002](docs/adr/0002-agent-runs-on-the-pi.md) — the agent loop runs on the Pi, not in the cloud (accepted)
- [ADR 0003](docs/adr/0003-mqtt-as-event-interface.md) — MQTT as the event interface to other devices
- [ADR 0004](docs/adr/0004-gestures-as-edge-events.md) — gesture recognition lives here and is published as an edge event (proposed)
- [ADR 0005](docs/adr/0005-choice-of-agent-framework.md) — OpenAI Agents SDK, with Azure AI Foundry and AWS Bedrock as interchangeable model providers (proposed)
- [ADR 0006](docs/adr/0006-tool-contracts-and-versioning.md) — agent tool contracts: what is additive, what raises the version (proposed)

## Roadmap

- [x] Classification CLI and model benchmark on the Pi
- [x] Live pipeline with debouncing and SQLite event log
- [x] MQTT interface and MagicMirror module
- [x] Gesture pipeline with synthetic and replay sources, rule-based classifier, `edge/<device>/gesture`
- [ ] SEN0628 adapter on UART5, recorded swipes as test fixtures
- [x] Agent with read-only tools over the event log, running against Azure AI Foundry
- [ ] Same agent against AWS Bedrock, compared with a small evaluation
- [ ] systemd service with journald logging and a nightly prune timer
- [ ] Additional sensors (PIR, environment) as event sources
- [ ] Object detection with bounding boxes

## Third-party material

Model weights, ImageNet labels and sample images come from
[google-coral/test_data](https://github.com/google-coral/test_data) and remain
under their original licenses. Weights are never committed.

## License

[MIT](LICENSE)
