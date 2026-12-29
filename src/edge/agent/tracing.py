"""One JSON line per agent run, kept on the Pi.

The SDK reports what it does as spans. `RunRecorder` collects the model and tool
calls of one run; `append_line` writes them. The SDK's own exporter, which would
upload to OpenAI, is replaced by it. `set_tracing_disabled` would not do: it
silences every processor, this one included.

The imports from the SDK are lazy, see edge.agent.provider.
"""

from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

COMMIT_FILE = Path(__file__).parents[1] / "COMMIT"


def deployed_commit() -> str | None:
    """The commit written by scripts/deploy.sh, None if not deployed that way."""
    try:
        return COMMIT_FILE.read_text("utf-8").strip() or None
    except FileNotFoundError:
        return None


def append_line(path: Path, record: dict[str, Any]) -> None:
    """Append one record. Only the owner may read it: it tells who was home."""
    line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
    descriptor = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as file:
        file.write(line)


def _milliseconds(span) -> float | None:
    if not (span.started_at and span.ended_at):
        return None
    duration = (datetime.fromisoformat(span.ended_at)
                - datetime.fromisoformat(span.started_at))
    return round(duration.total_seconds() * 1000, 1)


def _json(text: Any) -> Any:
    """Tool input and output as objects instead of JSON inside JSON."""
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None if text is None else str(text)


def make_recorder():
    """Return a tracing processor that collects steps in `.steps`."""
    from agents.tracing import FunctionSpanData, GenerationSpanData, TracingProcessor

    class RunRecorder(TracingProcessor):
        def __init__(self) -> None:
            self.steps: list[dict[str, Any]] = []
            self._requests = 0

        def count_request(self) -> None:
            self._requests += 1

        def on_trace_start(self, trace) -> None:
            pass

        def on_trace_end(self, trace) -> None:
            pass

        def on_span_start(self, span) -> None:
            pass

        def on_span_end(self, span) -> None:
            data = span.span_data
            if isinstance(data, GenerationSpanData):
                usage = data.usage or {}
                step = {"type": "model", "model": data.model,
                        "input_tokens": usage.get("input_tokens"),
                        "output_tokens": usage.get("output_tokens"),
                        "requests": self._requests}     # more than 1 = repeated
                self._requests = 0
            elif isinstance(data, FunctionSpanData):
                step = {"type": "tool", "name": data.name,
                        "arguments": _json(data.input),
                        "result": _json(data.output)}
            else:
                return
            step["ms"] = _milliseconds(span)
            if span.error:
                step["error"] = str(span.error.get("message"))
            self.steps.append(step)

        def shutdown(self) -> None:
            pass

        def force_flush(self) -> None:
            pass

    return RunRecorder()
