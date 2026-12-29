"""Builds the Agents SDK model for the configured provider.

Azure Foundry and Bedrock both offer an OpenAI-compatible Chat Completions
endpoint, so one client serves both and only the settings differ (ADR 0005).

The SDK is imported lazily: importing this module works on a Mac without
`openai-agents` installed.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from edge.agent.config import ProviderSettings, load_settings

if TYPE_CHECKING:
    from agents import OpenAIChatCompletionsModel

# The SDK default is 10 minutes, far too long for a question asked at the
# mirror. Retries cover short 429s caused by the deliberately low token limit.
TIMEOUT_S = 30.0
MAX_RETRIES = 2

_trace_export_removed = False


def _remove_default_trace_export() -> None:
    """Drop the SDK's built-in exporter, which uploads traces to OpenAI.

    Runs once per process, so a local processor registered after the first
    `build_model()` call stays in place.
    """
    global _trace_export_removed
    if not _trace_export_removed:
        from agents import set_trace_processors

        set_trace_processors([])
        _trace_export_removed = True


def build_model(settings: ProviderSettings | None = None, *,
                on_request: Callable[[], None] | None = None
                ) -> OpenAIChatCompletionsModel:
    """Return a model object to pass to `Agent(model=...)`.

    `on_request` is called for every HTTP request. The client repeats failed
    requests silently; counting them is the only way to notice.
    """
    from agents import OpenAIChatCompletionsModel
    from openai import AsyncOpenAI, DefaultAsyncHttpxClient

    settings = settings or load_settings()
    _remove_default_trace_export()

    async def count(_request) -> None:
        if on_request:
            on_request()

    client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key,
                         timeout=TIMEOUT_S, max_retries=MAX_RETRIES,
                         http_client=DefaultAsyncHttpxClient(
                             timeout=TIMEOUT_S,
                             event_hooks={"request": [count]}))
    return OpenAIChatCompletionsModel(
        model=settings.model,
        openai_client=client,
        # Raise on Responses-only features instead of ignoring them silently.
        strict_feature_validation=True,
    )
