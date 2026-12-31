"""Contract tests for the agent tools. No SDK, no model, no network."""

from __future__ import annotations

import copy
import inspect
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from jsonschema import Draft202012Validator, ValidationError

from edge.agent import tools as agent_tools
from edge.agent.tools import (
    MAX_EVENTS,
    MAX_LABELS,
    TOOL_NAMES,
    EventTools,
    ToolInputError,
    load_schema,
)
from edge.events.store import EventStore

T0 = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
SINCE, UNTIL = "2026-12-28T00:00:00+00:00", "2026-12-29T00:00:00+00:00"
CALLS = {
    "query_events": {"since": SINCE, "until": UNTIL, "label": None, "limit": 20},
    "summarise_events": {"since": SINCE, "until": UNTIL},
    "models_used": {"since": SINCE},
    "pipeline_status": {},
    "resolve_period": {"period": "week", "date": "today"},
    "event_rate": {"since": SINCE, "until": UNTIL, "bucket": "hour",
                   "label": None},
    "unusual_periods": {"since": SINCE, "until": UNTIL, "bucket": "hour",
                        "label": None},
}


def check(tool: str, part: str, instance) -> None:
    Draft202012Validator(load_schema(tool)[part]).validate(instance)


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "events.db"
    EventStore(path).close()
    return path


@pytest.fixture
def filled(db):
    store = EventStore(db)
    for minute, label in enumerate(["tabby", "coffee mug", "tabby"]):
        store.record(label, 0.9 - minute / 10, duration_ms=1200.0,
                     model="mobilenet_v2", note="private remark",
                     ts=T0 + timedelta(minutes=minute))
    store.record("swipe_up", 0.8, source="sen0628",
                 ts=T0 + timedelta(minutes=9))
    store.close()
    return db


# -- contracts ------------------------------------------------------------- #

def test_every_tool_has_a_schema_and_vice_versa():
    files = {path.stem for path in agent_tools.SCHEMA_DIR.glob("*.json")}
    assert files == set(TOOL_NAMES) == set(CALLS)


@pytest.mark.parametrize("tool", TOOL_NAMES)
def test_schema_matches_the_method(tool):
    schema = load_schema(tool)
    Draft202012Validator.check_schema(schema["input"])
    Draft202012Validator.check_schema(schema["output"])
    assert schema["name"] == tool
    assert schema["output"]["properties"]["v"]["const"] == schema["version"]
    parameters = list(inspect.signature(getattr(EventTools(), tool)).parameters)
    assert list(schema["input"]["properties"]) == parameters


@pytest.mark.parametrize("fixture", ["db", "filled"])
@pytest.mark.parametrize("tool", TOOL_NAMES)
def test_output_follows_the_contract(request, fixture, tool):
    arguments = CALLS[tool]
    check(tool, "input", arguments)
    tools = EventTools(request.getfixturevalue(fixture))
    check(tool, "output", getattr(tools, tool)(**arguments))


@pytest.mark.parametrize("tool", TOOL_NAMES)
def test_consumer_accepts_added_fields_but_not_removed_ones(filled, tool):
    result = getattr(EventTools(filled), tool)(**CALLS[tool])
    newer = copy.deepcopy(result) | {"added_later": True}
    check(tool, "output", newer)

    for key in result:
        broken = {k: v for k, v in result.items() if k != key}
        with pytest.raises(ValidationError):
            check(tool, "output", broken)


def test_limit_in_the_schema_is_the_limit_in_the_code():
    limit = load_schema("query_events")["input"]["properties"]["limit"]
    assert limit["maximum"] == MAX_EVENTS


# -- read-only ------------------------------------------------------------- #

def test_writing_fails_in_sqlite(filled):
    store = EventStore(filled, read_only=True)
    for write in (lambda: store.record("cat", 0.9), store.prune,
                  lambda: store.conn.execute("DROP TABLE events")):
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            write()
    store.close()
    assert EventTools(filled).summarise_events(SINCE, UNTIL)["total"] == 4


def test_missing_log_is_reported_and_not_created(tmp_path):
    path = tmp_path / "events.db"
    with pytest.raises(FileNotFoundError, match="pipeline"):
        EventTools(path).pipeline_status()
    assert not path.exists()


