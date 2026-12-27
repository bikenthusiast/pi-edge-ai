"""Check the configured provider end to end, including one tool call.

    python -m edge.agent.check
    python -m edge.agent.check --provider bedrock

Sends two short requests, so it costs a fraction of a cent. The tool returns a
fixed number; the event log is not touched.
"""

from __future__ import annotations

import argparse
import sys
import time

from edge.agent.config import VARIABLES, ConfigError, load_settings
from edge.agent.provider import build_model

EXPECTED = 7


def run_check(model) -> tuple[bool, str]:
    """Ask a question that needs the tool. Returns (tool was used, answer)."""
    from agents import Agent, Runner, function_tool

    calls: list[str] = []

    @function_tool
    def count_events(label: str) -> int:
        """Count today's events with the given label."""
        calls.append(label)
        return EXPECTED

    agent = Agent(name="provider-check", model=model, tools=[count_events],
                  instructions="Answer briefly. Use the tool for every number.")
    result = Runner.run_sync(agent, "How many 'person' events were there today?",
                             max_turns=3)
    return bool(calls), str(result.final_output)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--provider", choices=sorted(VARIABLES),
                        help="overrides EDGE_AGENT_PROVIDER")
    args = parser.parse_args(argv)

    try:
        settings = load_settings(args.provider)
    except ConfigError as error:
        print(f"Configuration error: {error}", file=sys.stderr)
        return 2

    print(f"Provider: {settings.provider}, model: {settings.model}")
    started = time.perf_counter()
    try:
        tool_used, answer = run_check(build_model(settings))
    except ModuleNotFoundError as error:
        print(f"Python module {error.name!r} is missing. Install the agent "
              "packages listed in requirements-pi.txt", file=sys.stderr)
        return 2
    except Exception as error:  # noqa: BLE001 - report any provider failure
        print(f"FAILED: {type(error).__name__}: {error}", file=sys.stderr)
        return 1

    passed = tool_used and (str(EXPECTED) in answer or "seven" in answer.lower())
    print(f"Tool called: {'yes' if tool_used else 'no'}")
    print(f"Answer: {answer}")
    print(f"{'PASSED' if passed else 'FAILED'} "
          f"in {time.perf_counter() - started:.1f} s")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
