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
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

from edge.events.store import EventStore

SCHEMA_VERSION = 1
SCHEMA_DIR = Path(__file__).with_name("schemas")
TOOL_NAMES = ("query_events", "summarise_events", "models_used",
              "pipeline_status", "event_rate", "unusual_periods")

MAX_EVENTS = 100
MAX_LABELS = 50
MAX_BUCKETS = 168       # one week by the hour
MAX_PERIODS = 20

BUCKETS = {"15min": timedelta(minutes=15), "hour": timedelta(hours=1),
           "day": timedelta(days=1)}

# unusual_periods needs this many values to call something normal.
MIN_COMPARED = 5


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

    def __init__(self, db: Path | str = "events.db", *,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC)):
        self.db = Path(db)
        self._clock = clock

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
        now = self._clock()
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

    def _buckets(self, start: datetime, end: datetime, bucket: str,
                 label: str | None) -> list[dict[str, Any]]:
        """Count per bucket from `start`, including the empty ones.

        Stops at the current time: a bucket in the future is not a quiet one.
        """
        if bucket not in BUCKETS:
            raise ToolInputError(f"bucket must be one of: {', '.join(BUCKETS)}")
        width = BUCKETS[bucket]
        number = -(-(end - start) // width)                       # rounded up
        if number > MAX_BUCKETS:
            raise ToolInputError(f"That is {number} buckets, at most "
                                 f"{MAX_BUCKETS} are allowed. Use a larger "
                                 "bucket or a shorter range")

        with self._store() as store:
            counts = store.count_by_bucket(since=start, until=end,
                                           bucket=width, label=label)
        stop = min(end, self._clock())
        return [{"start": start + i * width, "count": counts.get(i, 0),
                 "partial": start + (i + 1) * width > stop}
                for i in range(number) if start + i * width < stop]

    def event_rate(self, since: str, until: str, bucket: str = "hour",
                   label: str | None = None) -> dict[str, Any]:
        """Count events per time bucket in [since, until), oldest first."""
        start, end = _parse_range(since, until)
        buckets = self._buckets(start, end, bucket, label)
        return {
            "v": SCHEMA_VERSION,
            "since": _iso(start),
            "until": _iso(end),
            "bucket": bucket,
            "label": label,
            "total": sum(entry["count"] for entry in buckets),
            "buckets": [entry | {"start": _iso(entry["start"])}
                        for entry in buckets],
        }

    def unusual_periods(self, since: str, until: str, bucket: str = "hour",
                        label: str | None = None) -> dict[str, Any]:
        """Find buckets with clearly more or fewer events than usual.

        The rule, so that nobody has to trust a model with statistics:

        * Usual is the median. Buckets shorter than a day are compared with the
          same time on the other days, if the range has enough complete days;
          otherwise nights would always look unusually quiet.
        * Unusual is more than three spreads away. The spread is the larger of
          the robust deviation (1.4826 x MAD) and the square root of the median,
          the scatter that independent random events have anyway. It is at least
          one, so one or two extra events never count.
        * Incomplete buckets and the time before the first event in the log are
          left out.
        """
        start, end = _parse_range(since, until)
        buckets = self._buckets(start, end, bucket, label)
        with self._store() as store:
            first = store.first_event_ts()

        width = BUCKETS[bucket]
        usable = [(i, entry) for i, entry in enumerate(buckets)
                  if not entry["partial"] and first is not None
                  and entry["start"] + width > first]

        per_day = timedelta(days=1) // width
        same_time = per_day > 1 and len(usable) >= MIN_COMPARED * per_day
        groups: dict[int, list[int]] = {}
        for i, entry in usable:
            groups.setdefault(i % per_day if same_time else 0,
                              []).append(entry["count"])

        found = []
        for i, entry in usable:
            values = groups[i % per_day if same_time else 0]
            if len(values) < MIN_COMPARED:
                continue
            usual = median(values)
            deviation = 1.4826 * median(abs(value - usual) for value in values)
            distance = (entry["count"] - usual) / max(deviation, usual ** 0.5, 1.0)
            if abs(distance) > 3:
                found.append((abs(distance), {
                    "start": _iso(entry["start"]), "count": entry["count"],
                    "usual": usual,
                    "direction": "high" if distance > 0 else "low"}))

        found.sort(key=lambda item: item[0], reverse=True)
        return {
            "v": SCHEMA_VERSION,
            "since": _iso(start),
            "until": _iso(end),
            "bucket": bucket,
            "label": label,
            "enough_data": len(usable) >= MIN_COMPARED,
            "compared": len(usable),
            "baseline": "same_time_of_day" if same_time else "all_periods",
            "truncated": len(found) > MAX_PERIODS,
            "periods": [period for _, period in found[:MAX_PERIODS]],
        }