def test_reads_while_the_pipeline_writes(filled):
    writer = EventStore(filled)
    writer.record("tabby", 0.7, ts=T0 + timedelta(minutes=20))
    assert EventTools(filled).summarise_events(SINCE, UNTIL)["total"] == 5
    writer.record("tabby", 0.7, ts=T0 + timedelta(minutes=21))
    writer.close()


def test_works_from_another_thread(filled):
    tools, results = EventTools(filled), []
    thread = threading.Thread(
        target=lambda: results.append(tools.models_used(SINCE)))
    thread.start()
    thread.join()
    assert len(results) == 1


# -- behaviour ------------------------------------------------------------- #

def test_query_is_newest_first_and_says_when_it_was_cut(filled):
    result = EventTools(filled).query_events(SINCE, UNTIL, limit=2)
    assert [event["label"] for event in result["events"]] == ["swipe_up", "tabby"]
    assert (result["count"], result["truncated"]) == (2, True)
    assert not EventTools(filled).query_events(SINCE, UNTIL, limit=4)["truncated"]


def test_query_can_start_with_the_oldest(filled):
    tools = EventTools(filled)
    result = tools.query_events(SINCE, UNTIL, limit=2, order="oldest")
    assert [event["label"] for event in result["events"]] == ["tabby", "coffee mug"]
    assert (result["order"], result["truncated"]) == ("oldest", True)
    check("query_events", "output", result)
    assert tools.query_events(SINCE, UNTIL, order=None)["order"] == "newest"
    with pytest.raises(ToolInputError, match="order must be one of"):
        tools.query_events(SINCE, UNTIL, order="random")


def test_gestures_are_not_a_model(filled):
    result = EventTools(filled).models_used(SINCE)
    assert [model["model"] for model in result["models"]] == ["mobilenet_v2"]
    assert result["events_without_model"] == 1


def test_query_filters_by_label(filled):
    result = EventTools(filled).query_events(SINCE, UNTIL, label="tabby")
    assert {event["label"] for event in result["events"]} == {"tabby"}
    assert result["count"] == 2


@pytest.mark.parametrize("tool", ["query_events", "event_rate", "unusual_periods"])
def test_guessed_label_is_not_reported_as_a_quiet_one(filled, tool):
    def call(label, until=UNTIL):
        return getattr(EventTools(filled), tool)(SINCE, until, label=label)

    guessed = call("wisch_nach_oben")
    check(tool, "output", guessed)
    assert guessed["label_never_recorded"]
    assert set(guessed["known_labels"]) == {"tabby", "coffee mug", "swipe_up"}
    # A label that exists, but not in this range, is a real zero.
    assert "label_never_recorded" not in call("tabby", "2026-12-28T00:30:00+00:00")
    assert "label_never_recorded" not in call(None)


def test_free_text_notes_stay_out(filled):
    assert "private remark" not in str(EventTools(filled).query_events(SINCE, UNTIL))


def test_range_is_half_open_and_offsets_are_converted(filled):
    tools = EventTools(filled)
    # 10:00 in Berlin is 09:00 UTC, the time of the first event.
    result = tools.query_events("2026-12-28T10:00:00+01:00",
                                "2026-12-28T10:01:00+01:00")
    assert [event["ts"] for event in result["events"]] == [
        "2026-12-28T09:00:00.000+00:00"]
    assert result["since"] == "2026-12-28T09:00:00.000+00:00"
    with_z = tools.query_events("2026-12-28T09:00:00Z", "2026-12-28T09:01:00Z")
    assert with_z == result


def test_range_without_hits(filled):
    result = EventTools(filled).summarise_events("2020-01-01T00:00:00+00:00",
                                                 "2020-01-02T00:00:00+00:00")
    assert (result["total"], result["labels"]) == (0, [])


def test_summary_total_includes_labels_that_were_cut(db):
    store = EventStore(db)
    for number in range(MAX_LABELS + 3):
        store.record(f"label {number}", 0.9, ts=T0)
    store.close()
    result = EventTools(db).summarise_events(SINCE, UNTIL)
    assert len(result["labels"]) == MAX_LABELS
    assert (result["total"], result["truncated"]) == (MAX_LABELS + 3, True)


