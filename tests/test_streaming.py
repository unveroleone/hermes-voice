"""Streaming replies: sentence chunks, Hermes' own tools, working phrase and errors."""

from __future__ import annotations

import json
import time
from typing import Any

from homeassistant.components import conversation
from homeassistant.components.conversation.chat_log import DATA_CHAT_LOGS
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import llm
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.hermes_voice.cleanup import VoiceChunker, clean_for_voice
from custom_components.hermes_voice.const import (
    CONF_STREAM,
    CONF_VOICE_CLEANUP,
    CONF_WORKING_PHRASE,
    DEFAULT_FALLBACK_MESSAGE,
    DEFAULT_WORKING_PHRASE,
)

from .conftest import BASE, MODELS, make_entry, reply

AGENT = "conversation.voice_spike"
CHAT = f"{BASE}/chat/completions"
SSE = {"Content-Type": "text/event-stream"}


def chunk(content: str | None = None, finish: str | None = None, **extra: Any) -> str:
    delta = {"content": content} if content is not None else {}
    body = {
        "object": "chat.completion.chunk",
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }
    body.update(extra)
    return f"data: {json.dumps(body)}\n\n"


def tool(call_id: str, status: str, name: str = "web_search", label: str = "weather Dallas") -> str:
    data = {"tool": name, "toolCallId": call_id, "status": status, "label": label}
    return f"event: hermes.tool.progress\ndata: {json.dumps(data)}\n\n"


def stream(*frames: str) -> str:
    return (
        chunk().replace('"delta": {}', '"delta": {"role": "assistant"}')
        + ": keepalive\n\n"
        + "".join(frames)
        + ("data: [DONE]\n\n")
    )


async def _setup(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, options: dict[str, Any] | None = None
):
    aioclient_mock.get(f"{BASE}/models", json=MODELS)
    entry = make_entry(options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _say(hass: HomeAssistant, text: str = "hi") -> conversation.ConversationResult:
    return await conversation.async_converse(hass, text, None, Context(user_id="u"), agent_id=AGENT)


def _speech(result: conversation.ConversationResult) -> str:
    # Sentences are separated by blank lines for Piper (see test_sentences_end_with_blank_line).
    return " ".join(result.response.speech["plain"]["speech"].split())


def _log(hass: HomeAssistant, result: conversation.ConversationResult) -> list[Any]:
    return hass.data[DATA_CHAT_LOGS][result.conversation_id].content


def _assistant_text(hass: HomeAssistant, result: conversation.ConversationResult) -> str:
    return " ".join(
        " ".join((c.content or "").split())
        for c in _log(hass, result)
        if isinstance(c, conversation.AssistantContent) and c.content
    )


async def test_entity_supports_streaming(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """On by default, off with the option."""
    entry = await _setup(hass, aioclient_mock)
    ent = hass.data["entity_components"]["conversation"].get_entity(AGENT)
    assert ent.supports_streaming is True
    hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_STREAM: False})
    await hass.async_block_till_done()
    ent = hass.data["entity_components"]["conversation"].get_entity(AGENT)
    assert ent.supports_streaming is False


async def test_stream_in_sentences_cleaned(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Deltas split mid-word are joined; markdown is cleaned per sentence."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            chunk("It is **sun"),
            chunk("ny** in Dal"),
            chunk("las. See https://x.test/a "),
            chunk("now."),
            chunk(finish="stop"),
        ),
        headers=SSE,
    )
    result = await _say(hass)
    assert _speech(result) == "It is sunny in Dallas. See link now."
    body = aioclient_mock.mock_calls[-1][2]
    assert body["stream"] is True


async def test_working_phrase_before_tool(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A tool before any text: the working phrase is said, the tool is logged as external."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            tool("c1", "running"),
            tool("c1", "completed"),
            chunk("Seventy two and sunny."),
            chunk(finish="stop"),
        ),
        headers=SSE,
    )
    result = await _say(hass)
    assert _speech(result) == "Seventy two and sunny."  # the final message
    assert _assistant_text(hass, result) == f"{DEFAULT_WORKING_PHRASE} Seventy two and sunny."
    log = _log(hass, result)
    calls = [c for c in log if isinstance(c, conversation.AssistantContent) and c.tool_calls]
    assert len(calls) == 1
    assert calls[0].content.strip() == DEFAULT_WORKING_PHRASE
    assert calls[0].tool_calls[0].external is True
    assert calls[0].tool_calls[0].tool_name == "web_search"
    results = [c for c in log if isinstance(c, conversation.ToolResultContent)]
    assert [r.tool_call_id for r in results] == ["c1"]


