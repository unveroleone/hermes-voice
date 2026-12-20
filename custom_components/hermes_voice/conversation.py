"""Conversation agent backed by a Hermes profile."""

from __future__ import annotations

from collections.abc import AsyncIterator
import dataclasses
from datetime import datetime
import re
from typing import Any, Literal

from homeassistant.components import conversation
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import HermesConfigEntry
from .cleanup import VoiceChunker, clean_for_voice
from .client import HermesError, HermesRateLimitError, HermesTimeoutError, TextDelta, ToolEvent
from .const import (
    CONF_AVOID_NAME,
    CONF_BASE_URL,
    CONF_CUT_OFF_PHRASE,
    CONF_DISPLAY_NAME,
    CONF_FALLBACK_MESSAGE,
    CONF_IDLE_RESET_MINUTES,
    CONF_IGNORE_OVERHEARD,
    CONF_SEND_TIME,
    CONF_SEND_WEATHER,
    CONF_SESSION_MODE,
    CONF_STREAM,
    CONF_TIMEOUT,
    CONF_TIMEOUT_MESSAGE,
    CONF_USER_KEY,
    CONF_VOICE_CLEANUP,
    CONF_VOICE_INSTRUCTION,
    CONF_WAKE_NAMES,
    CONF_WEATHER_ENTITY,
    CONF_WORKING_PHRASE,
    DEFAULT_DISPLAY_NAME,
    DEFAULT_OPTIONS,
    DOMAIN,
    LOGGER,
    MAX_HEADER_LEN,
    NOT_FOR_ME,
    OVERHEARD_INSTRUCTION,
)
from .listen import HeldParts, split_cut_off
from .screen import ScreenHub, async_get_hub
from .session import persona_session_id
from .weather import wants_weather, weather_context

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HermesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the conversation entity."""
    async_add_entities([HermesConversationEntity(entry)])


def time_context(now: datetime) -> str:
    """One line telling Hermes the local date and time, e.g. for "what time is it?"."""
    hour = now.hour % 12 or 12
    when = f"{now:%A}, {now:%B} {now.day}, {now.year}, {hour}:{now:%M} {'AM' if now.hour < 12 else 'PM'}"
    zone = getattr(now.tzinfo, "key", None) or now.tzname() or "local time"
    return f"Current local date and time: {when} ({zone})."


_CLOSING = "\"'\u201c\u201d\u2019\u00ab\u00bb)]"  # quotes and brackets after a sentence's last mark
_SENTENCE = re.compile(f"(?<=[.!?\u061f])[{re.escape(_CLOSING)}]*\\s+")


def asks_question(text: str) -> bool:
    """One of the last two sentences is a question.

    Home Assistant listens again only when the reply's very last character is a question mark. Hermes often
    adds a sentence after its question ("Which one, or both? I can't turn them back on by myself."), and the
    speaker went quiet while the user was meant to answer.
    """
    sentences = [x.strip().rstrip(_CLOSING) for x in _SENTENCE.split(text or "") if x.strip()]
    return any(x.endswith(("?", "\u061f")) for x in sentences[-2:])


def in_conversation(chat_log: conversation.ChatLog) -> bool:
    """The speaker already said something in this conversation: an earlier answer, or the question it asked first.

    Only then is a cut-off question surely meant for it. A wake word that fired on the TV runs into the
    listening limit just as well, and the speaker should not say "Go on." to a film. A not-for-me reply leaves an
    empty assistant message and does not count: Home Assistant keeps a satellite's conversation for a few minutes,
    so the next false wake would find it.
    """
    return any(
        isinstance(content, conversation.AssistantContent) and bool(content.content)
        for content in chat_log.content
    )


def result_with_follow_up(
    user_input: conversation.ConversationInput, chat_log: conversation.ChatLog
) -> conversation.ConversationResult:
    """Home Assistant's result, listening again when the reply asks something near its end."""
    result = conversation.async_get_result_from_chat_log(user_input, chat_log)
    last = chat_log.content[-1] if chat_log.content else None
    if (
        not result.continue_conversation
        and isinstance(last, conversation.AssistantContent)
        and asks_question(last.content or "")
    ):
        result = dataclasses.replace(result, continue_conversation=True)
    return result