@pytest.mark.parametrize(("arguments", "message"), [
    ({"since": "2026-12-28T00:00:00", "until": UNTIL}, "offset"),
    ({"since": "this morning", "until": UNTIL}, "ISO-8601"),
    ({"since": UNTIL, "until": SINCE}, "before"),
    ({"since": SINCE, "until": SINCE}, "before"),
    ({"since": SINCE, "until": UNTIL, "limit": 0}, "between 1 and 100"),
    ({"since": SINCE, "until": UNTIL, "limit": 101}, "between 1 and 100"),
])
def test_bad_input_is_explained(filled, arguments, message):
    with pytest.raises(ToolInputError, match=message):
        EventTools(filled).query_events(**arguments)


def test_status_never_claims_to_know_whether_the_pipeline_runs(db):
    empty = EventTools(db).pipeline_status()
    assert empty["last_event_ts"] is None
    store = EventStore(db)
    store.record("tabby", 0.9, ts=datetime.now(UTC) - timedelta(minutes=5))
    store.close()
    status = EventTools(db).pipeline_status()
    assert 299 <= status["seconds_since_last_event"] <= 330
    assert empty["running"] is None and status["running"] is None


# -- time series ----------------------------------------------------------- #

DAY = timedelta(days=1)
MIDNIGHT = datetime(2026, 12, 21, tzinfo=UTC)


def series(path, counts, *, start=MIDNIGHT, width=timedelta(hours=1)):
    """A log with the given number of events per bucket."""
    store = EventStore(path)
    store.conn.execute("BEGIN")
    for i, count in enumerate(counts):
        for n in range(count):
            store.record("tabby", 0.9, ts=start + i * width + n * width / 100)
    store.conn.execute("COMMIT")
    store.close()
    return EventTools(path, clock=lambda: MIDNIGHT + 30 * DAY)


def span(days, start=MIDNIGHT):
    return start.isoformat(), (start + days * DAY).isoformat()


def test_rate_fills_gaps_and_adds_up(filled):
    tools = EventTools(filled, clock=lambda: T0 + DAY)
    rate = tools.event_rate("2026-12-28T08:00:00Z", "2026-12-28T11:00:00Z")
    assert [entry["count"] for entry in rate["buckets"]] == [0, 4, 0]
    assert rate["total"] == 4
    assert not any(entry["partial"] for entry in rate["buckets"])
    only = tools.event_rate("2026-12-28T08:00:00Z", "2026-12-28T11:00:00Z",
                            label="tabby")
    assert only["total"] == 2


def test_event_on_a_boundary_is_in_the_later_bucket(db):
    store = EventStore(db)
    for ms in (0, 899_999, 900_000):
        store.record("tabby", 0.9, ts=T0 + timedelta(milliseconds=ms))
    store.close()
    tools = EventTools(db, clock=lambda: T0 + DAY)
    rate = tools.event_rate("2026-12-28T09:00:00Z", "2026-12-28T09:30:00Z", "15min")
    assert [entry["count"] for entry in rate["buckets"]] == [2, 1]


def test_buckets_start_at_since_so_local_days_work(db):
    store = EventStore(db)
    store.record("tabby", 0.9, ts=datetime(2026, 12, 27, 23, 30, tzinfo=UTC))
    store.close()
    # 23:30 UTC on the 27th is 00:30 on the 28th in Berlin.
    rate = EventTools(db, clock=lambda: T0 + 9 * DAY).event_rate(
        "2026-12-27T00:00:00+01:00", "2026-12-29T00:00:00+01:00", "day")
    assert [entry["count"] for entry in rate["buckets"]] == [0, 1]


def test_running_bucket_is_partial_and_the_future_is_missing(filled):
    tools = EventTools(filled, clock=lambda: T0 + timedelta(minutes=30))
    rate = tools.event_rate("2026-12-28T08:00:00Z", "2026-12-28T20:00:00Z")
    assert [entry["partial"] for entry in rate["buckets"]] == [False, True]
    assert tools.event_rate("2027-01-01T00:00:00Z",
                            "2027-01-02T00:00:00Z")["buckets"] == []


