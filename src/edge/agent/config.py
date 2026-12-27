"""Provider settings for the agent, read from a private env file.

Device-independent: pure stdlib, no SDK, no network. Which cloud is used is
decided here and nowhere else (ADR 0005); the rest of the agent only ever sees
a `ProviderSettings`.

Credentials live in ~/.config/pi-edge-ai/<provider>.env on the Pi, outside the
repo and outside the rsync target. Variables set in the process environment
win over the file, so systemd or a test can override single values.
"""

from __future__ import annotations

import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

CONFIG_DIR = Path("~/.config/pi-edge-ai")
SELECTOR = "EDGE_AGENT_PROVIDER"
DEFAULT_PROVIDER = "azure"

# provider -> variables holding (base URL, model or deployment name, API key)
VARIABLES: dict[str, tuple[str, str, str]] = {
    "azure": ("AZURE_FOUNDRY_BASE_URL", "AZURE_FOUNDRY_DEPLOYMENT",
              "AZURE_FOUNDRY_API_KEY"),
    "bedrock": ("BEDROCK_BASE_URL", "BEDROCK_MODEL", "BEDROCK_API_KEY"),
}


class ConfigError(ValueError):
    """The provider settings are missing, incomplete or unsafe."""


@dataclass(frozen=True)
class ProviderSettings:
    """Everything needed to reach one model endpoint."""

    provider: str
    base_url: str
    model: str
    api_key: str = field(repr=False)       # never in logs or tracebacks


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


def load_settings(provider: str | None = None, *,
                  env: Mapping[str, str] | None = None,
                  config_dir: Path | None = None) -> ProviderSettings:
    """Resolve the active provider and its settings.

    Order for the provider: argument, EDGE_AGENT_PROVIDER, "azure".
    """
    env = os.environ if env is None else env
    name = provider or env.get(SELECTOR) or DEFAULT_PROVIDER
    if name not in VARIABLES:
        raise ConfigError(f"Unknown provider {name!r}, expected one of: "
                          f"{', '.join(sorted(VARIABLES))}")

    path = (config_dir or CONFIG_DIR).expanduser() / f"{name}.env"
    from_file = read_env_file(path) if path.is_file() else {}
    if from_file.get(SELECTOR, name) != name:
        raise ConfigError(f"{path} is meant for {from_file[SELECTOR]!r}, "
                          f"but {name!r} is selected")

    values = {key: env.get(key) or from_file.get(key, "")
              for key in VARIABLES[name]}
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise ConfigError(f"Missing for provider {name!r}: "
                          f"{', '.join(missing)} (looked in {path} "
                          "and the environment)")

    base_url, model, api_key = values.values()
    if urlsplit(base_url).scheme != "https":
        raise ConfigError(f"{VARIABLES[name][0]} must start with https://, "
                          "the API key is sent with every request")
    return ProviderSettings(name, base_url.rstrip("/"), model, api_key)