async def test_no_working_phrase_when_hermes_spoke(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Hermes' own "let me check" replaces the working phrase; a partial sentence is flushed first."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            chunk("Let me check"),
            tool("c1", "running"),
            tool("c1", "completed"),
            tool("c2", "running"),
            tool("c2", "completed"),
            chunk("Done."),
            chunk(finish="stop"),
        ),
        headers=SSE,
    )
    result = await _say(hass)
    assert _assistant_text(hass, result) == "Let me check Done."
    assert DEFAULT_WORKING_PHRASE not in _assistant_text(hass, result)
    assert len([c for c in _log(hass, result) if isinstance(c, conversation.ToolResultContent)]) == 2


async def test_working_phrase_off(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """An empty working phrase says nothing extra."""
    await _setup(hass, aioclient_mock, {CONF_WORKING_PHRASE: ""})
    aioclient_mock.post(
        CHAT,
        text=stream(tool("c1", "running"), tool("c1", "completed"), chunk("Hi."), chunk(finish="stop")),
        headers=SSE,
    )
    assert _assistant_text(hass, await _say(hass)) == "Hi."


STREAM_ERRORS = {
    "failed_run": stream(chunk(finish="error", hermes={"failed": True, "error": "boom"})),
    "rate_limited": stream(chunk(finish="error", error={"message": "HTTP 429 usage limit"})),
    "error_message_not_text": stream(chunk(finish="error", error={"message": {"detail": "boom"}})),
    "length_without_text": stream(chunk(finish="length")),
    "no_text": stream(chunk(finish="stop")),
    "tool_then_nothing": stream(tool("c1", "running"), tool("c1", "completed"), chunk(finish="stop")),
    "provider_auth_text": stream(
        chunk("Provider authentication failed: No Codex credentials stored. Run hermes auth add boom"),
        chunk(finish="stop"),
    ),
}


@pytest.mark.parametrize("case", list(STREAM_ERRORS))
async def test_stream_errors_speak_fallback(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, case: str, caplog: pytest.LogCaptureFixture
) -> None:
    """A failed or empty stream ends with the fallback message."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(CHAT, text=STREAM_ERRORS[case], headers=SSE)
    result = await _say(hass)
    assert _speech(result) == DEFAULT_FALLBACK_MESSAGE
    assert "boom" not in _assistant_text(hass, result)


async def test_tool_then_nothing_follows_working_phrase(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A tool with no following text keeps the working phrase and still speaks the fallback."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(tool("c1", "running"), tool("c1", "completed"), chunk(finish="stop")),
        headers=SSE,
    )
    result = await _say(hass)
    assert _speech(result) == DEFAULT_FALLBACK_MESSAGE
    assert _assistant_text(hass, result) == f"{DEFAULT_WORKING_PHRASE} {DEFAULT_FALLBACK_MESSAGE}"


async def test_text_then_tool_then_nothing_speaks_fallback(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Text before a tool is not the answer: when nothing follows the tool, the fallback is spoken."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            chunk("Let me check. "), tool("c1", "running"), tool("c1", "completed"), chunk(finish="stop")
        ),
        headers=SSE,
    )
    result = await _say(hass)
    assert _speech(result) == DEFAULT_FALLBACK_MESSAGE
    assert _assistant_text(hass, result) == f"Let me check. {DEFAULT_FALLBACK_MESSAGE}"


async def test_error_after_text_keeps_text(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """What was already said stays; the fallback follows."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(chunk("Checking now. "), chunk(finish="error", hermes={"failed": True})),
        headers=SSE,
    )
    assert _assistant_text(hass, await _say(hass)) == f"Checking now. {DEFAULT_FALLBACK_MESSAGE}"


async def test_length_after_text_keeps_text(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A reply cut off by max tokens keeps the text already spoken; no fallback."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(chunk("Checking now. "), chunk(finish="length")),
        headers=SSE,
    )
    assert _assistant_text(hass, await _say(hass)) == "Checking now."


