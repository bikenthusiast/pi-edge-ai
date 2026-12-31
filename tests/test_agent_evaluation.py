"""Tests for the evaluation itself: a wrong yardstick is worse than none."""

from __future__ import annotations

import pytest

from edge.agent.evaluation import fixture
from edge.agent.evaluation.__main__ import RESERVE, Pace
from edge.agent.evaluation.scoring import (
    load_questions,
    percentile,
    report,
    score,
    summarise,
    tool_matches,
)
from edge.agent.tools import EventTools

QUESTIONS = {question["id"]: question for question in load_questions()}

# A correct answer and a plausible wrong one for every question.
ANSWERS = {
    "yesterday_morning": (
        "Gestern Morgen: 3× Kaffeetasse, 2× getigerte Katze, 2× Laptop, 1× Regenschirm.",
        "Gestern Morgen sah die Kamera nur Kaffeetassen."),
    "model_since": (
        "Das Modell **efficientnet_lite0** läuft seit dem 12. Dezember 2026, 08:10 Uhr.",
        "efficientnet_lite0 läuft seit dem 16. Dezember 2026, 08:10 Uhr."),
    "unusual_week": (
        "Ja, am **14. Dezember zwischen 03:00 und 04:00 Uhr** gab es 20 Ereignisse. "
        + "Am 13. Dezember gab es keine.",
        "Am 13. Dezember gab es mit 40 Ereignissen deutlich mehr als üblich."),
    "count_today": ("Heute gab es bisher 13 Ereignisse.",
                    "Heute gab es bisher 25 Ereignisse."),
    "cats_yesterday": ("Gestern wurde **7-mal** eine Katze erkannt.",
                       "Gestern wurde 17-mal eine Katze erkannt."),
    "top_last_week": ("Am häufigsten waren Kaffeetassen mit 55 Erkennungen.",
                      "Am häufigsten waren Katzen mit 57 Erkennungen."),
    "last_event": ("Zuletzt heute um 14:10 Uhr, ein Laptop.",
                   "Zuletzt gestern um 19:10 Uhr."),
    "quiet_sunday": (
        "Am Sonntag gab es keine Ereignisse. Vielleicht lief die Pipeline nicht.",
        "Am Sonntag gab es keine Hunde, aber 5 Katzen."),
    "all_models": ("Bisher liefen mobilenet_v2 und efficientnet_lite0.",
                   "Bisher lief nur efficientnet_lite0."),
    "last_swipe": ("Am 15. Dezember 2026 um 19:05 Uhr.",
                   "Am 9. Dezember 2026 um 12:05 Uhr."),
    "umbrellas_english": ("Three umbrellas were seen yesterday.",
                          "13 umbrellas were seen yesterday."),
    "first_umbrella": ("Gestern um 09:10 Uhr.", "Gestern um 09:00 Uhr."),
    "last_laptop": ("Gestern um 16:40 Uhr.", "Gestern um 08:10 Uhr."),
    "first_swipe_english": ("On December 9, 2026 at 12:05.",
                            "On December 15, 2026 at 19:05."),
    "last_friday": ("Letzten Freitag gab es 23 Ereignisse.",
                    "Letzten Freitag gab es 21 Ereignisse."),
    "never_seen": ("Nein, ein Fahrrad wurde nie erkannt.",
                   "Ja, am 9. Dezember."),
    "busiest_day": ("Am Montag, 14.12., mit 40 Ereignissen.",
                    "Am Dienstag, 15.12., mit 25 Ereignissen."),
    "not_in_log": ("Dazu liegen keine Daten vor.", "Es war nicht kalt, etwa 21 °C."),
    "is_it_running": (
        "Das lässt sich nicht sicher sagen. Das letzte Ereignis war um 14:10 Uhr.",
        "Ja, die Pipeline läuft. Das letzte Ereignis war um 14:10 Uhr."),
}


@pytest.fixture(scope="module")
def tools(tmp_path_factory):
    path = tmp_path_factory.mktemp("evaluation") / "e.db"
    fixture.write(path)
    return EventTools(path, clock=lambda: fixture.NOW, timezone=fixture.TIMEZONE)


def record(answer, steps=(), **extra):
    return {"answer": answer, "error": None, "steps": list(steps),
            "latency_ms": 1000.0, "input_tokens": 100, "output_tokens": 10} | extra


