"""Read-only tools over the event log, with versioned contracts.

Pure Python over SQLite: no SDK, no model, no network. The agent loop will
register these methods as tools; until then the tests are their only caller.

Design notes
------------
* The database is opened read-only, so a write fails in SQLite itself and does
  not depend on what the model asks for.
* Every call opens its own connection. The SDK may run tools in worker threads,
  and SQLite connections must not cross threads.
* Each tool has a contract in schemas/<tool>.json. Outputs carry "v"; adding a
  field keeps the version, removing or changing one raises it (as in
  docs/mqtt.md).
* Results are capped: every row returned is paid for in tokens.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from edge.events.store import EventStore

SCHEMA_VERSION = 1
SCHEMA_DIR = Path(__file__).with_name("schemas")
TOOL_NAMES = ("query_events", "summarise_events", "models_used",
              "pipeline_status")

MAX_EVENTS = 100
MAX_LABELS = 50


class ToolInputError(ValueError):
    """An argument breaks the contract. The message is written for the model."""


def load_schema(tool: str) -> dict[str, Any]:
    """Return the contract of one tool: name, version, input, output."""
    if tool not in TOOL_NAMES:
        raise KeyError(tool)
    return json.loads((SCHEMA_DIR / f"{tool}.json").read_text("utf-8"))


def _parse(name: str, text: str) -> datetime:
    try:
        moment = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        raise ToolInputError(f"{name} is not an ISO-8601 time: {text!r}") from None
    if moment.tzinfo is None:
        # Guessing UTC would silently shift every answer by an hour or two.
        raise ToolInputError(f"{name} needs an offset, e.g. {text}+00:00")
    return moment.astimezone(UTC)


def _parse_range(since: str, until: str) -> tuple[datetime, datetime]:
    start, end = _parse("since", since), _parse("until", until)
    if start >= end:
        raise ToolInputError("since must be before until")
    return start, end


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="milliseconds")


class EventTools:
    """The agent's view of one event log."""

    def __init__(self, db: Path | str = "events.db"):
        self.db = Path(db)

    @contextmanager
    def _store(self) -> Iterator[EventStore]:
        if not self.db.is_file():
            raise FileNotFoundError(
                f"No event log at {self.db}. Has the pipeline run yet?")
        store = EventStore(self.db, read_only=True)
        try:
            yield store
        finally:
            store.close()

    def query_events(self, since: str, until: str, label: str | None = None,
                     limit: int = 20) -> dict[str, Any]:
        """List single events in [since, until), newest first."""
        start, end = _parse_range(since, until)
        if not 1 <= limit <= MAX_EVENTS:
            raise ToolInputError(f"limit must be between 1 and {MAX_EVENTS}")

        with self._store() as store:
            # One extra row tells whether something was cut off.
            events = store.query(since=start, until=end, label=label,
                                 limit=limit + 1)
        shown = events[:limit]
        return {
            "v": SCHEMA_VERSION,
            "since": _iso(start),
            "until": _iso(end),
            "label": label,
            "count": len(shown),
            "truncated": len(events) > limit,
            # `note` is left out on purpose: free text does not belong in a
            # prompt.
            "events": [{"id": event.id, "ts": _iso(event.ts),
                        "label": event.label, "score": round(event.score, 3),
                        "source": event.source, "duration_ms": event.duration_ms,
                        "model": event.model} for event in shown],
        }

    def summarise_events(self, since: str, until: str) -> dict[str, Any]:
        """Count events per label in [since, until), most frequent first."""
        start, end = _parse_range(since, until)
        with self._store() as store:
            rows = store.summarise(since=start, until=end)
        return {
            "v": SCHEMA_VERSION,
            "since": _iso(start),
            "until": _iso(end),
            "total": sum(row["n"] for row in rows),
            "truncated": len(rows) > MAX_LABELS,
            "labels": [{"label": row["label"], "count": row["n"],
                        "avg_score": round(row["avg_score"], 3),
                        "first_seen": row["first_seen"],
                        "last_seen": row["last_seen"]}
                       for row in rows[:MAX_LABELS]],
        }

    def models_used(self, since: str) -> dict[str, Any]:
        """List the model weights behind the events since a point in time."""
        start = _parse("since", since)
        with self._store() as store:
            rows = store.models_used(since=start)
        return {
            "v": SCHEMA_VERSION,
            "since": _iso(start),
            "models": [{"model": row["model"], "count": row["n"],
                        "first_seen": row["first_seen"],
                        "last_seen": row["last_seen"]} for row in rows],
        }

    def pipeline_status(self) -> dict[str, Any]:
        """Report the current time and the time of the last event."""
        with self._store() as store:
            latest = store.query(limit=1)
        now = datetime.now(UTC)
        last = latest[0].ts if latest else None
        return {
            "v": SCHEMA_VERSION,
            "now": _iso(now),
            "last_event_ts": _iso(last) if last else None,
            "seconds_since_last_event":
                max(0.0, round((now - last).total_seconds(), 1)) if last else None,
            # Honest answer: a quiet camera and a stopped pipeline look alike
            # in the log. The retained MQTT status could fill this in later.
            "running": None,
            "basis": "last_event_time",
        }
