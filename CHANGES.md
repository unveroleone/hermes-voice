# Changelog

## Unreleased

- "Go on." is said only in a conversation that is already going (an answer, or a question the speaker asked
  first). Right after a wake word, cut-off words go to Hermes with their note instead: a wake word that fired
  on the TV ran into the 30 second limit and made the speaker say "Go on." to the film and listen again.
- "No video" turns the camera off; it used to turn video mode on. "No camera" and "no more video chat" work too
  (from upstream [0.3.0](https://github.com/majorminorlabs/hermes-voice/releases/tag/v0.3.0)). "No, keep the
  camera on" still keeps it on.
- A gateway error whose message is not text speaks the fallback instead of breaking the turn (from upstream
  0.3.0).
- The setup script stops before it copies anything when it cannot read Home Assistant's version, instead of
  warning and going on (from upstream 0.3.0).
- A sentence end inside a code block or a link no longer cuts it in two while a reply streams. The speaker read
  the code aloud and dropped the answer after it, or said a link's brackets.
- A lone "[" (as in "[0, 1)") no longer swallows a link in a later paragraph, and a reply with many brackets
  that never close no longer slows the cleanup down.
- The Arabic name is replaced when it is written with vowel marks too, and a longer word that starts with it and
  has them stays whole (from upstream [PR 18](https://github.com/majorminorlabs/hermes-voice/pull/18)).
- Voice PE firmware on package 26.12.0, which sends Home Assistant the audio before each wake word for
  `voice_support` verification. The wake words start again right after a refused wake word, and a new
  `set_wake_word_cutoff` action changes a wake word's cutoff without flashing.
- The "Stay quiet on overheard speech" instruction also covers people talking in any language, and words
  where it cannot tell what was asked, unless the user is answering the speaker's own question.
- Docs: the Echo guide lists echo-dot-assist's three new models in progress (Echo 4th gen, Echo Dot 4th gen,
  Echo Dot 5th gen), and its links point at echo-dot-assist's new wiki instead of the old guide.
- Docs: echo-dot-assist deprecated its built-in microWakeWord engine. The "Hey Hermes" steps say how to load
  the model into its microWakeWord plugin instead (not yet tested by this project).

## 0.3.1 — 2026-12-13

- Home Assistant listens up to 30 seconds to one question instead of 15. Its limit is fixed in
  `assist_pipeline` with no setting, so the integration raises it when it is set up; silence still ends a
  question as before. If a later Home Assistant moves or changes the limit, it is left alone and the log
  says so.
- New option "Said when a question is cut off" ("Go on."): when the speech-to-text server ends a transcript
  with `[cut off ...]`, the speaker says it, listens again and sends both parts to Hermes as one question.
  A second cut goes to Hermes with its note. Empty: the cut-off words go to Hermes as they are.
- A stream that breaks during a tool call no longer leaves a tool call without a result in the chat log:
  each open tool gets a failed result before the fallback line ([#1](https://github.com/unveroleone/hermes-voice/issues/1)).

## 0.3.0 — 2026-12-11

The first release of this standalone repository, which continues
[majorminorlabs/hermes-voice](https://github.com/majorminorlabs/hermes-voice) with its open pull requests and
the changes from a Home Assistant Voice PE that runs it every day.

- Guide for the Home Assistant Voice PE with two own wake words and two personas
  ([devices/voice-pe](devices/voice-pe/README.md)), with its firmware config and the numbers from a real room.
- Wake word training for any phrase: `--wake-word`, `--near-miss`, `--my-negatives` (your own clips of another
  phrase as negatives) and `--my-voice-weight` in `wakeword/pipeline.py`.
- From the upstream pull requests, reviewed and fixed where needed (thanks to their authors):
  - replies whose content is a list of parts are spoken (upstream [PR 14](https://github.com/majorminorlabs/hermes-voice/pull/14) by [Sanjays2402](https://github.com/Sanjays2402), fixes [issue 13](https://github.com/majorminorlabs/hermes-voice/issues/13));
  - malformed gateway replies become a spoken error instead of a crash (upstream [PR 10](https://github.com/majorminorlabs/hermes-voice/pull/10) by [Sanjays2402](https://github.com/Sanjays2402), fixes [issue 9](https://github.com/majorminorlabs/hermes-voice/issues/9));
  - snake_case stays whole in speech, and a fallback follows a tool that ends the turn (upstream [PR 12](https://github.com/majorminorlabs/hermes-voice/pull/12) by [iamdrupadh](https://github.com/iamdrupadh));
  - "no more video" turns the camera off (upstream [PR 16](https://github.com/majorminorlabs/hermes-voice/pull/16) by [Sanjays2402](https://github.com/Sanjays2402), fixes [issue 15](https://github.com/majorminorlabs/hermes-voice/issues/15));
  - a separate line for timeouts, empty or unset falls back to the fallback (upstream [PR 17](https://github.com/majorminorlabs/hermes-voice/pull/17) by [wahidsaleemi](https://github.com/wahidsaleemi));
  - Arabic punctuation and the Arabic name in spoken replies (upstream [PR 18](https://github.com/majorminorlabs/hermes-voice/pull/18) by [mlubbad](https://github.com/mlubbad));
  - the Home Assistant 2026.10 check in the setup script (upstream [PR 8](https://github.com/majorminorlabs/hermes-voice/pull/8) by [skidder](https://github.com/skidder), fixes [issue 7](https://github.com/majorminorlabs/hermes-voice/issues/7)).
- New option "Other names not to say aloud": the speaker's other wake words, one per line. "Hey Alfred" in
  a reply becomes "the wake word"; "Kanye = Ye" also replaces the bare name, for a wake word whose name comes
  up in replies.
- Weather note: when the words ask about the weather or depend on it ("do I need a jacket?", "good morning";
  English, German and Italian words), the turn gets the weather now, today and tomorrow from Home Assistant's
  weather entity, so Hermes needs no tool steps for it. Options "Tell Hermes the weather when it is asked
  about" (on) and "Weather entity" (empty: the first one). The forecast call waits at most 2 seconds.
- New option "Stay quiet on overheard speech" (off by default): for a speaker that wakes by mistake on song
  lyrics, the TV or a meeting. Hermes is asked to answer exactly `[not for me]` when the words were clearly
  not meant for it; that reply is never spoken and the speaker does not listen again. The marker is honoured
  with the option off too, for profiles that carry the rule in their own SOUL.md.
- The speaker listens again when one of the reply's last two sentences is a question. Home Assistant only
  does that when the very last character is a question mark, and Hermes often adds a sentence after asking
  ("Which one? I can only switch one.").
- Several personas on one Hermes profile: one entry per gateway URL and display name, for example one per
  wake word on the same speaker. Each gets its own voice instruction, and when entries share a profile each
  keeps its own Hermes sessions ("ha-<name>-..."), so they never see each other's history. Single entries
  keep their session ids.
- Hermes Visual Memory is now also a native Hermes plugin (`extras/visual-memory`, `plugin.yaml`): the seven
  tools registered with Hermes, the service started inside Hermes on the first tool call, memory in Hermes's
  plugin data directory, the camera token read through Hermes. Vision goes through Hermes's own model routing
  (a "Visual memory" model slot that follows the user's vision model) or a local OpenAI-compatible server; the
  plugin never runs the Codex CLI. Passes `hermes plugins validate --install-deps` and `hermes plugins doctor`.
  The standalone service and MCP server work as before; `mcp` is now an optional extra (`.[mcp]`), since Hermes
  ships its own.
- Docs: Visual Memory's live test with a local model (qwen3.6 through Ollama): each problem found and its
  fix, what still works poorly (keys and small metal things), and where the time of an answer goes.

## 0.2.0 — 2026-11-09

- Hermes Visual Memory (`extras/visual-memory`): Hermes remembers what the Echo Show's camera saw and answers
  "what's in front of you?", "what changed?", "where did you last see …?" and "what was here earlier?",
  with before/after pictures on the Echo's screen. One picture a second is checked locally (quality,
  steadiness, real change; changed views are saved on the computer). The vision model looks only when
  visual memory is turned on, when the camera is uncovered, and when asked (with a local model, which costs
  nothing, also when the desk changes and settles). The first
  look finds the desk; only the desk is compared and tracked (people, chairs and the room behind are
  ignored), or the whole view on request. Vision by the user's Codex CLI or a local model on any
  OpenAI-compatible server (Ollama, LM Studio; `--local-model`).
  A covered camera is "may be obstructed", not "everything is gone"; an object that can't be seen is told
  apart as possibly hidden, gone from a visible spot, or just not re-detected. SQLite memory, retention and
  delete controls, off until turned on, a launchd service. Seven Hermes tools (MCP).
- Setup skill: an optional visual memory step (`vismem_setup.py`): installs the service in its own Python
  environment, starts it at login (launchd or systemd), connects the tools; `--check`, `--dry-run`,
  `--uninstall [--delete-data]`. Visual memory stays off until the user turns it on.
- Screen: a "Visual memory on" chip and the pictures Hermes shows; tool names for visual memory and agent tasks.
- Agent tasks (`extras/agent-tasks`): a read-only view of the other Hermes agents' task boards and schedules
  for a voice profile. Only list/show commands can run; nothing can be created, assigned or handed off.
- Faster replies on long conversations: the lines that change every turn (the local time, the open recipe,
  video mode) now go in a short bracketed note in front of the user's words instead of the system message.
  Hermes puts the system message ahead of the conversation history, so a changing clock there made the
  model re-read the whole history each turn. Prompt-cache reuse went from about 55% to about 97%.

- Hermes Eye (`devices/echo/eye-app`, [docs/eye.md](docs/eye.md)): the Echo Show's camera for a vision
  service on the LAN. A 21 KB app with no screen. It serves snapshots and MJPEG with a token, opens the
  camera only on request, shows a "● REC" badge while the camera is open, and answers "covered" for a
  closed shutter and "blocked" when the mute button cuts the camera. Installed over USB ADB; no firmware
  change.
- Setup skill 0.2.0: an optional camera step. `eye_setup.py` builds Hermes Eye on the user's own computer,
  signed with a key it makes there, so there's no prebuilt app to trust and no shared key. It installs the
  app over USB, gives it a token, connects `look` to the voice profile (backed up first) and takes a test
  picture. `--reinstall` covers a lost key.
- Recipes on the Hermes screen, from Mealie: `extras/mealie` is a small MCP server (six tools: search and
  read recipes, the meal plan, the shopping list; nothing that deletes) for a Hermes profile. Recipes
  Hermes reads open on the screen of the device that asked; searches show photo cards. A cooking view shows
  one step at a time with Back/Next, swipes, a step timer button and an ingredient checklist. While a
  recipe is open, "next step", "back", "step 4", "ingredients" and "close the recipe" are answered by Home
  Assistant at once, and other questions reach Hermes with the recipe and step on screen. Uses Home
  Assistant's Mealie integration (`recipes.py`).
- Hermes screen: tools from connected MCP servers show a plain name ("Opening the recipe", or the tool's
  name without the `mcp__server__` prefix), and a tool keeps its label when it finishes. Hermes Eye's `look`
  shows as "Looking through the camera".
- Video mode ([docs/eye.md](docs/eye.md#video-mode)): the user's live picture in a corner of the Hermes
  screen while they talk. It turns on by voice ("video mode") or when Hermes looks, and Hermes is told while
  it's on. After three replies without the camera, the screen asks "Done with the camera?". It ends by voice
  ("stop video"), by button, after 5 idle minutes, or when the shutter or mute cuts the camera. `look`
  (extras/eye) and Hermes Eye 0.4.1 (live window, `/video`).
- Hermes screen: if the voice hasn't started 3 s after a reply is complete (no speech, a failed voice, a
  typed turn), the whole reply shows instead of staying blank.

- Streamed replies cut off by the token limit retain the partial reply instead of adding the failure
  fallback (#3). The setup skill carries the same client fix.
- Document the Skills Hub installation block and add a static compatibility check using Hermes' actual
  scanner and unchanged install policy. The full device guide and setup operations remain included (#4).
- Correct the research log: gateway plugins can add HTTP routes; named-profile routing and explicit
  authentication still need care. The current helper remains in use.

- Tap to correct on the Hermes screen: while Hermes thinks or answers, a tap stops it, the Echo says "Go
  ahead." and listens again without the wake word, and the corrected request continues the same Hermes
  session with a note about what was misheard (`hermes_voice/screen/retry`).
- The Hermes screen recovers from a broken update by itself: if its script fails to start (an update with a
  mistake in it), the page reloads every 30 s instead of staying frozen on "Connecting".
- Wake word pipeline retrained on permissively licensed data only (LibriSpeech, MUSAN filtered per file,
  OpenSLR simulated room impulse responses, DiPCo, the LibriTTS-R Piper generator), with near-miss phrases
  as negatives, two training stages, and `pipeline.py evaluate`: misses on held-out clips clean and in
  noise, false wakes per hour on party, noise and music audio it never heard, and near misses. The candidate
  model wakes on 12.5 % of near misses (the old one: 82 %) with no false wakes at its cutoff; the bundled
  model is replaced after a device test. `wakeword/record.py` and `--my-voice`: optional tuning to your own
  voice, kept local. `docs/research/2026-11-06-wake-word-permissive.md`.
- Next up on the Hermes screen (opt-in): `screen_activity.py --profile voice --next-up on` creates a
  scheduled job in the voice profile that writes one short suggestion four times a day from its task board
  and memory; the helper passes on the latest (`next_up`), the idle screen shows it as its last line. It
  limits the profile's scheduled jobs to the `todo` toolset (they had every tool by default), with a backup.
- `tests/run.sh` checks the screen page's script with `node --check`.
- New page `docs/changes-and-undo.md`: everything Hermes Voice changes in Home Assistant, Hermes and on the
  Echo, and how to undo each.
- Background work on the Hermes screen (`docs/show-screen.md`, step 4): the idle screen shows Hermes' tasks
  that are running, ready for review or blocked, and that finished in the last 3 hours, instead of the last
  question. Read-only helper `screen_activity.py` (in the skill; login service with `--install`) answers
  from `hermes kanban ... --json`, guarded by the voice profile's key. New option *Background work on the
  screen*: this profile only (default), all profiles, or off; `ha_setup.py --screen-activity`.
- The speaker no longer says its own name: spoken text swaps "Hermes" ("the latest Hermes Agent release" is
  said as "the latest agent release"), and the voice persona says "I". microWakeWord on an Echo keeps listening
  while the Echo speaks, and an Echo Show 5 woke itself mid-reply. The screen keeps the real text. New option *Don't say the name aloud* (on by default) turns the swap off.
- Faster spoken replies: every sentence handed to text-to-speech ends with a blank line, so Piper speaks it at
  once (its sentence splitter otherwise waits for the next sentence to start, which put speech a sentence or
  two behind and kept the working phrase silent until the tool returned). The voice persona asks for a first
  sentence of ten to fifteen words (Home Assistant starts speech only after 60 characters) and short replies.
- Screen: the answer appears at about the pace it is spoken (13.5 characters a second from when the Echo
  starts speaking) instead of all at once ahead of the voice.
- Screen: voice bars while listening (seven bars at their own paces; the Echo does not send its sound level,
  so they do not follow the voice).
- Screen: voice timers count down on the idle screen; a ringing timer fills the screen with a Stop button
  (presses the Echo's own "Stop ringing"); "Mic off" and "Do not disturb" badges. New websocket
  command `hermes_voice/screen/stop_timer`. Tests time out after 60 s each.
- Screen: the running task's marker is a pulsing purple dot (the ◐ character was tiny on the Echo Show);
  the top-left label reads "Hermes Voice"; X search and the task board have friendly tool names.
- Screen: text at full brightness; the idle background is gently darkened; the overview's slider dims the
  whole screen (the backlight, in the app), remembered.
- Hermes Screen app 0.2: clears its page cache on every start (an Echo Show kept an old page after an
  update) and sets the screen's brightness (full by default; a slider in the overview). The page itself is
  served uncached with versioned file addresses.
- Screen overview: the middle column shows finished work instead of recent chat sessions; a degraded
  gateway says why (e.g. "low disk (98%)", from Hermes' readiness checks).
- The screen page reloads itself after an update (the snapshot carries a page version) and notices a dead
  connection (a ping every 30 s) instead of waiting forever after Home Assistant restarts.
- Research logs in `docs/research/`: the Echo Show 5 install and the Hermes screen, kept like a study.
- Hermes Screen app for the Echo Show (`devices/echo/screen-app/`, step 3 of `docs/show-screen.md`): a
  full-screen WebView of the screen page, network permission only, built with `build.sh` (no Gradle),
  installed over echo-dot-assist's debug access and picked as the home app. The idle screen is now a
  close-up of the avatar's eyes behind the clock that zooms out to the whole avatar on the wake word.
- Hermes screen page (`docs/show-screen.md`, step 2) at `/hermes_voice/screen`: idle (clock, next job or
  last question), listening, thinking (question, tool activity), answering (the reply as it is written,
  links and lists included), Home Assistant's own answers, and a tap-for overview (jobs, recent
  conversations, status). Nous Girl from Hermes Agent as the default avatar (MIT, notice included),
  replaceable from `<config>/www/hermes_voice/`. Works with a non-admin Home Assistant user. `?demo` mode.
- Live feed for a Hermes screen (`docs/show-screen.md`, step 1): websocket commands
  `hermes_voice/screen/subscribe` (the Echo's state, what was heard, Hermes' reply as it is written, its
  tools, and answers Home Assistant gave itself) and `hermes_voice/screen/overview` (Hermes' jobs, recent
  sessions and status, fetched with the integration's key, which never reaches the screen); the page is
  served at `/hermes_voice/screen/` (placeholder until step 2). The integration now depends on `http`.
- Echo Show 5 1st gen tested end to end: install from an Ubuntu live USB with exact downloads, the unlock that
  reports success without unlocking (and how to check), disk space (16 GB drive), the release build vs. the
  NDK, timings, the screen, and the wake word step that leaves the Echo deaf if skipped
  (`devices/echo/README.md`, troubleshooting).
- Tell Hermes the local date and time on every turn (Home Assistant's clock and time zone), so "what time
  is it?" and date questions work; option *Tell Hermes the date and time*, on by default. Before, Hermes
  searched the web for the time and could not read it.
- `ha_setup.py --set-default` also turns on *Prefer handling commands locally* in the pipeline (time,
  timers, device control answered by Home Assistant); `--no-local-commands` leaves it off.
- `ha_setup.py` sets the time zone of a Home Assistant it onboards to this computer's (`--time-zone` to
  choose); before, a new Home Assistant stayed on UTC and told the time hours off.
- Document the tested Echo Dot 2 Windows recovery, including the MediaTek driver block,
  hardware short, firebreak firmware defaults and possible interference between installers.
- Record the read-only A/B findings and the separate action-button approval for temporary debug access.

## 0.1.0 — 2026-11-04

First version.

- `hermes_voice` Home Assistant integration (HA 2026.10+):
  - config flow (gateway URL, API key, display name; validated with `GET /v1/models`), one entry per
    Hermes profile, reauth flow, options flow, diagnostics with the key redacted;
  - sends `X-Hermes-Session-Id` on every turn and only the new user message; session modes
    `per_conversation` (`ha-<conversation_id>`) and `per_device` (`ha-dev-<device>-<window>`, idle reset,
    persisted windows);
  - optional `X-Hermes-Session-Key` (`user_key` option, `{user_id}` / `{device_id}` placeholders);
  - voice cleanup of replies (markdown, code, URLs, emoji, tables), on by default;
  - streamed replies (on by default): HA starts speaking before the whole answer is written; Hermes' own
    tool calls are logged as external tool calls, and a configurable working phrase ("One moment.") is
    said when a tool starts before anything else;
  - optional voice instruction system message;
  - spoken fallback on rate limit, timeout, connection, auth and agent errors (including Hermes' HTTP 200
    replies that carry a failed run);
  - 81 tests (pytest-homeassistant-custom-component), ruff and mypy clean.
- `hermes-voice-setup` Hermes skill, installable on its own (`hermes skills install`; carries the
  integration and wake word model in `assets/`), with idempotent, `--dry-run`-capable scripts:
  `voice_profile.py` (with `--tools safe|home|full|<list>`: what the voice assistant may do, and
  `--reasoning`: model thinking effort), `ha_setup.py`, `speech_setup.py` (Wyoming Whisper/Parakeet + Piper, HA internal URL),
  `verify.py`.
- Docs: architecture, voice profile setup, troubleshooting; Echo (echo-dot-assist) device guide.
- `wakeword/`: pinned, resumable microWakeWord pipeline for "hey hermes", and a trained model
  (`wakeword/model/hey_hermes.tflite` + `.json`; 5.3 % false rejects / 0 false accepts per hour on synthetic test data;
  tested on a second-generation Echo Dot running echo-dot-assist). The bundled model is for
  non-commercial use only.
- Release files built from the committed tree by `tools/build_release.sh`: integration zip, skill zip,
  wake word zip, SHA256SUMS.

Setup updates restart the authenticated Home Assistant instance through its API.
