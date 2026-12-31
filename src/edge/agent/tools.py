"""Read-only tools over the event log, with versioned contracts.

Pure Python over SQLite: no SDK, no model, no network. edge.agent.ask registers
these methods as tools.

Design notes
------------
* The database is opened read-only, so a write fails in SQLite itself and does
  not depend on what the model asks for.
* Every call opens its own connection. The SDK may run tools in worker threads,
  and SQLite connections must not cross threads.
* Each tool has a contract in schemas/<tool>.json. Outputs carry "v"; adding a
  field keeps the version, removing or changing one raises it (ADR 0006).
* Times go out in the configured time zone, so that the model can repeat them
  as they are. Converting between zones is not a job for a language model.
* Results are capped: every row returned is paid for in tokens.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time, timedelta, tzinfo
from pathlib import Path
from statistics import median
from typing import Any

from edge.events.store import UNRECORDED, EventStore

SCHEMA_DIR = Path(__file__).with_name("schemas")
TOOL_NAMES = ("query_events", "summarise_events", "models_used",
              "pipeline_status", "event_rate", "unusual_periods",
              "resolve_period")

MAX_EVENTS = 100
ORDERS = ("newest", "oldest")
MAX_LABELS = 50
MAX_BUCKETS = 168       # one week by the hour
MAX_PERIODS = 20

BUCKETS = {"15min": timedelta(minutes=15), "hour": timedelta(hours=1),
           "day": timedelta(days=1)}

# unusual_periods needs this many values to call something normal.
MIN_COMPARED = 5

# Local wall-clock hours. A night starts on the evening before.
DAY_PARTS = {"day": (0, 24), "morning": (6, 12), "afternoon": (12, 18),
             "evening": (18, 22), "night": (-2, 6)}
ROLLING = {"last_hour": timedelta(hours=1), "last_24_hours": timedelta(days=1)}
LAST_DAYS = {"last_7_days": 7, "last_30_days": 30}         # today included
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
            "sunday")
PERIODS = (*ROLLING, *LAST_DAYS, "all", *DAY_PARTS, "week", "previous_week")
BEGINNING = datetime(2000, 1, 1, tzinfo=UTC)


class ToolInputError(ValueError):
    """An argument breaks the contract. The message is written for the model."""


def load_schema(tool: str) -> dict[str, Any]:
    """Return the contract of one tool: name, version, input, output."""
    if tool not in TOOL_NAMES:
        raise KeyError(tool)
    return json.loads((SCHEMA_DIR / f"{tool}.json").read_text("utf-8"))


VERSIONS = {tool: load_schema(tool)["version"] for tool in TOOL_NAMES}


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


class EventTools:
    """The agent's view of one event log."""

    def __init__(self, db: Path | str = "events.db", *,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC),
                 timezone: tzinfo = UTC):
        self.db = Path(db)
        self.timezone = timezone
        self._clock = clock

    def now(self) -> datetime:
        """The current time in the configured zone."""
        return self._clock().astimezone(self.timezone)

    def _iso(self, moment: datetime | str) -> str:
        """Format a time, or a time string from the log, in the local zone."""
        if isinstance(moment, str):
            moment = datetime.fromisoformat(moment)
        return moment.astimezone(self.timezone).isoformat(timespec="milliseconds")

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

    def _label_check(self, label: str | None) -> dict[str, Any]:
        """Extra fields if `label` was never recorded, otherwise nothing.

        A guessed label finds 0 events. Without this it would look like a fact.
        """
        if label is None:
            return {}
        with self._store() as store:
            if store.query(label=label, limit=1):
                return {}
            rows = store.summarise()
        return {"label_never_recorded": True,
                "known_labels": [row["label"] for row in rows[:MAX_LABELS]]}

    def query_events(self, since: str, until: str, label: str | None = None,
                     limit: int = 20, order: str | None = "newest"
                     ) -> dict[str, Any]:
        """List single events in [since, until), newest or oldest first."""
        start, end = _parse_range(since, until)
        if not 1 <= limit <= MAX_EVENTS:
            raise ToolInputError(f"limit must be between 1 and {MAX_EVENTS}")
        order = order or "newest"
        if order not in ORDERS:
            raise ToolInputError(f"order must be one of: {', '.join(ORDERS)}")

        with self._store() as store:
            # One extra row tells whether something was cut off.
            events = store.query(since=start, until=end, label=label,
                                 limit=limit + 1, oldest_first=order == "oldest")
        shown = events[:limit]
        return {
            "v": VERSIONS["query_events"],
            "since": self._iso(start),
            "until": self._iso(end),
            "label": label,
            "order": order,
            "count": len(shown),
            "truncated": len(events) > limit,
            # `note` is left out on purpose: free text does not belong in a
            # prompt.
            "events": [{"id": event.id, "ts": self._iso(event.ts),
                        "label": event.label, "score": round(event.score, 3),
                        "source": event.source, "duration_ms": event.duration_ms,
                        "model": event.model} for event in shown],
        } | self._label_check(label)

    def summarise_events(self, since: str, until: str) -> dict[str, Any]:
        """Count events per label in [since, until), most frequent first."""
        start, end = _parse_range(since, until)
        with self._store() as store:
            rows = store.summarise(since=start, until=end)
        return {
            "v": VERSIONS["summarise_events"],
            "since": self._iso(start),
            "until": self._iso(end),
            "total": sum(row["n"] for row in rows),
            "truncated": len(rows) > MAX_LABELS,
            "labels": [{"label": row["label"], "count": row["n"],
                        "avg_score": round(row["avg_score"], 3),
                        "first_seen": self._iso(row["first_seen"]),
                        "last_seen": self._iso(row["last_seen"])}
                       for row in rows[:MAX_LABELS]],
        }

    def models_used(self, since: str) -> dict[str, Any]:
        """List the model weights behind the events since a point in time."""
        start = _parse("since", since)
        with self._store() as store:
            rows = store.models_used(since=start)
            ever = {row["model"]: row["first_seen"]
                    for row in store.models_used()}
        return {
            "v": VERSIONS["models_used"],
            "since": self._iso(start),
            "models": [{"model": row["model"], "count": row["n"],
                        "in_use_since": self._iso(ever[row["model"]]),
                        "first_seen": self._iso(row["first_seen"]),
                        "last_seen": self._iso(row["last_seen"])}
                       for row in rows if row["model"] != UNRECORDED],
            "events_without_model": sum(row["n"] for row in rows
                                        if row["model"] == UNRECORDED),
        }

    def pipeline_status(self) -> dict[str, Any]:
        """Report the current time and the time of the last event."""
        with self._store() as store:
            latest = store.query(limit=1)
        now = self._clock()
        last = latest[0].ts if latest else None
        return {
            "v": VERSIONS["pipeline_status"],
            "now": self._iso(now),
            "last_event_ts": self._iso(last) if last else None,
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
            "v": VERSIONS["event_rate"],
            "since": self._iso(start),
            "until": self._iso(end),
            "bucket": bucket,
            "label": label,
            "total": sum(entry["count"] for entry in buckets),
            "buckets": [entry | {"start": self._iso(entry["start"])}
                        for entry in buckets],
        } | self._label_check(label)

    def _unusual(self, buckets: list[dict[str, Any]], bucket: str,
                 first: datetime | None) -> tuple[int, bool, list[dict[str, Any]]]:
        """Apply the rule of unusual_periods.

        Returns the number of compared buckets, whether they were compared by
        time of day, and what was found, strongest first.
        """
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
                    "start": self._iso(entry["start"]),
                    "end": self._iso(entry["start"] + width),
                    "count": entry["count"],
                    "usual": usual,
                    "direction": "high" if distance > 0 else "low"}))
        found.sort(key=lambda item: item[0], reverse=True)
        return len(usable), same_time, [period for _, period in found]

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
        * With one or two events per hour, no single empty hour is unusual, but
          a whole empty day is. So days are always checked too (`quiet_days`).
        """
        start, end = _parse_range(since, until)
        buckets = self._buckets(start, end, bucket, label)
        days = self._buckets(start, end, "day", label)
        with self._store() as store:
            first = store.first_event_ts()

        compared, same_time, found = self._unusual(buckets, bucket, first)
        days_compared, _, unusual_days = self._unusual(days, "day", first)
        return {
            "v": VERSIONS["unusual_periods"],
            "since": self._iso(start),
            "until": self._iso(end),
            "bucket": bucket,
            "label": label,
            "enough_data": compared >= MIN_COMPARED,
            "compared": compared,
            "baseline": "same_time_of_day" if same_time else "all_periods",
            "truncated": len(found) > MAX_PERIODS,
            "periods": found[:MAX_PERIODS],
            # None: too few complete days, which is not the same as "no quiet day".
            "quiet_days": [
                {key: day[key] for key in ("start", "end", "count", "usual")}
                for day in unusual_days if day["direction"] == "low"][:MAX_PERIODS]
            if days_compared >= MIN_COMPARED else None,
        } | self._label_check(label)

    def resolve_period(self, period: str, date: str = "today") -> dict[str, Any]:
        """Turn "this morning" into since and until, in the local time zone.

        Pure calendar arithmetic, the log is not opened. Periods of several
        days start at local midnight: otherwise a bucket of one day would run
        from noon to noon and be reported under the wrong date.
        """
        now = self.now()
        if period in ROLLING:
            since, until = now.astimezone(UTC) - ROLLING[period], now
            if period != "last_hour":
                since = (since.replace(minute=0, second=0, microsecond=0)
                         + timedelta(hours=1))
        elif period in LAST_DAYS:
            first = now.date() - timedelta(days=LAST_DAYS[period] - 1)
            since, until = datetime.combine(first, time(), self.timezone), now
        elif period == "all":
            since, until = BEGINNING, now
        elif period in PERIODS:
            since, until = self._calendar_period(period, self._date(date, now))
        else:
            raise ToolInputError(f"period must be one of: {', '.join(PERIODS)}")

        not_started = since >= now
        return {
            "v": VERSIONS["resolve_period"],
            "period": period,
            "timezone": str(self.timezone),
            "now": self._iso(now),
            "since": self._iso(since),
            "until": self._iso(until if not_started else min(until, now)),
            "not_started": not_started,
        }

    @staticmethod
    def _date(text: str, now: datetime) -> date:
        if text in ("today", "yesterday"):
            return now.date() - timedelta(days=text == "yesterday")
        if text in WEEKDAYS:
            # The latest one before today: 1 to 7 days ago.
            back = (now.weekday() - WEEKDAYS.index(text) - 1) % 7 + 1
            return now.date() - timedelta(days=back)
        try:
            return date.fromisoformat(text)
        except (TypeError, ValueError):
            raise ToolInputError("date must be today, yesterday, an English "
                                 "weekday such as sunday, or YYYY-MM-DD, "
                                 f"not {text!r}") from None

    def _calendar_period(self, period: str, day: date) -> tuple[datetime, datetime]:
        """Local wall-clock limits, correct on days when the clocks change."""
        def at(days: int, hour: int) -> datetime:
            days, hour = days + hour // 24, hour % 24
            return datetime.combine(day + timedelta(days=days), time(hour),
                                    self.timezone)

        if period in DAY_PARTS:
            start, end = DAY_PARTS[period]
            return at(0, start), at(0, end)
        monday = -day.weekday() - 7 * (period == "previous_week")
        return at(monday, 0), at(monday + 7, 0)
