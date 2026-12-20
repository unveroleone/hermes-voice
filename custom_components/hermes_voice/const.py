"""Constants for Hermes Voice."""

from __future__ import annotations

import logging
from typing import Final

DOMAIN: Final = "hermes_voice"
LOGGER = logging.getLogger(__package__)

CONF_BASE_URL: Final = "base_url"
CONF_API_KEY: Final = "api_key"
CONF_DISPLAY_NAME: Final = "display_name"
CONF_MODEL: Final = "model"

CONF_SESSION_MODE: Final = "session_mode"
CONF_IDLE_RESET_MINUTES: Final = "idle_reset_minutes"
CONF_USER_KEY: Final = "user_key"
CONF_VOICE_CLEANUP: Final = "voice_cleanup"
CONF_VOICE_INSTRUCTION: Final = "voice_instruction"
CONF_FALLBACK_MESSAGE: Final = "fallback_message"
CONF_TIMEOUT_MESSAGE: Final = "timeout_message"
CONF_TIMEOUT: Final = "timeout"
CONF_STREAM: Final = "stream"
CONF_WORKING_PHRASE: Final = "working_phrase"
CONF_SEND_TIME: Final = "send_time"
CONF_AVOID_NAME: Final = "avoid_name"
CONF_SCREEN_ACTIVITY: Final = "screen_activity"
CONF_ACTIVITY_PORT: Final = "activity_port"
CONF_IGNORE_OVERHEARD: Final = "ignore_overheard"
CONF_SEND_WEATHER: Final = "send_weather"
CONF_WEATHER_ENTITY: Final = "weather_entity"
CONF_WAKE_NAMES: Final = "wake_names"
CONF_CUT_OFF_PHRASE: Final = "cut_off_phrase"

SESSION_PER_CONVERSATION: Final = "per_conversation"
SESSION_PER_DEVICE: Final = "per_device"
SESSION_MODES: Final = [SESSION_PER_CONVERSATION, SESSION_PER_DEVICE]

# What the Hermes screen shows of Hermes' background work (skill/.../screen_activity.py serves it).
ACTIVITY_OFF: Final = "off"
ACTIVITY_PROFILE: Final = "profile"  # tasks assigned to this entry's profile
ACTIVITY_ALL: Final = "all"  # every profile's tasks: opt-in
ACTIVITY_SCOPES: Final = [ACTIVITY_OFF, ACTIVITY_PROFILE, ACTIVITY_ALL]

