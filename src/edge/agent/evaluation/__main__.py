"""Ask the agent the questions in questions.json and write a report.

    python -m edge.agent.evaluation --out evaluation
    python -m edge.agent.evaluation --only model_since,unusual_week

The questions are about an invented event log (fixture.py), never about
events.db. A full run costs a few cents and takes some minutes, because it
stays below the token limit of the deployment.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import tempfile
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from edge.agent.ask import ask
from edge.agent.config import VARIABLES, ConfigError, load_settings
from edge.agent.evaluation import fixture
from edge.agent.evaluation.scoring import (
    PRICES,
    load_questions,
    report,
    score,
    summarise,
)
from edge.agent.tools import EventTools
from edge.agent.tracing import deployed_commit

RESERVE = 8_000         # tokens a question may need, somewhat above the usual 6,000


class Pace:
    """Wait until the next question fits into the limit of tokens per minute."""

    def __init__(self, limit: int, *, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.limit, self._clock, self._sleep = limit, clock, sleep
        self._used: deque[tuple[float, int]] = deque()

    def wait(self) -> None:
        while self._used:
            now = self._clock()
            while self._used and now - self._used[0][0] >= 60:
                self._used.popleft()
            if sum(tokens for _, tokens in self._used) + RESERVE <= self.limit:
                return
            if self._used:
                self._sleep(60 - (now - self._used[0][0]) + 0.1)

    def add(self, tokens: int) -> None:
        self._used.append((self._clock(), tokens))


def _machine() -> str:
    try:
        return Path("/proc/device-tree/model").read_text("utf-8").rstrip("\0")
    except OSError:
        return platform.machine()


def _load() -> str:
    return " / ".join(f"{value:.2f}" for value in os.getloadavg())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("evaluation"),
                        help="directory for the report")
    parser.add_argument("--provider", choices=sorted(VARIABLES),
                        help="overrides EDGE_AGENT_PROVIDER")
    parser.add_argument("--repeat", type=int, default=1,
                        help="ask every question this often")
    parser.add_argument("--only", help="comma-separated question ids")
    parser.add_argument("--tokens-per-minute", type=int, default=10_000)
    parser.add_argument("--note", default="", help="e.g. 'MagicMirror off'")
    args = parser.parse_args(argv)

    questions = load_questions()
    if args.only:
        wanted = set(args.only.split(","))
        if unknown := wanted - {question["id"] for question in questions}:
            parser.error(f"unknown question: {', '.join(sorted(unknown))}")
        questions = [question for question in questions if question["id"] in wanted]
    if args.repeat < 1 or args.tokens_per_minute < RESERVE:
        parser.error(f"--repeat must be at least 1, --tokens-per-minute {RESERVE}")
    try:
        settings = load_settings(args.provider)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2

    started = datetime.now(UTC).astimezone(fixture.TIMEZONE)
    conditions: dict[str, Any] = {
        "date": started.isoformat(timespec="minutes"),
        "provider": settings.provider, "model": settings.model,
        "commit": deployed_commit() or "unknown", "machine": _machine(),
        "load_before": _load()}
    args.out.mkdir(parents=True, exist_ok=True)
    stem = f"{started:%Y-%m-%d_%H%M}_{settings.provider}_{settings.model}"

    pace = Pace(args.tokens_per_minute)
    results = []
    with tempfile.TemporaryDirectory() as directory:
        db = Path(directory) / "evaluation.db"
        fixture.write(db)
        tools = EventTools(db, clock=lambda: fixture.NOW, timezone=fixture.TIMEZONE)
        runs = questions * args.repeat
        for number, question in enumerate(runs, start=1):
            pace.wait()
            try:
                record = ask(question["question"], settings, tools,
                             args.out / f"{stem}.jsonl")
            except ModuleNotFoundError as error:
                print(f"Python module {error.name!r} is missing. Install the agent "
                      "packages listed in requirements-pi.txt", file=sys.stderr)
                return 2
            pace.add(record["input_tokens"] + record["output_tokens"])
            result = score(question, record)
            results.append(result)
            passed = result["facts_ok"] and result["tool_ok"] is not False
            print(f"{number:2}/{len(runs)} {'pass' if passed else 'FAIL'} "
                  f"{result['latency_ms'] / 1000:5.1f} s  {question['id']}",
                  flush=True)

    conditions |= {"load_after": _load(), "note": args.note or "none"}
    summary = summarise(results, PRICES.get(settings.model))
    (args.out / f"{stem}.json").write_text(json.dumps(
        {"v": 1, "conditions": conditions, "summary": summary, "results": results},
        ensure_ascii=False, indent=2) + "\n", "utf-8")
    text = report(conditions, summary, results)
    (args.out / f"{stem}.md").write_text(text, "utf-8")
    print()
    print(text.split("## Conditions")[0].rstrip())
    print(f"\nReport: {args.out / stem}.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