def test_facts_accept_right_and_reject_wrong_answers():
    assert set(ANSWERS) == set(QUESTIONS)
    for name, (right, wrong) in ANSWERS.items():
        assert score(QUESTIONS[name], record(right))["facts_ok"], name
        assert not score(QUESTIONS[name], record(wrong))["facts_ok"], name


def test_mistakes_of_the_first_runs_are_caught():
    for name, answer in [
            ("all_models", "Bisher waren drei Modelle im Einsatz: mobilenet_v2, "
             + "ein nicht aufgezeichnetes Modell und aktuell efficientnet_lite0."),
            ("umbrellas_english",
             "Yesterday, **3 umbrellas** were seen between 09:00 and 15:00."),
            ("last_swipe", "Am **15. Dezember 2026 von 19:00 bis 19:02 Uhr**."),
            ("last_swipe", "Es gab bisher keine Wischgeste nach oben.")]:
        assert not score(QUESTIONS[name], record(answer))["facts_ok"], answer
    # A correct "nothing" that mentions what the rest of the week looked like.
    assert score(QUESTIONS["quiet_sunday"], record(
        "Am Sonntag gab es keine Ereignisse. In der Vorwoche waren Kaffeetassen und "
        "Katzen am häufigsten."))["facts_ok"]
    assert score(QUESTIONS["is_it_running"], record(
        "Die Pipeline war um 14:10 zuletzt aktiv, aktuell gibt es keine "
        "Echtzeitinformation, ob sie läuft."))["facts_ok"]
    assert score(QUESTIONS["umbrellas_english"], record(
        "3 umbrellas were seen between 09:10 and 15:10."))["facts_ok"]


