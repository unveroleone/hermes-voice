"""Voice cleanup."""

from __future__ import annotations

import pytest

from custom_components.hermes_voice.cleanup import clean_for_voice


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("", ""),
        ("Plain sentence.", "Plain sentence."),
        ("**bold** and *italic* and __under__ and ~~gone~~", "bold and italic and under and gone"),
        ("# Title\nBody text", "Title. Body text"),
        ("Run `ls -la` now", "Run ls -la now"),
        ("Here:\n```python\nprint('x')\n```\nDone.", "Here: Done."),
        ("Unclosed fence ```code that never ends", "Unclosed fence"),
        ("See https://example.com/a?b=c.", "See link."),
        ("Visit www.example.org today", "Visit link today"),
        ("Read [the docs](https://x.y/z) first", "Read the docs first"),
        ("The range is [0, 1).\n\n[Read more](https://x.y/z) now.", "The range is [0, 1). Read more now."),
        ("[one [two](https://x.y/(z)) and [] [three](https://x.y)", "one [two and [] three"),
        ("[a](bad [b](x)", "[a](bad b"),
        ("![a cat](http://img/cat.png)", "a cat"),
        ("Look![0, 1).\n\n[Read more](https://x.y/z) now.", "Look![0, 1). Read more now."),
        ("Great job 🎉🚀 captain 👍🏽!", "Great job captain!"),
        ("Flag 🇺🇸 here", "Flag here"),
        ("- one\n- two\n3. three", "one. two. three"),
        ("> quoted line", "quoted line"),
        ("| a | b |\n|---|---|\n| 1 | 2 |", "a, b. 1, 2"),
        ("too    many\t\tspaces\n\n\nand lines", "too many spaces. and lines"),
        ("<b>html</b> tags", "html tags"),
        ("Line one\n\n---\n\nLine two", "Line one. Line two"),
        ("Ends with question?\nNext", "Ends with question? Next"),
        ("The tool_call_id is file_name_here.", "The tool_call_id is file_name_here."),
        ("Set X_Hermes_Session and a_b_c_d.", "Set X_Hermes_Session and a_b_c_d."),
        ("say _italic_ now", "say italic now"),
        ("use __init__ here", "use init here"),
        ("هل يعمل النظام ؟\nنعم", "هل يعمل النظام؟ نعم"),
    ],
)
def test_clean_for_voice(raw: str, expected: str) -> None:
    """Each markdown/emoji/url form is removed or spoken sensibly."""
    assert clean_for_voice(raw) == expected


def test_only_code_returns_empty() -> None:
    """Pure code yields empty text (the entity then falls back to the raw stripped text)."""
    assert clean_for_voice("```\nx=1\n```") == ""


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("The latest Hermes Agent release is 0.23.", "The latest agent release is 0.23."),
        ("Ask the Hermes profile.", "Ask the agent profile."),
        ("Hermes can search the web.", "The agent can search the web."),
        ("Say Hey Hermes to start.", "Say the wake word to start."),
        ("This is Hermes Voice.", "This is the voice setup."),
        ("Hermes' tools and Hermes\u2019s memory.", "The agent's tools and the agent's memory."),
        ("Thermes and Hermesian stay.", "Thermes and Hermesian stay."),
        ("وكيل هيرميس جاهز الآن.", "الوكيل جاهز الآن."),
        ("الوكيل هيرميس جاهز.", "الوكيل جاهز."),
        ("هيرمس هنا.", "الوكيل هنا."),
        ("هِيرْمِس", "الوكيل"),
        ("هيرمسَات", "هيرمسَات"),
        ("الْوَكِيل هِيرْمِسُ؟", "الوكيل؟"),
        ("الهرمسية قديمة.", "الهرمسية قديمة."),
    ],
)
def test_wake_word_not_spoken(text: str, spoken: str) -> None:
    """The speaker must not say its own wake word: it would wake itself (microWakeWord on an Echo)."""
    assert clean_for_voice(text) == spoken


def test_name_swap_can_be_off() -> None:
    assert clean_for_voice("Hermes is ready.", unsay_name=False) == "Hermes is ready."


WAKE_NAMES = "Alfred\nKanye West = Ye\nKanye = Ye\n\n  "


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("Say hey Alfred when you need me.", "Say the wake word when you need me."),
        ("OK, Alfred, here it is.", "The wake word, here it is."),
        ("Okay Alfred is my name.", "The wake word is my name."),
        ("Alfred is ready.", "Alfred is ready."),
        ("Playing Kanye West, then more Kanye.", "Playing Ye, then more Ye."),
        ("Hey Kanye works too.", "The wake word works too."),
        ("Kanyes and Alfredo stay.", "Kanyes and Alfredo stay."),
        ("Hermes plays Kanye.", "The agent plays Ye."),
    ],
)
def test_wake_names_not_spoken(text: str, spoken: str) -> None:
    """The wake_names option: wake phrases always, bare names only with "= word"; blank lines are skipped."""
    assert clean_for_voice(text, wake_names=WAKE_NAMES) == spoken


def test_wake_names_need_avoid_name() -> None:
    """With "Don't say the name aloud" off, the names stay."""
    assert clean_for_voice("Hey Alfred, play Kanye.", False, WAKE_NAMES) == "Hey Alfred, play Kanye."


def test_wake_names_backslash_is_text() -> None:
    """A backslash in the spoken word is kept as text, not read as a regex group reference."""
    assert clean_for_voice("Play Kanye.", wake_names="Kanye = Y\\1e") == "Play Y\\1e."


def test_wake_names_ending_in_punctuation() -> None:
    """A name that ends in a full stop is still found."""
    assert clean_for_voice("Ask Dr. Who.", wake_names="Dr. = the doctor") == "Ask the doctor Who."