DEFAULT_DISPLAY_NAME: Final = "Hermes"
DEFAULT_SESSION_MODE: Final = SESSION_PER_CONVERSATION
DEFAULT_IDLE_RESET_MINUTES: Final = 30
DEFAULT_USER_KEY: Final = ""
DEFAULT_VOICE_CLEANUP: Final = True
DEFAULT_VOICE_INSTRUCTION: Final = (
    "You are being heard through a voice speaker: answer in one to three short "
    "spoken sentences, without lists, markdown, links or emoji."
)
DEFAULT_FALLBACK_MESSAGE: Final = "I can't reach my brain right now, try again in a minute."
# Spoken when the turn took longer than the configured timeout. Deliberately different from the
# default above so a timeout is not mistaken for a provider failure: it is the assistant being slow.
DEFAULT_TIMEOUT_MESSAGE: Final = "That is taking longer than usual. Ask me again in a moment."
DEFAULT_TIMEOUT: Final = 30
DEFAULT_STREAM: Final = True
# Spoken when Hermes starts a tool (web search, ...) before it has said anything.
DEFAULT_WORKING_PHRASE: Final = "One moment."
# Hermes has no clock: tell it Home Assistant's local date and time on every turn.
DEFAULT_SEND_TIME: Final = True
# Replies do not say the assistant's name aloud: an Echo with microWakeWord hears itself and wakes.
DEFAULT_AVOID_NAME: Final = True
DEFAULT_SCREEN_ACTIVITY: Final = ACTIVITY_PROFILE
DEFAULT_ACTIVITY_PORT: Final = 8660
# A speaker that wakes by mistake (song lyrics, the TV, a meeting) sends words that were not meant for Hermes.
# With this on, the voice instruction asks Hermes to answer exactly NOT_FOR_ME then, and that reply is never
# spoken: Home Assistant skips text-to-speech for an empty reply and does not listen again.
DEFAULT_IGNORE_OVERHEARD: Final = False
# Home Assistant's weather, added to a turn whose words ask for it or depend on it ("do I need a jacket?").
DEFAULT_SEND_WEATHER: Final = True
DEFAULT_WEATHER_ENTITY: Final = ""  # empty: the first weather entity by entity id
# More names the speaker must not say aloud (its other wake words), one per line: "Alfred" or "Kanye = Ye".
DEFAULT_WAKE_NAMES: Final = ""
# Said when the words ran into Home Assistant's listening limit (listen.py) in a conversation that is already
# going: the speaker listens again and the two parts go to Hermes as one message. Right after a wake word, and
# when this is empty, the cut-off words go to Hermes as they are, with the note.
DEFAULT_CUT_OFF_PHRASE: Final = "Go on."
NOT_FOR_ME: Final = "[not for me]"
OVERHEARD_INSTRUCTION: Final = (
    "The speaker sometimes wakes by mistake. If the words were not meant for you (song lyrics, a TV, "
    f"people talking to each other in any language, a meeting, a fragment), reply with exactly {NOT_FOR_ME} and "
    "nothing else, and use no tools. If you cannot tell what was asked, that is also "
    f"{NOT_FOR_ME}, unless the user is answering a question you just asked."
)

DEFAULT_OPTIONS: Final = {
    CONF_SESSION_MODE: DEFAULT_SESSION_MODE,
    CONF_IDLE_RESET_MINUTES: DEFAULT_IDLE_RESET_MINUTES,
    CONF_USER_KEY: DEFAULT_USER_KEY,
    CONF_VOICE_CLEANUP: DEFAULT_VOICE_CLEANUP,
    CONF_VOICE_INSTRUCTION: DEFAULT_VOICE_INSTRUCTION,
    CONF_FALLBACK_MESSAGE: DEFAULT_FALLBACK_MESSAGE,
    CONF_TIMEOUT_MESSAGE: DEFAULT_TIMEOUT_MESSAGE,
    CONF_TIMEOUT: DEFAULT_TIMEOUT,
    CONF_STREAM: DEFAULT_STREAM,
    CONF_WORKING_PHRASE: DEFAULT_WORKING_PHRASE,
    CONF_SEND_TIME: DEFAULT_SEND_TIME,
    CONF_AVOID_NAME: DEFAULT_AVOID_NAME,
    CONF_SCREEN_ACTIVITY: DEFAULT_SCREEN_ACTIVITY,
    CONF_ACTIVITY_PORT: DEFAULT_ACTIVITY_PORT,
    CONF_IGNORE_OVERHEARD: DEFAULT_IGNORE_OVERHEARD,
    CONF_SEND_WEATHER: DEFAULT_SEND_WEATHER,
    CONF_WEATHER_ENTITY: DEFAULT_WEATHER_ENTITY,
    CONF_WAKE_NAMES: DEFAULT_WAKE_NAMES,
    CONF_CUT_OFF_PHRASE: DEFAULT_CUT_OFF_PHRASE,
}

# Hermes API server headers (hermes-agent gateway/platforms/api_server_openai_routes.py).
HEADER_SESSION_ID: Final = "X-Hermes-Session-Id"
HEADER_SESSION_KEY: Final = "X-Hermes-Session-Key"
HEADER_COMPLETED: Final = "X-Hermes-Completed"
HEADER_ERROR: Final = "X-Hermes-Error"
MAX_HEADER_LEN: Final = 256

STORAGE_VERSION: Final = 1
STORAGE_KEY_PREFIX: Final = "hermes_voice.device_windows"