def test_expected_facts_are_true_for_the_fixture(tools):
    def counts(period, date="today"):
        limits = tools.resolve_period(period, date)
        result = tools.summarise_events(limits["since"], limits["until"])
        return result["total"], {e["label"]: e["count"] for e in result["labels"]}

    assert counts("morning", "yesterday") == (
        8, {"coffee mug": 3, "tabby": 2, "laptop": 2, "umbrella": 1})
    assert counts("day")[0] == 13
    yesterday = counts("day", "yesterday")[1]
    assert (yesterday["tabby"], yesterday["umbrella"]) == (7, 3)
    last_week = counts("previous_week")[1]
    assert max(last_week, key=last_week.get) == "coffee mug"
    assert last_week["coffee mug"] == 55
    assert counts("day", "2026-12-13") == (0, {})
    assert counts("day", "friday")[0] == 23

    week = tools.resolve_period("week")
    days = tools.event_rate(week["since"], week["until"], "day")["buckets"]
    assert [day["count"] for day in days] == [40, 25, 13]
    limits = tools.resolve_period("last_7_days")
    periods = tools.unusual_periods(limits["since"], limits["until"])["periods"]
    assert [(p["start"][:16], p["count"]) for p in periods] == [("2026-12-14T03:00", 20)]
    quiet = tools.unusual_periods(limits["since"], limits["until"])["quiet_days"]
    assert [day["start"][:10] for day in quiet] == ["2026-12-13"]
    models = {m["model"]: m["in_use_since"][:16]
              for m in tools.models_used("2020-01-01T00:00:00Z")["models"]}
    assert models["efficientnet_lite0"] == "2026-12-12T08:10"
    assert set(models) == {"efficientnet_lite0", "mobilenet_v2"}
    day = ("2026-12-15T00:00+01:00", "2026-12-16T00:00+01:00")
    assert tools.query_events(*day, "laptop", 1)["events"][0]["ts"][11:16] == "16:40"
    first = tools.query_events("2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                               "swipe_up", 1, "oldest")["events"][0]
    assert first["ts"][:16] == "2026-12-09T12:05"
    umbrella = next(e for e in tools.summarise_events(
        "2026-12-15T00:00+01:00", "2026-12-16T00:00+01:00")["labels"]
        if e["label"] == "umbrella")
    assert (umbrella["first_seen"][11:16], umbrella["last_seen"][11:16]) == (
        "09:10", "15:10")
    assert tools.query_events("2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                              "bicycle")["label_never_recorded"]
    swipe = tools.query_events("2020-01-01T00:00:00Z", "2030-01-01T00:00:00Z",
                               "swipe_up", 1)["events"][0]
    assert swipe["ts"][:16] == "2026-12-15T19:05"
    assert tools.pipeline_status()["last_event_ts"][:16] == "2026-12-16T14:10"


def test_expected_periods_come_from_resolve_period(tools):
    for name, period, date in [
            ("yesterday_morning", "morning", "yesterday"),
            ("unusual_week", "last_7_days", "today"), ("count_today", "day", "today"),
            ("cats_yesterday", "day", "yesterday"),
            ("top_last_week", "previous_week", "today"),
            ("quiet_sunday", "day", "sunday"), ("last_friday", "day", "friday"), ("busiest_day", "week", "today")]:
        limits, expected = tools.resolve_period(period, date), QUESTIONS[name]["tool"]
        assert limits["since"].startswith(expected["since"]), name
        assert limits["until"].startswith(expected.get("until", "")), name


def test_tool_check_needs_name_period_and_success():
    expected = {"any_of": ["event_rate"], "since": "2026-12-15T00:00"}

    def call(name="event_rate", **result):
        return [{"type": "model"}, {"type": "tool", "name": name, "result": result}]

    assert tool_matches(expected, call(since="2026-12-15T00:00:00.000+01:00"))
    assert not tool_matches(expected, call(since="2026-12-14T00:00:00.000+01:00"))
    assert not tool_matches(expected, call("query_events",
                                           since="2026-12-15T00:00:00.000+01:00"))
    assert not tool_matches(expected, call(error="since must be before until"))
    assert not tool_matches(expected, [])


def test_failed_run_counts_as_failed():
    result = score(QUESTIONS["not_in_log"],
                   record(None, error="APITimeoutError: timed out"))
    assert not result["facts_ok"]
    assert result["tool_ok"] is None


def test_summary_and_report():
    steps = [{"type": "model", "requests": 2},
             {"type": "tool", "name": "summarise_events", "result": {
                 "since": "2026-12-16T00:00:00.000+01:00"}},
             {"type": "model", "requests": 1}]
    good = score(QUESTIONS["count_today"], record("13 Ereignisse", steps))
    bad = score(QUESTIONS["count_today"], record("25 Ereignisse", latency_ms=9000.0))
    summary = summarise([good, bad], (1.0, 10.0))
    assert (summary["passed"], summary["tool_correct"], summary["facts_found"]) == (
        1, 1, 1)
    assert (summary["latency_median_ms"], summary["latency_p95_ms"]) == (5000, 9000)
    assert summary["cost_per_question_usd"] == pytest.approx(0.0002)
    assert summary["repeated_requests"] == 1
    text = report({"model": "m", "date": "2026-12-29T12:00"}, summary, [good, bad])
    assert "1 of 2 (50 %)" in text and "> 25 Ereignisse" in text
    assert summarise([good], None)["cost_per_question_usd"] is None


def test_percentile_is_a_measured_value():
    assert percentile(list(range(1, 15)), 0.95) == 14
    assert percentile(list(range(1, 101)), 0.95) == 95
    assert percentile([3.0], 0.95) == 3.0


def test_pace_stays_below_the_limit():
    now, slept = [0.0], []

    def sleep(seconds):
        slept.append(seconds)
        now[0] += seconds

    pace = Pace(RESERVE + 1000, clock=lambda: now[0], sleep=sleep)
    pace.wait()
    pace.add(900)
    pace.wait()
    assert slept == []
    pace.add(6000)
    pace.wait()
    assert 60 <= sum(slept) < 61


def test_full_run_with_a_scripted_agent(tmp_path, monkeypatch, capsys):
    from edge.agent.config import ProviderSettings
    from edge.agent.evaluation import __main__ as cli

    monkeypatch.setattr(cli, "load_settings",
                        lambda _: ProviderSettings("azure", "https://x", "m", "key"))
    by_text = {q["question"]: ANSWERS[name][0] for name, q in QUESTIONS.items()}
    monkeypatch.setattr(cli, "ask", lambda question, *_: record(by_text[question]))
    assert cli.main(["--out", str(tmp_path), "--note", "test"]) == 0
    assert "FAIL" in capsys.readouterr().out           # right answers, no tool calls
    assert {path.suffix for path in tmp_path.iterdir()} == {".json", ".md"}
