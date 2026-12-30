"""The agent loop against a scripted stand-in for the model. No cloud."""

from __future__ import annotations

import json
import stat
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from edge.agent.config import ProviderSettings
from edge.agent.tools import TOOL_NAMES, EventTools
from edge.events.store import EventStore

pytest.importorskip("agents")

from edge.agent import ask as ask_module
from edge.agent.ask import MAX_TURNS, ask, call_tool, main, sources


class _Model(BaseHTTPRequestHandler):
    """Plays back server.script; the last entry repeats."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        server = self.server
        server.requests.append(body)
        turn = server.script[min(len(server.requests), len(server.script)) - 1]
        if isinstance(turn, int):
            status, payload = turn, {"error": {"message": f"denied for {server.key}"}}
        else:
            message = {"role": "assistant", "content": turn}
            if isinstance(turn, tuple):
                call = {"id": f"call{len(server.requests):05}", "type": "function",
                        "function": {"name": turn[0],
                                     "arguments": json.dumps(turn[1])}}
                message = {"role": "assistant", "content": None, "tool_calls": [call]}
            status, payload = 200, {
                "id": "x", "object": "chat.completion", "created": 0, "model": "m",
                "choices": [{"index": 0, "message": message, "finish_reason":
                             "tool_calls" if isinstance(turn, tuple) else "stop"}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 10,
                          "total_tokens": 110}}
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    server = HTTPServer(("127.0.0.1", 0), _Model)
    server.requests, server.script, server.key = [], [], "secret-key"
    server.settings = ProviderSettings(
        "azure", f"http://127.0.0.1:{server.server_port}/v1", "m", server.key)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def tools(tmp_path):
    path = tmp_path / "events.db"
    store = EventStore(path)
    store.record("tabby", 0.9, ts=datetime.now(UTC) - timedelta(minutes=5))
    store.close()
    return EventTools(path)


RANGE = {"since": "2020-01-01T00:00:00Z", "until": "2040-01-01T00:00:00Z"}


def test_answer_and_complete_trace(model, tools, tmp_path):
    model.script = [("resolve_period", {"period": "all", "date": "today"}),
                    ("summarise_events", RANGE), "One tabby."]
    traces = tmp_path / "traces.jsonl"
    record = ask("What was seen?", model.settings, tools, traces)

    assert record["answer"] == "One tabby." and record["error"] is None
    assert [step["type"] for step in record["steps"]] == [
        "model", "tool", "model", "tool", "model"]
    tool = record["steps"][3]
    assert tool["arguments"] == RANGE
    assert tool["result"]["total"] == 1
    assert all(step["ms"] is not None for step in record["steps"])
    assert (record["input_tokens"], record["output_tokens"]) == (300, 30)
    assert sources(record) == [
        "summarise_events 2020-01-01 00:00 to 2040-01-01 00:00"]

    assert json.loads(traces.read_text()) == record
    assert stat.S_IMODE(traces.stat().st_mode) == 0o600
    ask("Again?", model.settings, tools, traces)
    assert len(traces.read_text().splitlines()) == 2


def test_model_sees_the_contracts(model, tools, tmp_path):
    model.script = ["ok"]
    ask("?", model.settings, tools, tmp_path / "t")
    offered = {tool["function"]["name"]: tool["function"]["parameters"]
               for tool in model.requests[0]["tools"]}
    assert set(offered) == set(TOOL_NAMES)
    assert offered["event_rate"]["properties"]["bucket"]["enum"]


def test_tool_error_goes_back_to_the_model(model, tools, tmp_path):
    model.script = [("query_events", RANGE | {"limit": 5000}), "Sorry."]
    record = ask("?", model.settings, tools, tmp_path / "t")
    assert "between 1 and 100" in model.requests[1]["messages"][-1]["content"]
    assert record["answer"] == "Sorry."
    assert sources(record) == []


@pytest.mark.parametrize(("name", "arguments", "message"), [
    ("summarise_events", "{}", "since"),
    ("summarise_events", "not json", "Expecting"),
    ("summarise_events", "[]", "mapping"),
    ("query_events", json.dumps(RANGE | {"limit": "ten"}), "not supported"),
    ("query_events", json.dumps(RANGE | {"sql": "DROP"}), "sql"),
])
def test_malformed_calls_do_not_crash(tools, name, arguments, message):
    assert message in json.loads(call_tool(tools, name, arguments))["error"]


def test_endless_tool_calls_are_stopped_and_traced(model, tools, tmp_path):
    model.script = [("pipeline_status", {})]
    record = ask("?", model.settings, tools, tmp_path / "t")
    assert record["error"].startswith("MaxTurnsExceeded")
    assert len(model.requests) == MAX_TURNS
    assert len(record["steps"]) >= MAX_TURNS


def test_refused_request_is_traced_without_the_key(model, tools, tmp_path):
    model.script = [401]
    traces = tmp_path / "t"
    record = ask("?", model.settings, tools, traces)
    assert record["answer"] is None and "401" in record["error"]
    assert model.key not in traces.read_text()


def test_repeated_request_shows_up_in_the_trace(model, tools, tmp_path):
    model.script = [500, ("pipeline_status", {}), "ok"]
    record = ask("?", model.settings, tools, tmp_path / "t")
    assert record["answer"] == "ok"
    assert [s["requests"] for s in record["steps"] if s["type"] == "model"] == [2, 1]


def test_cli(model, tools, tmp_path, monkeypatch, capsys):
    model.script = [("pipeline_status", {}), "Five minutes ago."]
    monkeypatch.setattr(ask_module, "load_settings", lambda _: model.settings)
    arguments = ["When?", "--db", str(tools.db), "--traces", str(tmp_path / "t")]
    assert main(arguments) == 0
    output = capsys.readouterr().out
    assert "Five minutes ago." in output and "Sources: pipeline_status" in output

    model.script = [500]
    monkeypatch.setattr("edge.agent.provider.MAX_RETRIES", 0)
    assert main(arguments) == 1
    assert "No answer" in capsys.readouterr().err
    assert main(["?", "--db", str(tmp_path / "missing.db")]) == 2


def test_unreachable_network_is_reported(tools, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setattr("edge.agent.provider.MAX_RETRIES", 0)
    settings = ProviderSettings("azure", "http://127.0.0.1:9/v1", "m", "k" * 20)
    record = ask("?", settings, tools, tmp_path / "t")
    assert record["error"].startswith("APIConnectionError")
