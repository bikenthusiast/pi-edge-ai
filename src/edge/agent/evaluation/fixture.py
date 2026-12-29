"""The event log the evaluation asks about. Invented, fixed, reproducible.

Ten days in December 2026 with facts that are known in advance:

* two events per hour from 08:00 to 20:00, a little fewer on some days,
* a burst of 20 events on Monday the 14th between 03:00 and 04:00,
* nothing at all on Sunday the 13th,
* a change of model on Saturday the 12th at 08:10,
* two upward swipes from the gesture sensor.

"Now" is fixed too, otherwise "yesterday" would mean another day in every run.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from edge.events.store import EventStore

TIMEZONE = ZoneInfo("Europe/Berlin")
NOW = datetime(2026, 12, 16, 14, 30, tzinfo=TIMEZONE)              # a Wednesday
OLD_MODEL, NEW_MODEL = "mobilenet_v2", "efficientnet_lite0"

FIRST_DAY, QUIET_DAY, MODEL_CHANGE = 7, 13, 12
BURST = datetime(2026, 12, 14, 3, 0, tzinfo=TIMEZONE)
BURST_EVENTS = 20
SWIPES = (datetime(2026, 12, 9, 12, 5, tzinfo=TIMEZONE),
          datetime(2026, 12, 15, 19, 5, tzinfo=TIMEZONE))

MUG, CAT, LAPTOP, UMBRELLA = "coffee mug", "tabby", "laptop", "umbrella"
PATTERN = (MUG, CAT, MUG, LAPTOP, MUG, UMBRELLA, CAT, MUG,
           LAPTOP, CAT, MUG, UMBRELLA, CAT, MUG, LAPTOP, MUG,
           CAT, UMBRELLA, MUG, CAT, LAPTOP, MUG, CAT, MUG)


def write(path: Path) -> None:
    """Create the log at `path`, which must not exist yet."""
    if path.exists():
        raise FileExistsError(path)
    rows = [(BURST + timedelta(minutes=2 * i), CAT, "camera0")
            for i in range(BURST_EVENTS)]
    rows += [(moment, "swipe_up", "sen0628") for moment in SWIPES]
    for day in range(FIRST_DAY, NOW.day + 1):
        if day == QUIET_DAY:
            continue
        # Shifting and shortening the pattern makes every day different, so an
        # answer about the wrong day has the wrong numbers.
        for slot in range(len(PATTERN) - day % 5):
            moment = datetime(2026, 12, day, 8 + slot // 2, 10 + 30 * (slot % 2),
                              tzinfo=TIMEZONE)
            if moment < NOW:
                rows.append((moment, PATTERN[(slot + 5 * day) % len(PATTERN)],
                             "camera0"))

    store = EventStore(path)
    for moment, label, source in sorted(rows):
        model = None
        if source == "camera0":
            model = NEW_MODEL if moment.day >= MODEL_CHANGE else OLD_MODEL
        store.record(label, 0.9, source=source, model=model, duration_ms=2000.0,
                     ts=moment)
    store.close()
