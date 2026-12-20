<h1 align="center">Hermes Voice</h1>

<p align="center">
  <b>Talk to your <a href="https://github.com/NousResearch/hermes-agent">Hermes Agent</a> out loud, through Home Assistant.</b><br>
  Your agent, its memory and its tools, on a speaker in the room.
</p>

<p align="center">
  <a href="https://hacs.xyz"><img alt="HACS custom repository" src="https://img.shields.io/badge/HACS-custom-41BDF5"></a>
  <img alt="Home Assistant 2026.10 or newer" src="https://img.shields.io/badge/Home%20Assistant-2026.10%2B-18BCF2">
  <a href="https://github.com/unveroleone/hermes-voice/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/unveroleone/hermes-voice"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-green"></a>
</p>

Say "Hey Alfred, what's on today?" and your Hermes profile answers, with its own SOUL.md, its memory and the
tools you gave it. Hermes Voice is a Home Assistant conversation agent: Home Assistant does the wake word,
speech-to-text and text-to-speech, and every turn in between goes to Hermes.

> This repository continues [majorminorlabs/hermes-voice](https://github.com/majorminorlabs/hermes-voice), which
> has been quiet since November 2026. It takes in the open pull requests from there (reviewed, with fixes) and
> adds what a [Home Assistant Voice PE](devices/voice-pe/README.md) taught us in daily use. Issues and pull
> requests are welcome here.

## What it does

- **Hermes keeps the conversation.** Each turn goes to one Hermes profile with a stable session id, so you can
  talk back and forth, and Hermes remembers what you said a minute ago.
- **Speech starts early.** Replies stream sentence by sentence, cleaned for speech (no markdown, links or
  emoji). When Hermes starts a tool first, the speaker says "One moment." instead of going silent.
- **Several personas on one profile.** One entry per wake word, each with its own name, voice instruction and
  sessions: "Hey Alfred" for the house, "Hey Kanye" for the music.
- **It keeps listening when it asks you something**, even when Hermes adds a sentence after the question.
- **False wakes stay quiet.** With "Stay quiet on overheard speech", song lyrics, the TV or a meeting get no
  answer at all; the speaker goes back to sleep.
- **It never says its own wake word**, so it can't wake itself in the middle of a reply.
- **The weather is already there.** A question that needs it ("do I need a jacket?") brings Home Assistant's
  weather along, so Hermes answers without a web search.
- **It fails politely.** Rate limits, timeouts and a gateway that is down get a short spoken line, never
  error text.

## How it fits together

```
 Speaker (Voice PE, Echo, ...)        Home Assistant                        Hermes Agent
 ┌──────────────┐  audio  ┌──────────────────────────────┐   HTTP     ┌─────────────────────┐
 │ wake word,   │ ──────▶ │ Assist pipeline              │ ─────────▶ │ one profile's       │
 │ mic, speaker │ ◀────── │  speech-to-text              │ /v1/chat/  │ API server          │
 └──────────────┘  audio  │  conversation: hermes_voice ─┼ completions│ (SOUL.md, memory,   │
                          │  text-to-speech              │ ◀───────── │  tools, provider)   │
                          └──────────────────────────────┘   reply    └─────────────────────┘
```

Hermes Voice adds only the middle piece. Everything else is existing open-source work, used as it is
([CREDITS.md](CREDITS.md)).

## Get started

You need a Hermes profile with its API server running ([docs/voice-profile.md](docs/voice-profile.md)) and Home
Assistant 2026.10 or newer with an Assist pipeline (speech-to-text and text-to-speech, for example Wyoming
Whisper and Piper).

1. **Install.** HACS → ⋮ → *Custom repositories* → `https://github.com/unveroleone/hermes-voice`, category
   *Integration* → install **Hermes Voice** → restart Home Assistant. Without HACS, unzip
   `hermes_voice-<version>.zip` from the [latest release](https://github.com/unveroleone/hermes-voice/releases)
   into `<config>/custom_components/` and restart.
2. **Connect your profile.** Settings → Devices & services → *Add integration* → **Hermes Voice**: the gateway
   URL (`http://HOST:8642/p/<profile>/v1` or `http://HOST:8650/v1`), the profile's `API_SERVER_KEY` and a
   display name.
3. **Use it.** Settings → Voice assistants → your assistant → *Conversation agent* → the new Hermes entity.
   Turn on **Prefer handling commands locally**, so Home Assistant switches lights and sets timers at once
   and sends everything else to Hermes.

Then say something to your speaker. To have your own Hermes agent do all of this for you, there is a setup
skill in [skill/hermes-voice-setup](skill/hermes-voice-setup/SKILL.md) (see
[docs/skill-installation.md](docs/skill-installation.md) for why Hermes' scanner blocks its install for now).

## Pick a speaker

| Speaker | Status | Guide |
|---|---|---|
| **Home Assistant Voice PE** | In daily use with two own wake words and two personas | [devices/voice-pe](devices/voice-pe/README.md) |
| **Amazon Echo Dot or Echo Show** with echo-dot-assist | Tested on an Echo Dot 2nd gen and an Echo Show 5 1st gen; the Show gets the Hermes screen. Flashing can brick an Echo: read the guide first | [devices/echo](devices/echo/README.md) |
| Any other Assist satellite | Should work; not tested here | |

## Options

Settings → Devices & services → Hermes Voice → *Configure*.

| Option | Default | What it does |
|---|---|---|
| Session mode | per conversation | One Hermes session per Assist conversation, or one per device that lasts until it was idle for the reset time |
| Voice instruction | answer in short spoken sentences | A system message on every turn; the profile's SOUL.md stays in charge |
| Stream replies | on | Speak while Hermes is still writing |
| Working phrase | "One moment." | Said when Hermes starts a tool before saying anything |
| Said when a question is cut off | "Go on." | When the speech-to-text server marks words that ran into the listening limit in a conversation that is already going, the speaker says this, listens again and sends both parts as one question. Right after a wake word the words go to Hermes with the note, since they may be the TV |
| Tell Hermes the date and time | on | Hermes has no clock; each turn carries Home Assistant's |
| Tell Hermes the weather when it is asked about | on | Adds the weather now, today and tomorrow to turns that need it |
| Weather entity | the first one | Where that weather comes from |
| Don't say the name aloud | on | "Hermes" becomes "the agent" in speech, so the speaker can't wake itself |
| Other names not to say aloud | empty | More wake words, one per line: `Alfred`, or `Kanye = Ye` to replace the bare name too |
| Stay quiet on overheard speech | off | Hermes answers `[not for me]` to lyrics, the TV or a meeting, and nothing is spoken |
| Fallback message | "I can't reach my brain right now ..." | Spoken instead of error text |
| Timeout message | "That is taking longer than usual ..." | Spoken when a turn runs past the timeout |
| Timeout | 30 s | Counts the whole streamed reply; 60 s suits turns with a web search |
| Memory scope key | empty | Sent as `X-Hermes-Session-Key`, for memory providers that keep memory per user |

The Hermes screen on an Echo Show has two more options; see [docs/show-screen.md](docs/show-screen.md).

## Your own wake word

[wakeword/](wakeword/README.md) trains a [microWakeWord](https://github.com/kahrendt/microWakeWord) model for
any phrase, on data whose licenses allow any use: give it the phrase, the words that sound close to it and,
best of all, a few minutes of your own voice recorded through the speaker. The
[Voice PE guide](devices/voice-pe/README.md) shows two wake words on one speaker, with the numbers from a real
room. The bundled "Hey Hermes" model is for non-commercial use only
([MODEL_NOTICE.md](wakeword/model/MODEL_NOTICE.md)).

## On an Echo Show: the screen and the camera

On an Echo Show the home screen becomes Hermes': what it heard, the answer as it is written, the tools it is
using, timers, and what it is working on in the background. Tap the screen to correct a misheard question,
cook from a recipe one big step at a time, or let Hermes look through the camera ("what am I holding?"), with
a **● REC** badge whenever the camera is on. The screen is one web page you can restyle or replace.
[docs/show-screen.md](docs/show-screen.md) · [docs/eye.md](docs/eye.md) ·
[extras/visual-memory](extras/visual-memory/README.md)

## Good to know

- **Speed.** A plain turn takes about 3 seconds, almost all of it the model; Home Assistant adds about 0.03 s.
  A low reasoning effort on the voice profile helps most.
- **Rate limits.** A voice profile that shares your main agent's provider login shares its limits too. Give it
  its own provider or a fallback chain ([docs/voice-profile.md](docs/voice-profile.md)).
- **Memory is per profile, not per person.** Anything said to the speaker can be remembered for everyone who
  uses it.
- **Device control** comes from Hermes' own tools: give the voice profile Home Assistant's MCP server.
  Hermes Voice itself gives Hermes no Home Assistant tools.
- Streaming speech needs a text-to-speech engine that supports it (Piper through Wyoming does).

What Hermes Voice changes in Home Assistant, in Hermes and on an Echo, and how to undo each:
[docs/changes-and-undo.md](docs/changes-and-undo.md). When something does not work:
[docs/troubleshooting.md](docs/troubleshooting.md).

## Development

```bash
tests/run.sh                   # pytest, ruff and mypy in the pinned Home Assistant 2026.10.4 image (Docker)
tools/sync_skill_assets.sh     # after changing the integration or the wake word model
tools/build_release.sh         # release files in dist/
```

Every change goes through a pull request with tests; `tests/run.sh` must pass. Found a bug or have an idea?
[Open an issue](https://github.com/unveroleone/hermes-voice/issues).

More: [architecture](docs/architecture.md) · [decisions](DECISIONS.md) · [changelog](CHANGES.md) ·
[research log](docs/research/README.md)

## License

The code is [MIT-licensed](LICENSE). The bundled `hey_hermes.tflite` wake word model is for
[non-commercial use only](wakeword/model/MODEL_NOTICE.md). Hermes Voice was started by
[0xdippo](https://github.com/0xdippo) at [majorminorlabs/hermes-voice](https://github.com/majorminorlabs/hermes-voice).