def test_too_many_buckets_and_unknown_width_are_explained(filled):
    tools = EventTools(filled)
    week = span(7)
    assert len(tools.event_rate(*week)["buckets"]) == agent_tools.MAX_BUCKETS
    with pytest.raises(ToolInputError, match="larger bucket"):
        tools.event_rate(*week, "15min")
    with pytest.raises(ToolInputError, match="15min, hour, day"):
        tools.unusual_periods(*week, "minute")


@pytest.mark.parametrize("tool", ["event_rate", "unusual_periods"])
def test_bucket_names_in_schema_and_code_agree(tool):
    bucket = load_schema(tool)["input"]["properties"]["bucket"]
    assert bucket["enum"] == list(agent_tools.BUCKETS)


def test_daily_rhythm_is_normal_but_a_burst_is_not(db):
    day = [0] * 6 + [4] * 16 + [0] * 2
    week = day * 7
    week[3 * 24 + 2] = 12                       # 12 events in the middle of a night
    result = series(db, week).unusual_periods(*span(7))
    assert result["baseline"] == "same_time_of_day"
    assert [(p["start"][:16], p["end"][:16], p["direction"], p["usual"])
            for p in result["periods"]] == [
        ("2026-12-24T02:00", "2026-12-24T03:00", "high", 0)]


def test_an_outage_shows_up_as_low(db):
    week = [20] * 24 * 7
    week[100] = 0
    periods = series(db, week).unusual_periods(*span(7))["periods"]
    assert [(p["count"], p["direction"]) for p in periods] == [(0, "low")]


def test_empty_day_is_found_even_if_no_hour_stands_out(db):
    day = [0] * 8 + [2] * 12 + [0] * 4
    week = day * 4 + [0] * 24 + day * 2
    tools = series(db, week)
    result = tools.unusual_periods(*span(7))
    assert result["periods"] == []
    assert [(d["start"][:10], d["count"], d["usual"]) for d in result["quiet_days"]] == [
        ("2026-12-25", 0, 24)]
    check("unusual_periods", "output", result)
    assert tools.unusual_periods(*span(4))["quiet_days"] is None


def test_one_or_two_extra_events_are_not_unusual(db):
    result = series(db, [0, 1, 0, 2, 0, 3, 0, 1, 0, 0]).unusual_periods(*span(0.5))
    assert result["periods"] == []


def test_too_little_data_is_said_openly(db):
    result = series(db, [1, 30, 1]).unusual_periods(
        MIDNIGHT.isoformat(), (MIDNIGHT + timedelta(hours=3)).isoformat())
    assert (result["enough_data"], result["compared"]) == (False, 3)
    assert result["periods"] == []


def test_time_before_the_first_event_does_not_count(db):
    tools = series(db, [20] * 10, start=MIDNIGHT + 5 * DAY, width=DAY)
    result = tools.unusual_periods(*span(15), "day")
    assert result["compared"] == 10
    assert result["periods"] == []


def test_demo_log_is_marked_and_contains_a_findable_burst(tmp_path):
    from edge.events import demo

    now = datetime(2026, 12, 28, 12, 20, tzinfo=UTC)
    path = tmp_path / "demo.db"
    store = EventStore(path)
    demo.fill(store, now)
    assert {event.source for event in store.query(limit=10_000)} == {"demo"}
    store.close()
    tools = EventTools(path, clock=lambda: now)
    result = tools.unusual_periods("2026-12-21T12:00:00Z", "2026-12-28T12:00:00Z")
    assert [period["start"] for period in result["periods"]] == [
        "2026-12-27T06:00:00.000+00:00"]
    assert demo.main([str(path)]) == 1


# -- periods --------------------------------------------------------------- #

BERLIN = ZoneInfo("Europe/Berlin")


def periods(*moment):
    now = datetime(*moment, tzinfo=BERLIN)
    tools = EventTools(clock=lambda: now.astimezone(UTC), timezone=BERLIN)

    def limits(period, date="today"):
        result = tools.resolve_period(period, date)
        return result["since"][:16] + result["since"][-6:], result["until"][:16]
    return tools, limits