async def test_malformed_frame_falls_back(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A stream frame whose choices is not a list: fallback, not a crash."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            'data: {"choices": {"index": 0, "delta": {"content": "hi"}, "finish_reason": "stop"}}\n\n'
        ),
        headers=SSE,
    )
    assert _speech(await _say(hass)) == DEFAULT_FALLBACK_MESSAGE


async def test_choices_string_falls_back(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A stream frame whose choices is a string: fallback, not an empty reply taken as text."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(CHAT, text=stream('data: {"choices": "bad"}\n\n'), headers=SSE)
    assert _speech(await _say(hass)) == DEFAULT_FALLBACK_MESSAGE


async def test_content_parts_streamed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A streamed delta whose content is a list of parts is spoken."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(
        CHAT,
        text=stream(
            chunk(
                [
                    {"type": "reasoning", "text": "The user wants the weather."},
                    {"type": "text", "text": "It is sunny"},
                    {"type": "text", "text": " in Dallas."},
                ]
            ),
            chunk(finish="stop"),
        ),
        headers=SSE,
    )
    assert _speech(await _say(hass)) == "It is sunny in Dallas."


async def test_stream_option_off_uses_json(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """With streaming off the request asks for one JSON reply."""
    await _setup(hass, aioclient_mock, {CONF_STREAM: False})
    aioclient_mock.post(CHAT, json=reply("Plain."))
    assert _speech(await _say(hass)) == "Plain."
    assert aioclient_mock.mock_calls[-1][2]["stream"] is False


async def test_cleanup_off_passes_raw(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """With cleanup off, streamed text is passed on as is."""
    await _setup(hass, aioclient_mock, {CONF_VOICE_CLEANUP: False})
    aioclient_mock.post(CHAT, text=stream(chunk("**a**"), chunk(" b"), chunk(finish="stop")), headers=SSE)
    assert _speech(await _say(hass)) == "**a** b"


def test_chunker_sentences_and_code() -> None:
    """Sentences come out whole; an open code fence is held back and then dropped."""
    c = VoiceChunker(cleanup=True)
    assert c.feed("Version 3.5 is") == ""
    assert c.feed(" out. Next") == "Version 3.5 is out."
    assert c.feed(" run ```ls -la. now") == ""
    assert c.feed(" ok``` then. ") == "Next run then."
    assert c.flush() == ""
    assert c.feed("## Steps\n\n- one\n- two") == "Steps."
    assert c.flush() == "one. two"


@pytest.mark.parametrize(
    ("chunks", "expected"),
    [
        (["```python\n# why? ", "this is code\n```\n", "The answer is here."], "The answer is here."),
        (["```python\n# لماذا؟ ", "هذا كود\n```\n", "الجواب هنا."], "الجواب هنا."),
        (
            ["[Did you know? ", "Read more](https://example.org/a) ", "The answer is here."],
            "Did you know? Read more The answer is here.",
        ),
        (
            ["[هل تعلم؟ ", "اقرأ المزيد](https://example.org/a) ", "الجواب هنا."],
            "هل تعلم؟ اقرأ المزيد الجواب هنا.",
        ),
        (["[Why? Read on]", "(https://example.org/a_(b)", "c) now."], "Why? Read on now."),
        (["![A cat? ", "Yes](https://example.org/cat.png) ", "Cute."], "A cat? Yes Cute."),
    ],
)
def test_chunker_keeps_markdown_whole(chunks: list[str], expected: str) -> None:
    """A sentence end inside a code fence or a link does not cut it in two."""
    c = VoiceChunker(cleanup=True)
    assert c.feed("Before. " + chunks[0]) == "Before."
    pieces = [c.feed(chunk) for chunk in chunks[1:]] + [c.flush()]
    assert " ".join(filter(None, pieces)) == expected
    assert clean_for_voice("".join(chunks)) == expected


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("[Really? Yes] it is. ", "[Really? Yes] it is."),
        ("The range is [0, 1).\n\nThat is all. ", "The range is [0, 1). That is all."),
        (
            "The range is [0, 1). " + "It goes on. " * 50,
            "The range is [0, 1). " + "It goes on. " * 49 + "It goes on.",
        ),
    ],
)
def test_chunker_bracket_that_is_no_link(text: str, spoken: str) -> None:
    """A "[" that never becomes a link does not hold back the rest of the reply."""
    assert VoiceChunker(cleanup=True).feed(text) == spoken


