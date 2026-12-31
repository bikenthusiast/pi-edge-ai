"""Private settings files in ~/.config/pi-edge-ai, shared by all parts.

They hold credentials, so they live outside the repo and outside the rsync
target, and files that other users can read are refused. Pure stdlib.
"""

from __future__ import annotations

import stat
from pathlib import Path

CONFIG_DIR = Path("~/.config/pi-edge-ai")


class ConfigError(ValueError):
    """Settings are missing, incomplete or unsafe."""


def read_env_file(path: Path) -> dict[str, str]:
    """Parse KEY=value lines. Refuses files that other users can access."""
    mode = stat.S_IMODE(path.stat().st_mode)
    if mode & 0o077:
        raise ConfigError(f"{path} has mode {mode:o}, expected 600. "
                          f"Fix it with: chmod 600 {path}")

    values: dict[str, str] = {}
    for number, raw in enumerate(path.read_text("utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if not separator:
            # Name the line, not its content: it may hold half a key.
            raise ConfigError(f"{path}:{number}: expected KEY=value")
        values[key.strip()] = value.strip()
    return values
