"""Runs the provider check against a local stand-in for the cloud endpoint.

Skipped where `openai-agents` is not installed. Never leaves the machine.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from edge.agent.config import ProviderSettings

pytest.importorskip("agents")

from edge.agent.check import run_check
from edge.agent.provider import build_model


class _Endpoint(BaseHTTPRequestHandler):
    """First request: ask for the tool. Second request: use its result."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, self.headers, body))
        last = body["messages"][-1]
        if last["role"] == "tool":
            message = {"role": "assistant",
                       "content": f"There were {last['content']}."}
            reason = "stop"
        else:
            call = {"id": "abc123def", "type": "function",
                    "function": {"name": "count_events",
                                 "arguments": '{"label": "person"}'}}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
            reason = "tool_calls"
        payload = json.dumps({
            "id": "x", "object": "chat.completion", "created": 0,
            "model": body["model"],
            "choices": [{"index": 0, "finish_reason": reason, "message": message}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    server = HTTPServer(("127.0.0.1", 0), _Endpoint)
    server.requests = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def test_tool_round_trip_over_chat_completions(endpoint):
    # Built directly: load_settings() would rightly refuse plain http.
    settings = ProviderSettings(
        "azure", f"http://127.0.0.1:{endpoint.server_port}/openai/v1",
        "Mistral-Large-3", "secret-key")

    tool_used, answer = run_check(build_model(settings))

    assert tool_used
    assert "7" in answer
    assert len(endpoint.requests) == 2
    path, headers, body = endpoint.requests[0]
    assert path == "/openai/v1/chat/completions"
    assert headers["Authorization"] == "Bearer secret-key"
    assert body["model"] == "Mistral-Large-3"


def test_trace_upload_is_removed():
    from agents.tracing import get_trace_provider
    from agents.tracing.processors import BatchTraceProcessor

    build_model(ProviderSettings("azure", "https://example.com/v1", "m", "k"))
    processors = get_trace_provider()._multi_processor._processors
    assert not any(isinstance(p, BatchTraceProcessor) for p in processors)