_NOT_FOR_ME = re.sub(r"\s", "", NOT_FOR_ME)


_MARKER_WRAPPING = re.compile("[\\s.!\"'`*_\u201c\u201d\u2018\u2019]")


def not_for_me(text: str) -> bool:
    """The reply is only the marker for words that were not meant for the speaker (see OVERHEARD_INSTRUCTION).

    Quotes, emphasis and spaces around it do not count: models sometimes wrap it in them.
    """
    return _MARKER_WRAPPING.sub("", text or "").lower() == _NOT_FOR_ME


def could_be_not_for_me(text: str) -> bool:
    """The text so far is the start of the marker (or only wrapping), so it may still become it."""
    return _NOT_FOR_ME.startswith(_MARKER_WRAPPING.sub("", text or "").lower())


def with_notes(text: str, notes: list[str]) -> str:
    """The user's words, after this turn's context notes in brackets (the time, the recipe, video mode)."""
    lines = [f"[{n}]" for n in notes if n.strip()]
    return "\n".join([*lines, "", text]) if lines else text


def render_user_key(template: str, user_id: str | None, device_id: str | None) -> str | None:
    """Expand the user_key option. Empty -> no header. Placeholders: {user_id}, {device_id}."""
    template = (template or "").strip()
    if not template:
        return None
    value = template.replace("{user_id}", user_id or "anonymous").replace(
        "{device_id}", device_id or "nodevice"
    )
    value = "".join(ch for ch in value if ch.isprintable())
    return value[:MAX_HEADER_LEN] or None


