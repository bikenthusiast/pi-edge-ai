"""What the make targets run on the Pi. `make -n` prints it, nothing is executed."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]

pytestmark = pytest.mark.skipif(
    shutil.which("make") is None or not (ROOT / "Makefile").is_file(),
    reason="needs make and the Makefile, which are not deployed to the Pi")


def command(target: str) -> str:
    result = subprocess.run(["make", "-n", target, "PI_DEVICE=dev"], cwd=ROOT,
                            capture_output=True, text=True, check=True)
    return result.stdout


@pytest.mark.parametrize("target", ["pipeline-mqtt", "pipeline-preview"])
def test_pipeline_publishes_under_the_configured_name(target):
    assert "--device dev " in command(target).replace("'", " ")


def test_preview_has_a_port():
    assert "-L 8090:localhost:8090 " in command("pipeline-preview")
    assert "--preview-port 8090" in command("pipeline-preview")


def test_simulation_has_its_own_name_and_database():
    text = command("gesture-sim")
    assert "--device dev-sim " in text
    assert "--db gesture-sim.db" in text
