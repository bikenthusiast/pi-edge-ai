# ADR 0001 — LiteRT (`ai-edge-litert`) instead of `tflite-runtime`

**Status:** accepted · **Date:** 2026-08

## Context
The inference layer for the vision pipeline on the Pi 4 B had to be chosen.
The system runs Raspberry Pi OS Trixie with Python 3.13.5 (aarch64).

## Decision
`ai-edge-litert` as the interpreter package.

## Rationale
- `tflite-runtime` is no longer maintained; its last wheels do not cover Python 3.13.
- `ai-edge-litert` ships aarch64 wheels for 3.10–3.14 → the system Python works,
  no `uv` detour as with MediaPipe.
- The XNNPACK delegate is enabled by default and optimised for ARM.

## Consequences
- The import is `from ai_edge_litert.interpreter import Interpreter`.
- 32-bit images (armv7l) are ruled out — there are no wheels.
- Tutorials from 2024/25 using `tflite_runtime.interpreter` do not carry over 1:1.

## Rejected alternatives
- **ONNX Runtime:** works, but a larger dependency with no benefit for
  TFLite models that are already quantised.
- **Full TensorFlow:** too heavy on the Pi 4, unnecessary for inference only.