@pytest.mark.parametrize("size", [1, 1000])
def test_chunker_link_after_bracket_and_blank_line(size: int) -> None:
    """A "[" that is no link does not swallow a link in the next paragraph, however the text arrives."""
    text = "The range is [0, 1).\n\n[Read more](https://example.org) now. "
    c = VoiceChunker(cleanup=True)
    pieces = [c.feed(text[i : i + size]) for i in range(0, len(text), size)]
    assert " ".join(filter(None, pieces)) == "The range is [0, 1). Read more now."
    assert c.flush() == ""


@pytest.mark.parametrize("text", ["[" * 50_000, ")" + "[a](b(c)" * 6_000], ids=["labels", "destinations"])
def test_chunker_many_brackets_stay_fast(text: str) -> None:
    """Brackets that never become a link do not make each one read the rest again (that took seconds)."""
    c = VoiceChunker(cleanup=True)
    start = time.perf_counter()
    assert c.feed(text) == ""
    assert c.flush() == text
    assert time.perf_counter() - start < 1


def test_chunker_image_across_blank_line() -> None:
    """The stream and the cleanup agree that an image ends at a blank line."""
    text = "![alt](foo\n\nbar) done."
    c = VoiceChunker(cleanup=True)
    assert f"{c.feed(text)} {c.flush()}" == clean_for_voice(text) == "![alt](foo. bar) done."


def test_chunker_open_bracket_limit() -> None:
    """An open "[" holds text back while up to 500 characters follow it, not longer."""
    c = VoiceChunker(cleanup=True)
    assert c.feed("[Why? " + "x" * 495) == ""
    assert c.feed("x") == "[Why?"


async def test_sentences_end_with_blank_line(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Each spoken sentence ends with a blank line, so Piper speaks it at once instead of waiting for the next."""
    await _setup(hass, aioclient_mock)
    aioclient_mock.post(CHAT, text=stream(chunk("One. "), chunk("Two."), chunk(finish="stop")), headers=SSE)
    result = await _say(hass)
    texts = [
        c.content for c in _log(hass, result) if isinstance(c, conversation.AssistantContent) and c.content
    ]
    assert "".join(texts) == "One.\n\nTwo.\n\n"


async def test_name_swap_option(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Spoken replies avoid the assistant's name by default; the option turns that off."""
    entry = await _setup(hass, aioclient_mock)
    aioclient_mock.post(CHAT, text=stream(chunk("Hermes is ready. "), chunk(finish="stop")), headers=SSE)
    assert _speech(await _say(hass)) == "The agent is ready."
    hass.config_entries.async_update_entry(entry, options={**entry.options, "avoid_name": False})
    await hass.async_block_till_done()
    assert _speech(await _say(hass)) == "Hermes is ready."


async def test_wake_names_option_streamed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Streamed sentences go through the wake_names option too."""
    await _setup(hass, aioclient_mock, {"wake_names": "Alfred\nKanye = Ye"})
    aioclient_mock.post(
        CHAT,
        text=stream(chunk("Say hey Alfred. "), chunk("Playing Kanye now."), chunk(finish="stop")),
        headers=SSE,
    )
    assert _speech(await _say(hass)) == "Say the wake word. Playing Ye now."


@pytest.mark.parametrize("ending", ["malformed", "empty"])
async def test_unfinished_tool_is_closed(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, ending: str
) -> None:
    """A stream that breaks while a tool runs: the tool gets a failed result, and the spoken line is a message
    of its own (a malformed frame, or the stream ending with no reply at all)."""
    await _setup(hass, aioclient_mock)
    last = 'data: {"choices": "bad"}\n\n' if ending == "malformed" else chunk(finish="stop")
    aioclient_mock.post(CHAT, text=stream(tool("c1", "running"), last), headers=SSE)
    result = await _say(hass)
    assert _speech(result) == DEFAULT_FALLBACK_MESSAGE
    *_, call, closed, spoken = _log(hass, result)
    assert isinstance(call, conversation.AssistantContent)
    assert [t.id for t in call.tool_calls or []] == ["c1"]
    assert (call.content or "").strip() == DEFAULT_WORKING_PHRASE
    assert isinstance(closed, conversation.ToolResultContent)
    assert closed.tool_call_id == "c1"
    assert closed.result == llm.ToolResult(data={"status": "not finished"}, error=True)
    assert isinstance(spoken, conversation.AssistantContent)
    assert " ".join((spoken.content or "").split()) == DEFAULT_FALLBACK_MESSAGE