def test_times_come_back_in_the_configured_zone(filled):
    tools = EventTools(filled, timezone=BERLIN)
    event = tools.query_events(SINCE, UNTIL)["events"][-1]
    assert event["ts"] == "2026-12-28T10:00:00.000+01:00"
    assert tools.summarise_events(SINCE, UNTIL)["labels"][0]["first_seen"].endswith(
        "+01:00")


def test_calendar_periods():
    _, limits = periods(2026, 12, 29, 11, 7)                       # a Tuesday
    assert limits("day") == ("2026-12-29T00:00+01:00", "2026-12-29T11:07")
    assert limits("morning") == ("2026-12-29T06:00+01:00", "2026-12-29T11:07")
    assert limits("day", "yesterday") == (
        "2026-12-28T00:00+01:00", "2026-12-29T00:00")
    assert limits("evening", "2026-12-24") == (
        "2026-12-24T18:00+01:00", "2026-12-24T22:00")
    assert limits("night") == ("2026-12-28T22:00+01:00", "2026-12-29T06:00")
    assert limits("week") == ("2026-12-28T00:00+01:00", "2026-12-29T11:07")
    assert limits("previous_week") == (
        "2026-12-21T00:00+01:00", "2026-12-28T00:00")


def test_last_days_start_at_midnight_and_fit_into_the_limit(filled):
    tools, limits = periods(2026, 12, 29, 11, 7)
    assert limits("last_hour") == ("2026-12-29T10:07+01:00", "2026-12-29T11:07")
    assert limits("last_24_hours")[0] == "2026-12-28T12:00+01:00"
    assert limits("last_7_days") == ("2026-12-23T00:00+01:00", "2026-12-29T11:07")
    assert limits("last_30_days")[0] == "2026-11-30T00:00+01:00"
    week = tools.resolve_period("last_7_days")
    tools.db = filled
    rate = tools.event_rate(week["since"], week["until"])
    assert len(rate["buckets"]) == 6 * 24 + 12


def test_model_start_does_not_depend_on_the_range(db):
    store = EventStore(db)
    for day in (0, 5):
        store.record("tabby", 0.9, model="m", ts=MIDNIGHT + day * DAY)
    store.close()
    model = EventTools(db).models_used((MIDNIGHT + 4 * DAY).isoformat())["models"][0]
    assert model["in_use_since"].startswith("2026-12-21")
    assert model["first_seen"].startswith("2026-12-26")


def test_days_with_a_clock_change():
    _, limits = periods(2027, 3, 29, 12, 0)
    assert limits("day", "2027-03-28") == (
        "2027-03-28T00:00+01:00", "2027-03-29T00:00")
    assert limits("day", "2027-03-29")[0] == "2027-03-29T00:00+02:00"


def test_period_in_the_future_is_marked():
    tools, _ = periods(2026, 12, 29, 11, 7)
    evening = tools.resolve_period("evening")
    assert evening["not_started"] and evening["until"] > evening["since"]
    assert not tools.resolve_period("day")["not_started"]


def test_weekday_is_the_latest_one_before_today():
    _, limits = periods(2026, 12, 16, 14, 30)                # a Wednesday
    assert limits("day", "sunday") == ("2026-12-13T00:00+01:00", "2026-12-14T00:00")
    assert limits("day", "tuesday")[0].startswith("2026-12-15")
    assert limits("day", "wednesday")[0].startswith("2026-12-09")
    assert limits("morning", "thursday")[0] == "2026-12-10T06:00+01:00"
    text = load_schema("resolve_period")["input"]["properties"]["date"]["description"]
    assert agent_tools.WEEKDAYS[0] in text and agent_tools.WEEKDAYS[-1] in text


def test_bad_periods_are_explained():
    tools, _ = periods(2026, 12, 29, 11, 7)
    with pytest.raises(ToolInputError, match="previous_week"):
        tools.resolve_period("brunch")
    with pytest.raises(ToolInputError, match="YYYY-MM-DD"):
        tools.resolve_period("day", "last Tuesday")


def test_period_names_in_schema_and_code_agree():
    period = load_schema("resolve_period")["input"]["properties"]["period"]
    assert period["enum"] == list(agent_tools.PERIODS)
