"""Let Home Assistant listen longer to one voice command, and pick up a command that still ran into the limit.

Home Assistant stops listening 15 seconds after the speaker started to listen, whether the speaker is still
talking or not (assist_pipeline's VoiceCommandSegmenter.timeout_seconds, and RUN_COMMAND_TIMEOUT_MS for a
voice_support run). There is no setting for it, so the integration raises both in assist_pipeline when it is
set up. Silence still ends a command as before: only a question longer than 15 seconds is affected.

A command that still runs into the limit is cut off mid-sentence. A speech-to-text server can mark that by
ending the transcript with "[cut off ...]"; the conversation agent then says a short phrase,
listens again, and sends both parts to Hermes as one message.
"""

from __future__ import annotations

from dataclasses import MISSING, dataclass, fields, is_dataclass
import importlib
import re
import time
from typing import Any, Final

from homeassistant.core import HomeAssistant

from .const import LOGGER

LISTEN_SECONDS: Final = 30.0
HA_LISTEN_SECONDS: Final = 15.0  # assist_pipeline's own limit, the only one this replaces
_PIPELINE_MODULES: Final = (
    "homeassistant.components.assist_pipeline.default_pipeline",
    "homeassistant.components.assist_pipeline.pipeline",  # before default_pipeline existed
)
_PATCHED: Final = "hermes_voice_listen_seconds"


def _timeout_default(cls: type) -> Any:
    if not is_dataclass(cls):
        return MISSING
    for f in fields(cls):
        if f.name == "timeout_seconds":
            return f.default
    return MISSING


async def async_extend_listening(hass: HomeAssistant) -> bool:
    """Raise Home Assistant's listening limit to LISTEN_SECONDS. True when every place that uses it was found.

    Only a limit that is still Home Assistant's own 15 seconds is changed: if a later Home Assistant changes it
    or makes it a setting, that one is left alone and the log says so. The change lasts until Home Assistant
    restarts, also when the integration is removed.
    """
    segmenter_done = False
    unknown = False
    for name in _PIPELINE_MODULES:
        try:
            module = await hass.async_add_import_executor_job(importlib.import_module, name)
        except ImportError:
            continue
        segmenter = getattr(module, "VoiceCommandSegmenter", None)
        if isinstance(segmenter, type) and getattr(segmenter, _PATCHED, None) == LISTEN_SECONDS:
            segmenter_done = True  # by an earlier setup in this run of Home Assistant
        elif isinstance(segmenter, type) and _timeout_default(segmenter) == HA_LISTEN_SECONDS:

            @dataclass
            class LongerSegmenter(segmenter):  # type: ignore[valid-type,misc]
                timeout_seconds: float = LISTEN_SECONDS

            setattr(LongerSegmenter, _PATCHED, LISTEN_SECONDS)
            module.VoiceCommandSegmenter = LongerSegmenter
            segmenter_done = True
        elif segmenter is not None:
            unknown = True
        run_ms = getattr(module, "RUN_COMMAND_TIMEOUT_MS", None)
        if run_ms == HA_LISTEN_SECONDS * 1000:
            module.RUN_COMMAND_TIMEOUT_MS = int(LISTEN_SECONDS * 1000)
        elif run_ms not in (None, LISTEN_SECONDS * 1000):
            unknown = True
    if not segmenter_done or unknown:
        LOGGER.warning(
            "Home Assistant's listening limit was not found where it used to be: questions longer than "
            "%s seconds may still be cut off",
            int(HA_LISTEN_SECONDS),
        )
        return False
    LOGGER.debug("Home Assistant listens up to %s seconds to one voice command", int(LISTEN_SECONDS))
    return True


_CUT_OFF = re.compile(r"\s*\[cut off\b[^\[\]]*\]\s*$", re.IGNORECASE)
HELD_SECONDS: Final = 60.0  # how long the first part waits for the rest
MAX_HELD: Final = 32  # conversations with a part waiting, at most


def split_cut_off(text: str) -> tuple[str, str]:
    """The words without a trailing "[cut off ...]" note, and the note ("" when there is none)."""
    match = _CUT_OFF.search(text or "")
    if not match:
        return text, ""
    return text[: match.start()].rstrip(), match.group().strip()


class HeldParts:
    """The first part of a cut-off command, per conversation, until the rest comes in."""

    def __init__(self) -> None:
        self._parts: dict[str, tuple[str, float]] = {}

    def _prune(self, now: float) -> None:
        for key in [k for k, (_, at) in self._parts.items() if now - at > HELD_SECONDS]:
            del self._parts[key]
        while len(self._parts) > MAX_HELD:
            del self._parts[next(iter(self._parts))]

    def hold(self, key: str, text: str) -> None:
        now = time.monotonic()
        self._parts.pop(key, None)  # to the end, as the newest
        self._parts[key] = (text, now)
        self._prune(now)

    def take(self, key: str) -> str | None:
        """The part held for this conversation, once; None when there is none or it waited too long."""
        self._prune(time.monotonic())
        held = self._parts.pop(key, None)
        return held[0] if held else None
