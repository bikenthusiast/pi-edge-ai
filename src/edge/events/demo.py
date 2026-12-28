"""Write a demo event log with invented events, to try tools without a camera.

    python -m edge.events.demo demo.db

Seven days with a daily rhythm and one burst that unusual_periods should find.
Every row has source="demo" and never belongs in events.db.
"""

from __future__ import annotations

import argparse
import random
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from edge.events.store import EventStore

DAYS = 7
LABELS = ("tabby", "coffee mug", "laptop", "umbrella")
BURST_HOURS_AGO = 30
BURST_EVENTS = 25


def fill(store: EventStore, now: datetime, seed: int = 1) -> int:
    """Insert the demo events up to `now`. Returns how many."""
    rng = random.Random(seed)
    hour = now.replace(minute=0, second=0, microsecond=0)
    moments = []
    for back in range(DAYS * 24, 0, -1):
        start = hour - timedelta(hours=back)
        expected = 4 if 6 <= start.hour < 22 else 0
        count = sum(rng.random() < 0.5 for _ in range(2 * expected))
        if back == BURST_HOURS_AGO:
            count += BURST_EVENTS
        moments += [start + timedelta(seconds=rng.randrange(3600))
                    for _ in range(count)]
    store.conn.execute("BEGIN")
    for moment in sorted(moments):
        store.record(rng.choice(LABELS), round(rng.uniform(0.6, 0.99), 3),
                     source="demo", model="demo", ts=moment,
                     duration_ms=float(rng.randrange(500, 8000)))
    store.conn.execute("COMMIT")
    return len(moments)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("db", type=Path, help="new file, e.g. demo.db")
    args = parser.parse_args(argv)
    if args.db.exists():
        print(f"{args.db} exists already, nothing written", file=sys.stderr)
        return 1

    now = datetime.now(UTC)
    store = EventStore(args.db)
    count = fill(store, now)
    store.close()
    burst = (now - timedelta(hours=BURST_HOURS_AGO)).strftime("%Y-%m-%d %H:00")
    print(f"{args.db}: {count} invented events over {DAYS} days, "
          f"burst at {burst} UTC")
    return 0


if __name__ == "__main__":
    sys.exit(main())
