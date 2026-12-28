"""Contract tests for the agent tools. No SDK, no model, no network."""

from __future__ import annotations

import copy
import inspect
import sqlite3
import threading
from datetime import UTC, datetime, timedelta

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
    assert (schema["name"], schema["version"]) == (tool, agent_tools.SCHEMA_VERSION)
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
def test_v1_consumer_accepts_added_fields_but_not_removed_ones(filled, tool):
    result = getattr(EventTools(filled), tool)(**CALLS[tool])
    newer = copy.deepcopy(result) | {"added_in_v1_1": True}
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


def test_query_filters_by_label(filled):
    result = EventTools(filled).query_events(SINCE, UNTIL, label="tabby")
    assert {event["label"] for event in result["events"]} == {"tabby"}
    assert result["count"] == 2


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