class HermesConversationEntity(conversation.ConversationEntity):
    """Send each turn to Hermes with a stable session id."""

    _attr_has_entity_name = True
    _attr_name = None

    def __init__(self, entry: HermesConfigEntry) -> None:
        """Initialize."""
        self.entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.data.get(CONF_DISPLAY_NAME, DEFAULT_DISPLAY_NAME),
            manufacturer="Nous Research",
            model="Hermes Agent profile",
            entry_type=DeviceEntryType.SERVICE,
        )
        self._held = HeldParts()  # the first part of a cut-off question, per conversation

    @property
    def supports_streaming(self) -> bool:
        """Streaming lets Home Assistant start speaking before the whole reply is written."""
        return bool(self._opt(CONF_STREAM))

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Hermes handles any language its model handles."""
        return MATCH_ALL

    def _opt(self, key: str) -> Any:
        return self.entry.options.get(key, DEFAULT_OPTIONS[key])

    def _clean(self, text: str) -> str:
        """Text made ready for speech, without the names the speaker must not say."""
        return clean_for_voice(text, bool(self._opt(CONF_AVOID_NAME)), self._opt(CONF_WAKE_NAMES) or "")

    def _shares_profile(self) -> bool:
        """Another entry uses the same Hermes profile (a second persona): each keeps its own sessions."""
        url = self.entry.data.get(CONF_BASE_URL)
        return any(
            other.entry_id != self.entry.entry_id and other.data.get(CONF_BASE_URL) == url
            for other in self.hass.config_entries.async_entries(DOMAIN)
        )

    async def async_added_to_hass(self) -> None:
        """Register as an agent."""
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)
        if hub := async_get_hub(self.hass):
            hub.agent_ids.add(self.entity_id)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister."""
        conversation.async_unset_agent(self.hass, self.entry)
        if hub := async_get_hub(self.hass):
            hub.agent_ids.discard(self.entity_id)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Send the new user message to Hermes and return its reply."""
        words, cut_off = split_cut_off(user_input.text)
        earlier = self._held.take(chat_log.conversation_id)
        if earlier is not None:
            words = f"{earlier} {words}".strip()
        phrase = (self._opt(CONF_CUT_OFF_PHRASE) or "").strip()
        if cut_off and phrase and earlier is None and words and in_conversation(chat_log):
            # The words ran into Home Assistant's listening limit: listen again, and send both parts as one
            # message. Only once per question; a second cut goes to Hermes with its note, and so do the first
            # words after a wake word, which may be the TV (Hermes stays quiet on those or asks to go on).
            self._held.hold(chat_log.conversation_id, words)
            if self._opt(CONF_VOICE_CLEANUP):
                phrase = self._clean(phrase) or phrase
            result = await self._say_now(user_input, chat_log, phrase)
            return dataclasses.replace(result, continue_conversation=True)
        if earlier is not None:
            user_input = dataclasses.replace(user_input, text=f"{words} {cut_off}".strip())
        hub = async_get_hub(self.hass)
        if hub and (
            said := hub.video_command(user_input.device_id, user_input.text)
            or hub.cook_command(user_input.device_id, user_input.text)
        ):
            # "video mode", "stop video"; "next step", "back", "step 4"... while a recipe is open on this
            # device: answered at once.
            if self._opt(CONF_VOICE_CLEANUP):
                said = self._clean(said) or said
            return await self._say_now(user_input, chat_log, said)
        data = self.entry.runtime_data
        user_id = user_input.context.user_id
        session_id = await data.sessions.async_resolve(
            mode=self._opt(CONF_SESSION_MODE),
            conversation_id=chat_log.conversation_id,
            device_id=user_input.device_id,
            user_id=user_id,
            idle_reset_minutes=float(self._opt(CONF_IDLE_RESET_MINUTES)),
        )
        if self._shares_profile():
            session_id = persona_session_id(session_id, self.entry.data.get(CONF_DISPLAY_NAME))
        if hub:
            # After tap to correct, Home Assistant starts a new conversation: keep Hermes' thread.
            session_id = hub.take_retry(user_input.device_id) or session_id
            hub.sessions[user_input.device_id] = session_id
        # Hermes puts the system message ahead of the conversation history, so anything that changes from
        # turn to turn there (the clock, the recipe step, video mode) makes the model re-read the whole
        # history instead of reusing its prompt cache. Those lines ride on the user's message instead.
        system_parts = [self._opt(CONF_VOICE_INSTRUCTION) or ""]
        if self._opt(CONF_IGNORE_OVERHEARD):
            system_parts.append(OVERHEARD_INSTRUCTION)
        if user_input.extra_system_prompt:
            system_parts.append(user_input.extra_system_prompt)
        system_prompt = "\n".join(p for p in system_parts if p.strip()) or None
        notes = []
        if self._opt(CONF_SEND_TIME):
            notes.append(time_context(dt_util.now()))
        if (
            self._opt(CONF_SEND_WEATHER)
            and wants_weather(user_input.text)
            and (weather := await weather_context(self.hass, self._opt(CONF_WEATHER_ENTITY) or ""))
        ):
            notes.append(weather)
        if hub and (cooking := hub.cook_context(user_input.device_id)):
            notes.append(cooking)
        if hub and (watching := hub.video_context(user_input.device_id)):
            notes.append(watching)

        request = {
            "model": data.model,
            "user_text": with_notes(user_input.text, notes),
            "system_prompt": system_prompt,
            "session_id": session_id,
            "user_key": render_user_key(self._opt(CONF_USER_KEY), user_id, user_input.device_id),
            "request_timeout": float(self._opt(CONF_TIMEOUT)),
        }
        screen = _Screen(async_get_hub(self.hass), user_input.device_id)
        screen.start(user_input.text)
        if self._opt(CONF_STREAM):
            async for _content in chat_log.async_add_delta_content_stream(
                user_input.agent_id, self._stream_deltas(request, session_id, screen)
            ):
                pass
            screen.done()
            if not chat_log.content or not isinstance(chat_log.content[-1], conversation.AssistantContent):
                # Only a not-for-me reply ends a streamed turn without assistant text (every other path says
                # something). Home Assistant does not stream an empty message into the chat log, and without an
                # assistant message the turn fails, so the empty reply is added here: nothing is spoken.
                chat_log.async_add_assistant_content_without_tools(
                    conversation.AssistantContent(agent_id=user_input.agent_id, content="")
                )
            return result_with_follow_up(user_input, chat_log)

        try:
            reply = await data.client.async_chat(**request)
            screen.delta(reply.text)
            text = reply.text
            if self._opt(CONF_VOICE_CLEANUP):
                text = self._clean(text) or text.strip()
            if not_for_me(text):
                text = ""
        except HermesError as err:
            self._log_failure(err, session_id)
            screen.error(err)
            text = self._failure_message(err)
        screen.done()

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=user_input.agent_id, content=text)
        )
        return result_with_follow_up(user_input, chat_log)

    async def _say_now(
        self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog, text: str
    ) -> conversation.ConversationResult:
        """Answer without Hermes, the same way a Hermes reply is given (streamed when streaming is on)."""
        if self._opt(CONF_STREAM):

            async def deltas() -> AsyncIterator[conversation.AssistantContentDeltaDict]:
                yield {"role": "assistant"}
                yield {"content": text}

            async for _content in chat_log.async_add_delta_content_stream(user_input.agent_id, deltas()):
                pass
        else:
            chat_log.async_add_assistant_content_without_tools(
                conversation.AssistantContent(agent_id=user_input.agent_id, content=text)
            )
        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    def _log_failure(self, err: HermesError, session_id: str) -> None:
        kind = (
            "rate limited"
            if isinstance(err, HermesRateLimitError)
            else "timeout"
            if isinstance(err, HermesTimeoutError)
            else type(err).__name__
        )
        LOGGER.warning("Hermes turn failed (%s, session %s): %s", kind, session_id, err)

    def _failure_message(self, err: HermesError) -> str:
        """Pick what to say for this failure.

        A timeout means the assistant was too slow, which is worth telling the user differently from
        an unreachable or misconfigured brain: "try again in a minute" wrongly implies an outage.
        """
        if isinstance(err, HermesTimeoutError):
            # Read from the options only: an entry from before this option keeps its own (perhaps translated)
            # fallback until its options are saved again. An empty message never makes a turn silent.
            said = str(self.entry.options.get(CONF_TIMEOUT_MESSAGE) or "").strip()
            if said:
                return said
        return self._opt(CONF_FALLBACK_MESSAGE)

    async def _stream_deltas(
        self, request: dict[str, Any], session_id: str, screen: _Screen
    ) -> AsyncIterator[conversation.AssistantContentDeltaDict | conversation.ToolResultContentDeltaDict]:
        """Turn Hermes' stream into chat log deltas.

        Tools Hermes runs itself are recorded as external tool calls. When a tool starts before
        anything was said, the working phrase is spoken first; text followed by a tool call makes
        the Assist pipeline start text-to-speech right away instead of after the whole reply.
        """
        whole_sentences = bool(self._opt(CONF_VOICE_CLEANUP))  # the chunker hands on whole sentences
        chunker = VoiceChunker(
            whole_sentences, bool(self._opt(CONF_AVOID_NAME)), self._opt(CONF_WAKE_NAMES) or ""
        )
        working_phrase = (self._opt(CONF_WORKING_PHRASE) or "").strip()
        role: str = "assistant"
        said_anything = False  # in this whole turn
        answer_text = False  # in the current assistant message
        open_tools: dict[str, str] = {}  # tool call id -> tool name, until Hermes says the tool finished
        quiet = False  # the reply so far is only the not-for-me marker
        yield {"role": "assistant"}

        def assistant() -> list[conversation.AssistantContentDeltaDict]:
            nonlocal role, answer_text
            if role == "assistant":
                return []
            role, answer_text = "assistant", False
            return [{"role": "assistant"}]

        def say(text: str) -> conversation.AssistantContentDeltaDict:
            """Content for the current assistant message, one sentence (or chunk) at a time.

            Each piece ends with a blank line. Piper's sentence splitter (Wyoming Piper's
            SentenceBoundaryDetector) treats a sentence as finished only when the next one starts,
            or at a blank line; without it every sentence waited for the next, so speech ran a
            sentence or two behind the text and "One moment." stayed silent until the tool returned.
            """
            nonlocal said_anything, answer_text
            if not whole_sentences:  # voice cleanup off: raw text, as it streams
                sep = " " if answer_text and not text[:1].isspace() else ""
                said_anything = answer_text = True
                return {"content": sep + text}
            said_anything = answer_text = True
            return {"content": text.strip() + "\n\n"}

        def close_open_tools() -> list[conversation.ToolResultContentDeltaDict]:
            """A failed result for each tool Hermes started but never finished, when the stream breaks: no tool
            call is left without a result, and the spoken failure line is a message of its own."""
            nonlocal role, answer_text
            results: list[conversation.ToolResultContentDeltaDict] = [
                {
                    "role": "tool_result",
                    "tool_call_id": call_id,
                    "tool_name": name,
                    "result": llm.ToolResult(data={"status": "not finished"}, error=True),
                }
                for call_id, name in open_tools.items()
            ]
            if results:
                open_tools.clear()
                role, answer_text = "tool_result", False
            return results

        held = ""  # text kept back while it could still become the not-for-me marker

        def gate(piece: str, final: bool = False) -> str:
            """What of this piece to say now. Before anything was said, text that could still become the
            not-for-me marker is held back (with voice cleanup off, it arrives a few characters at a time);
            the marker itself is never said. ``final``: nothing more is coming before a tool or the end.
            """
            nonlocal held, quiet
            if said_anything:
                return piece
            # Whole sentences come without the space between them; raw text keeps its own.
            held = f"{held} {piece}" if held and piece and whole_sentences else held + piece
            if not final and could_be_not_for_me(held):
                return ""  # wrapping after the marker ("[not for me].") still counts: decided at the end
            if not_for_me(held):
                quiet, held = True, ""
                return ""
            ready, held = held, ""
            return ready

        try:
            async for event in self.entry.runtime_data.client.async_chat_stream(**request):
                if isinstance(event, ToolEvent):
                    screen.tool(event)
                if isinstance(event, TextDelta):
                    screen.delta(event.text)
                    if piece := gate(chunker.feed(event.text)):
                        for d in assistant():
                            yield d
                        yield say(piece)
                elif isinstance(event, ToolEvent) and event.running:
                    for d in assistant():
                        yield d
                    if piece := gate(chunker.flush(), final=True):
                        yield say(piece)
                    if not said_anything and working_phrase:
                        yield say(working_phrase)
                    open_tools[event.tool_call_id] = event.tool
                    yield {
                        "tool_calls": [
                            llm.ToolInput(
                                id=event.tool_call_id,
                                tool_name=event.tool,
                                tool_args={"label": event.label},
                                external=True,
                            )
                        ]
                    }
                elif isinstance(event, ToolEvent) and event.tool_call_id in open_tools:
                    del open_tools[event.tool_call_id]
                    # This assistant message is finished. Text said before the tool, including the
                    # working phrase, is not the answer that follows it. Leaving answer_text set made
                    # a tool with no reply skip the fallback and stop on "One moment."
                    role, answer_text = "tool_result", False
                    yield {
                        "role": "tool_result",
                        "tool_call_id": event.tool_call_id,
                        "tool_name": event.tool,
                        "result": llm.ToolResult(data={"status": "completed"}),
                    }
            if piece := gate(chunker.flush(), final=True):
                for d in assistant():
                    yield d
                yield say(piece)
        except HermesError as err:
            self._log_failure(err, session_id)
            screen.error(err)
            for d in close_open_tools():
                yield d
            for d in assistant():
                yield d
            yield say(self._failure_message(err))
        if not answer_text and not (quiet and not said_anything):
            # The turn must end with something to say (e.g. Hermes stopped right after a tool). A not-for-me
            # reply says nothing on purpose: _async_handle_message adds the empty reply.
            for d in assistant():
                yield d
            yield say(self._opt(CONF_FALLBACK_MESSAGE))


class _Screen:
    """One turn's events for Hermes screens (screen.py). Does nothing when no hub is set up."""

    def __init__(self, hub: ScreenHub | None, device_id: str | None) -> None:
        self.hub = hub
        self.device_id = device_id
        self.text = ""  # the reply as Hermes wrote it, before voice cleanup: the screen shows it all

    def start(self, heard: str) -> None:
        if self.hub:
            self.hub.turn_start(self.device_id, heard)

    def delta(self, text: str) -> None:
        self.text += text
        if self.hub and text:
            self.hub.delta(self.device_id, text)

    def tool(self, event: ToolEvent) -> None:
        if self.hub:
            self.hub.tool(self.device_id, event.tool_call_id, event.tool, event.label, event.running)

    def error(self, err: HermesError) -> None:
        if self.hub:
            self.hub.error(self.device_id, type(err).__name__)

    def done(self) -> None:
        if self.hub:
            self.hub.reply_done(self.device_id, self.text)
