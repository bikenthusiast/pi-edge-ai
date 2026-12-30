"""Score the runs. Pure functions, no model, no network.

Two things are checked separately, because an answer can be right by accident:

* **tool**: was a suitable tool asked for the expected period?
* **facts**: are the expected facts in the answer, and no forbidden ones?

Facts are regular expressions over the answer text. That is cheap and
repeatable, but it can misjudge unusual wording. The report therefore quotes
every answer that did not pass.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from statistics import median
from typing import Any

QUESTIONS = Path(__file__).with_name("questions.json")

# USD per million input and output tokens, Azure Data Zone Standard. From a third
# party (azurespeed.com, 2026-12), not from an invoice.
PRICES = {"Mistral-Large-3": (0.55, 1.65)}


def load_questions() -> list[dict[str, Any]]:
    return json.loads(QUESTIONS.read_text("utf-8"))


def _found(pattern: str, answer: str) -> bool:
    plain = re.sub(r"[*_`]", "", answer).replace("\u00a0", " ").replace("\u202f", " ")
    return re.search(pattern, plain, re.IGNORECASE) is not None


def tool_matches(expected: dict[str, Any], steps: list[dict[str, Any]]) -> bool:
    """Did one successful call use a suitable tool and the expected period?"""
    for step in steps:
        result = step.get("result")
        if (step["type"] == "tool" and step["name"] in expected["any_of"]
                and isinstance(result, dict) and "error" not in result
                and all(result.get(key, "").startswith(expected[key])
                        for key in ("since", "until") if key in expected)):
            return True
    return False


def score(question: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    """Judge one trace record."""
    answer = record["answer"] or ""
    found = [_found(fact, answer) for fact in question["facts"]]
    forbidden = any(_found(p, answer) for p in question.get("forbidden", []))
    expected = question["tool"]
    models = [step for step in record["steps"] if step["type"] == "model"]
    return {
        "id": question["id"],
        "question": question["question"],
        "answer": record["answer"],
        "error": record["error"],
        "tool_ok": tool_matches(expected, record["steps"]) if expected else None,
        "facts_found": sum(found),
        "facts_expected": len(found),
        "forbidden": forbidden,
        "facts_ok": bool(answer) and all(found) and not forbidden,
        "tools": [step["name"] for step in record["steps"] if step["type"] == "tool"],
        "latency_ms": record["latency_ms"],
        "input_tokens": record["input_tokens"],
        "output_tokens": record["output_tokens"],
        "repeated_requests": sum(max(0, (step.get("requests") or 1) - 1)
                                 for step in models),
    }


def percentile(values: list[float], share: float) -> float:
    """Nearest rank: always a value that was really measured."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(len(ordered) * share) - 1)]


def summarise(results: list[dict[str, Any]],
              price: tuple[float, float] | None) -> dict[str, Any]:
    """The figures for the top of the report."""
    with_tool = [r for r in results if r["tool_ok"] is not None]
    latencies = [r["latency_ms"] for r in results]
    tokens = [(r["input_tokens"], r["output_tokens"]) for r in results]
    cost = None
    if price:
        cost = sum(i * price[0] + o * price[1] for i, o in tokens) / 1e6 / len(results)
    return {
        "runs": len(results),
        "passed": sum(r["facts_ok"] and r["tool_ok"] is not False for r in results),
        "tool_correct": sum(r["tool_ok"] for r in with_tool),
        "tool_expected": len(with_tool),
        "facts_found": sum(r["facts_found"] for r in results),
        "facts_expected": sum(r["facts_expected"] for r in results),
        "errors": sum(r["error"] is not None for r in results),
        "latency_median_ms": median(latencies),
        "latency_p95_ms": percentile(latencies, 0.95),
        "input_tokens": sum(i for i, _ in tokens),
        "output_tokens": sum(o for _, o in tokens),
        "cost_per_question_usd": cost,
        "repeated_requests": sum(r["repeated_requests"] for r in results),
    }


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole} ({100 * part / whole:.0f} %)" if whole else "–"


def _mark(value: bool | None) -> str:
    return {True: "yes", False: "**no**", None: "–"}[value]


def report(conditions: dict[str, Any], summary: dict[str, Any],
           results: list[dict[str, Any]]) -> str:
    """Render the results as Markdown."""
    s = summary
    cost = s["cost_per_question_usd"]
    lines = [
        f"# Agent evaluation: {conditions['model']}, {conditions['date'][:10]}", "",
        (f"{_share(s['passed'], s['runs'])} of the runs passed: right tool, right "
         "period, all expected facts, no known mistake."), "",
        "| Figure | Value |", "|---|---|",
        f"| Right tool and period | {_share(s['tool_correct'], s['tool_expected'])} |",
        f"| Facts in the answers | {_share(s['facts_found'], s['facts_expected'])} |",
        f"| Latency, median | {s['latency_median_ms'] / 1000:.1f} s |",
        f"| Latency, p95 | {s['latency_p95_ms'] / 1000:.1f} s |",
        "| Cost per question | "
        + (f"{cost:.4f} USD |" if cost is not None else "price unknown |"),
        f"| Tokens in total | {s['input_tokens']} in, {s['output_tokens']} out |",
        f"| Runs without an answer | {s['errors']} |",
        f"| Repeated requests | {s['repeated_requests']} |", "",
        "## Conditions", "", "| | |", "|---|---|",
        *(f"| {key.replace('_', ' ')} | {value} |" for key, value in conditions.items()),
        "", "## Questions", "",
        "| Question | Tool | Facts | Latency | Tools used |", "|---|---|---|---|---|",
        *(f"| {r['question']} | {_mark(r['tool_ok'])} | "
          f"{r['facts_found']}/{r['facts_expected']}"
          f"{', **mistake**' if r['forbidden'] else ''} | "
          f"{r['latency_ms'] / 1000:.1f} s | {', '.join(r['tools']) or 'none'} |"
          for r in results),
    ]
    failed = [r for r in results if not r["facts_ok"] or r["tool_ok"] is False]
    if failed:
        lines += ["", "## Answers that did not pass", "",
                  ("Read them before trusting the figures: the check looks for "
                   "patterns and can reject a correct answer."), ""]
        for r in failed:
            text = " ".join((r["answer"] or f"No answer. {r['error']}").split())
            lines += [f"**{r['question']}**", "", f"> {text}", ""]
    return "\n".join(lines).rstrip() + "\n"
