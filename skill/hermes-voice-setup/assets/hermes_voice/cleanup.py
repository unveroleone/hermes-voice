"""Turn agent text into something a TTS engine can read aloud."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
import re

_CODE_FENCE = re.compile(r"```.*?(```|$)", re.DOTALL)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_MD_IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\((?:[^()]|\([^)]*\))*\)")
_MD_LINK_FLAT = re.compile(r"\[([^\]]+)\]\([^()]*\)")  # no parentheses in the destination
_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]]+[^\s<>()\[\].,;:!?'\"]", re.IGNORECASE)
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*")
_QUOTE = re.compile(r"^\s{0,3}>\s?")
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d+[.)])\s+")
_HR = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
# A single underscore is emphasis only at a word boundary. Inside an identifier
# (`tool_call_id`, `file_name_here`) it is not markdown; stripping it speaks
# "toolcallid", which a TTS engine cannot recover. `__bold__` still counts.
_EMPHASIS = re.compile(
    r"(\*\*|~~)(?=\S)(.+?)(?<=\S)\1"
    r"|(__)(?=\S)(.+?)(?<=\S)__"
    r"|(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])"
    r"|(?<![\w_])_(?=\S)(.+?)(?<=\S)_(?![\w_])"
)
_HTML_TAG = re.compile(r"</?[A-Za-z][^>]*>")
_EMOJI = re.compile(
    "["
    "\U0001f000-\U0001faff"  # pictographs, emoticons, transport, symbols & pictographs ext.
    "\U00002600-\U000027bf"  # misc symbols, dingbats
    "\U0001f1e6-\U0001f1ff"  # flags
    "\U00002b00-\U00002bff"  # arrows / stars
    "\U0000fe0f\U0000200d\U000020e3"  # variation selector, ZWJ, keycap
    "]+"
)
_SPACES = re.compile("[ \t\u00a0]+")
_BLANK_LINE = re.compile(r"(\n\s*\n)")  # a group, so that split() keeps it


def _strip_emphasis(match: re.Match[str]) -> str:
    """Inner text of one emphasis match. The alternatives capture it in different groups."""
    return next(g for g in (match.group(2), match.group(4), match.group(5), match.group(6)) if g is not None)


def _replace_links(paragraph: str, replace: Callable[[re.Match[str]], str]) -> str:
    """_MD_LINK.sub() for one paragraph (no link goes across a blank line), in time that grows with its length.

    The pattern alone tries every "[" up to the end of the text. Two things save that:
    - When the first "[" before a "]" starts no link, the others before it do not either: they end at the
      same "]".
    - When a destination never closes, a later one with a "(" in it does not either: from the ")" after that
      "(" on, both read the same text.
    """
    out: list[str] = []
    done = pos = 0
    link = _MD_LINK
    while (start := paragraph.find("[", pos)) >= 0 and (end := paragraph.find("]", start)) >= 0:
        pos = end + 1
        if match := link.match(paragraph, start):
            out += paragraph[done:start], replace(match)
            done = pos = match.end()
        elif end > start + 1 and paragraph.startswith("(", pos):
            link = _MD_LINK_FLAT
    return "".join(out) + paragraph[done:]


def _table_row(line: str) -> str | None:
    stripped = line.strip()
    if stripped.count("|") >= 2:
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        cells = [c for c in cells if c]
        return ", ".join(cells) if cells else None
    return None


def clean_for_voice(text: str, unsay_name: bool = True, wake_names: str = "") -> str:
    """Strip markdown, code, URLs, emoji and tables; collapse whitespace.

    Code blocks are dropped (they cannot be read aloud). URLs become the word "link"
    (a markdown link keeps its label). Table rows become comma-separated sentences.
    """
    if not text:
        return ""
    text = text.replace("\r\n", "\n")
    text = _CODE_FENCE.sub(" ", text)
    # Paragraph by paragraph, as VoiceChunker cuts: no image or link goes across a blank line.
    text = "".join(
        _replace_links(_MD_IMAGE.sub(lambda m: m.group(1), part), lambda m: m.group(1))
        for part in _BLANK_LINE.split(text)
    )
    text = _URL.sub("link", text)
    text = _INLINE_CODE.sub(lambda m: m.group(1), text)
    text = _HTML_TAG.sub("", text)

    sentences: list[str] = []
    for raw in text.split("\n"):
        line = raw.strip()
        if not line or _TABLE_SEP.match(line) or _HR.match(line):
            sentences.append("")
            continue
        row = _table_row(line)
        if row is not None:
            line = row
        line = _HEADING.sub("", line)
        line = _QUOTE.sub("", line)
        line = _BULLET.sub("", line)
        sentences.append(line)

    # Join lines: blank lines / list items become sentence breaks.
    out: list[str] = []
    for line in sentences:
        if not line:
            continue
        if out and out[-1][-1:] not in ".!?:;,؟؛،":
            out[-1] += "."
        out.append(line)
    text = " ".join(out)

    for _ in range(2):  # nested emphasis
        text = _EMPHASIS.sub(_strip_emphasis, text)
    text = _EMOJI.sub("", text)
    text = text.replace("|", " ")
    text = _SPACES.sub(" ", text)
    text = re.sub(r"\s+([.,!?;:؟؛،])", r"\1", text)
    text = re.sub(r"([.!?؟])\.+", r"\1", text)
    return unsay_wake_word(text.strip(), wake_names) if unsay_name else text.strip()


# Python's \w excludes Arabic vowel marks. Allow them after letters in a name,
# but never treat them as a word boundary or strip them from unrelated words.
_ARABIC_MARKS = r"\u0610-\u061a\u064b-\u065f\u0670"


def _vocalized(word: str) -> str:
    return "".join(f"{letter}[{_ARABIC_MARKS}]*" for letter in word)


_ARABIC_NAMES = "|".join(map(_vocalized, ("هيرميس", "هيرمس", "هرمس")))
_ARABIC_WAKE_WORD = re.compile(
    rf"(?<![\w{_ARABIC_MARKS}])(?:{_vocalized('ال')})?(?:{_vocalized('وكيل')}\s+)?"
    rf"(?:{_ARABIC_NAMES})(?![\w{_ARABIC_MARKS}])"
)


# The wake word's name, said aloud by the speaker itself, wakes it: microWakeWord on an Echo (echo-dot-assist)
# keeps listening while the Echo speaks and has no echo suppression for its own voice. Seen on an Echo Show 5:
# "...the latest Hermes Agent release..." started a new turn in the middle of the reply. The spoken text says
# something else; the screen keeps the real words.
_NAME_SWAPS = (
    (re.compile(r"\b(?:hey|okay|ok) hermes\b", re.IGNORECASE), "the wake word"),
    (re.compile(r"\bhermes voice\b", re.IGNORECASE), "the voice setup"),
    # after "the", "latest", ... just "agent": "the latest Hermes Agent release" -> "the latest agent release"
    (
        re.compile(
            r"\b(the|this|that|a|an|latest|newest|new|old|your|my|our)\s+hermes(?:\s+agent)?\b", re.IGNORECASE
        ),
        r"\1 agent",
    ),
    (re.compile(r"\bhermes agent\b", re.IGNORECASE), "the agent"),
    (re.compile(r"\bhermes(?:['\u2019]s|['\u2019])", re.IGNORECASE), "the agent's"),
    (re.compile(r"\bhermes\b", re.IGNORECASE), "the agent"),
    # Arabic: "Hermes", "agent Hermes" and "the agent Hermes" become "the agent". Whole words only, so a
    # longer word that contains the name is left alone.
    (_ARABIC_WAKE_WORD, "الوكيل"),
)


@lru_cache(maxsize=8)
def wake_name_swaps(wake_names: str) -> tuple[tuple[re.Pattern[str], str], ...]:
    """Swaps for the wake_names option: one name per line, "Alfred" or "Kanye = Ye".

    "Hey <name>" (or "OK", "okay", "yo") becomes "the wake word". A line with "= word" also replaces the bare
    name, for a wake word whose name comes up in replies ("Hey Kanye" on a speaker that plays Kanye West).
    Lines are applied in order, so "Kanye West = Ye" goes before "Kanye = Ye".
    """
    swaps: list[tuple[re.Pattern[str], str]] = []
    for line in (wake_names or "").splitlines():
        name, _, spoken = line.partition("=")
        words = name.split()
        if not words:
            continue
        name_re = r"\s+".join(re.escape(w) for w in words)
        # (?<!\w) and (?!\w) rather than \b: a name may end in a full stop ("Dr.").
        swaps.append(
            (re.compile(rf"\b(?:hey|okay|ok|yo),?\s+{name_re}(?!\w)", re.IGNORECASE), "the wake word")
        )
        if spoken.strip():
            bare = re.compile(rf"(?<!\w){name_re}(?!\w)", re.IGNORECASE)
            swaps.append((bare, spoken.strip().replace("\\", "\\\\")))
    return tuple(swaps)


def unsay_wake_word(text: str, wake_names: str = "") -> str:
    """Replace the assistant's own name, and the wake_names option's names, in text that will be spoken."""
    for pattern, spoken in (*wake_name_swaps(wake_names), *_NAME_SWAPS):
        text = pattern.sub(spoken, text)
    # "the agent" at the start of a sentence gets its capital back.
    return re.sub(
        r"(^|[.!?؟]\s+)(the (?:agent|voice setup|wake word))",
        lambda m: m.group(1) + m.group(2)[0].upper() + m.group(2)[1:],
        text,
    )


# Sentence ends. Single line breaks are left to clean_for_voice, which joins list items and
# table rows into sentences.
_SENTENCE_END = re.compile(r"[.!?؟](?=\s)")

# A link whose end has not arrived yet: "[label", "[label]" or "[label](destination". Most "[" never become a
# link, so one holds text back only until a blank line, or for _OPEN_LINK_MAX characters after it.
_OPEN_LINK = re.compile(r"\[[^\]]*(?:\](?:\((?:[^()]|\([^)]*\))*(?:\([^)]*)?)?)?\Z")
_OPEN_LINK_MAX = 500


def _mask(match: re.Match[str]) -> str:
    """Same length, no sentence ends: positions in the masked text still fit the original."""
    return "x" * len(match.group())


class VoiceChunker:
    """Collect streamed text and hand it on in whole sentences.

    TTS gets complete sentences, and markdown is cleaned per sentence. Pieces carry no
    surrounding spaces; the caller joins them. A code fence or a link is never cut in two, since
    the cleanup only knows whole ones: text inside an open one is held back until it closes. With
    cleanup off, text is passed on unchanged as it arrives.
    """

    def __init__(self, cleanup: bool, unsay_name: bool = True, wake_names: str = "") -> None:
        """Initialize."""
        self._cleanup = cleanup
        self._unsay_name = unsay_name
        self._wake_names = wake_names
        self._buf = ""

    def _emit(self, text: str) -> str:
        cleaned = clean_for_voice(text, self._unsay_name, self._wake_names)
        if cleaned and text.rstrip(" \t").endswith("\n") and cleaned[-1] not in ".!?:;,؟؛،":
            cleaned += "."  # a heading or list item before a paragraph break
        return cleaned

    def feed(self, text: str) -> str:
        """Add streamed text; return what is ready to be spoken ('' if nothing yet)."""
        if not self._cleanup:
            return text
        self._buf += text
        searchable = _CODE_FENCE.sub(_mask, self._buf)
        # A blank line ends every link: all before the last one is ready, and only the rest can hold a link.
        cut = 0
        for match in _BLANK_LINE.finditer(searchable):
            cut = match.end()
        last = _replace_links(searchable[cut:], _mask)
        tail = max(0, len(last) - _OPEN_LINK_MAX - 1)
        last = last[:tail] + _OPEN_LINK.sub(_mask, last[tail:])
        paragraph = cut
        for match in _SENTENCE_END.finditer(last):
            cut = paragraph + match.end()
        if not cut:
            return ""
        ready, self._buf = self._buf[:cut], self._buf[cut:].lstrip(" ")
        return self._emit(ready)

    def flush(self) -> str:
        """Return whatever is left."""
        ready, self._buf = self._buf, ""
        return self._emit(ready)
