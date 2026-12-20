# Home Assistant Voice PE: two wake words, two personas

This is the setup we run every day: one [Home Assistant Voice PE](https://www.home-assistant.io/voice-pe/)
with two wake words of our own, "Hey Alfred" and "Hey Kanye". Each wake word starts its own assistant, with
its own voice and persona, and both talk to the same Hermes profile. Alfred is the calm one for the house,
the calendar and the weather. Kanye plays the music.

```
 "Hey Alfred" ──▶ assistant Alfred ──▶ Hermes Voice entry "Alfred" ──┐
                  (STT, Alfred's voice)                               ├──▶ one Hermes profile
 "Hey Kanye"  ──▶ assistant Kanye  ──▶ Hermes Voice entry "Kanye"  ──┘     (own session per persona)
                  (STT, Kanye's voice)
```

You need a Voice PE, Home Assistant 2026.10 or newer, a Hermes profile with its API server, and a computer
that can build ESPHome firmware. The wake word training wants about 90 GB of disk and a few hours.

## 1. Two personas on one Hermes profile

Add Hermes Voice twice, with the same gateway URL and API key and two display names:

| Entry | Display name | Voice instruction starts with |
|---|---|---|
| `conversation.alfred` | Alfred | `Persona: Alfred. You are being heard through a voice speaker: ...` |
| `conversation.kanye` | Kanye | `Persona: Kanye. You are being heard through a voice speaker: ...` |

The voice instruction is in each entry's options. The persona line goes first, and the profile's SOUL.md
says how each persona talks. Because both entries share one profile, each gets its own Hermes sessions
(`ha-alfred-...`, `ha-kanye-...`): Home Assistant keeps one conversation per speaker across both wake words,
and without this Alfred knew what you had just asked Kanye.

Options we set on both entries:

- **Other names not to say aloud:** `Alfred`, `Kanye West = Ye` and `Kanye = Ye`, one per line. The speaker
  hears itself: a reply that says "Hey Kanye" or just "Kanye" can wake it in the middle of its own answer.
- **Stay quiet on overheard speech:** on. Song lyrics, the TV and meetings wake any speaker now and then.
  Hermes answers `[not for me]` to those, and the speaker goes back to sleep without a word.
- **Timeout:** 60 seconds. It counts the whole streamed reply, and a turn with a web search can take longer
  than 30.
- **Fallback message:** one per persona, in its own voice.

## 2. Two assistants in Home Assistant

Settings → Voice assistants → add one assistant per persona: speech-to-text, the persona's Hermes Voice
entry as the conversation agent, the persona's text-to-speech voice, and **Prefer handling commands
locally** on, so lights and timers answer at once without Hermes. Any Wyoming speech-to-text and
text-to-speech work. We use Parakeet and a local text-to-speech model on a Mac mini, with one voice per persona.

On the Voice PE's device page, set assistant 1 to Alfred with wake word 1 "Hey Alfred", and assistant 2 to
Kanye with wake word 2 "Hey Kanye". Both wake words only show up there after step 4.

Set **Finished speaking detection** to *relaxed*, so a pause in the middle of a sentence does not end it.
Home Assistant also stops listening 15 seconds after it starts, however much you still have to say; the
integration raises that to 30 seconds. In a conversation that is already going, a question that still runs
into it gets "Go on." when your speech-to-text server ends such a transcript with `[cut off ...]` (ours does
at 29.9 seconds of audio from Home Assistant). Right after a wake word it goes to Hermes with the note
instead, because a wake word that fires on the TV runs into the limit too.

## 3. Train the wake words

Follow [wakeword/README.md](../../wakeword/README.md#your-own-wake-word). What mattered for two wake words
on one speaker:

- **Each model gets the other's phrases as near misses**, plus the names that sound close. For Kanye we
  also gave "kanye west" and "play kanye west", so asking Alfred for Kanye's music does not wake Kanye.
- **Spell the phrase the way Piper should say it.** Piper read "kanye" as "can I", and the first Kanye model
  woke 5 to 15 times an hour on dinner chatter. The fix was phonetic spellings only ("hey kahn yay",
  "yo kawn yay"), each checked through speech-to-text, and "can you" and "can I" as near misses.
- **Record through the speaker, not the phone.** The wake word engine listens to one raw microphone
  channel, a much quieter and farther signal than a phone memo. Trained on 68 phone clips, our first Alfred
  caught only 41 % of the calls recorded through the Voice PE.
- **Your other wake word is a negative.** Trained on recordings through the speaker, Alfred caught 100 % of
  them, but also woke on 15 % of our "Hey Kanye" recordings. `--my-negatives` with the other persona's
  recordings brought that to 0 %.

To record through the speaker we used a short session: a temporary assistant whose speech-to-text is a
small Wyoming service that saves each utterance as a WAV file, our own wake words turned off meanwhile (a
wake word during a recording cancels it), and 8 clips from each of 8 places in the room, near and far,
loud and quiet. Every fifth clip is kept back for the test. That took about ten minutes per wake word.

These commands train the v3 baseline. Both runs together take about 20 minutes once the downloads and
features exist. For the later retrain, see [False wakes on TV and speech](#false-wakes-on-tv-and-speech).

```bash
wakeword/train.sh --work wakeword/work/alfred --run hey_alfred_v3 --wake-word "Hey Alfred" \
  --my-voice clips/alfred --my-negatives clips/kanye --my-voice-weight 3 \
  --phrase "hey alfred" --phrase "okay alfred" --phrase "hey al fred" --phrase "ok alfred" \
  --near-miss "hey alfredo" --near-miss "alfred" --near-miss "hey albert" --near-miss "hey wilfred" \
  --near-miss "hey fred" --near-miss "hey alfie" --near-miss "hey alpha" --near-miss "okay all right" \
  --near-miss "alfred hitchcock" --near-miss "okay google" --near-miss "hey kanye" --near-miss "yo kanye"

wakeword/train.sh --work wakeword/work/kanye --run hey_kanye_v3 --wake-word "Hey Kanye" \
  --my-voice clips/kanye --my-negatives clips/alfred --my-voice-weight 3 --neg-weight 40 --near-misses 3000 \
  --phrase "hey kahn yay" --phrase "yo kahn yay" --phrase "hey con yay" --phrase "yo con yay" \
  --near-miss "hey can you" --near-miss "can you" --near-miss "hey can i" --near-miss "hey kenya" \
  --near-miss "hey canyon" --near-miss "kahn yay west" --near-miss "play kahn yay west" --near-miss "hey kenny" \
  --near-miss "hey alfred" --near-miss "okay alfred"
```

## 4. Build and flash the firmware

1. Copy [voice-pe.yaml](voice-pe.yaml) to a folder with the four model files in `models/`
   (`hey_alfred.json`, `hey_alfred.tflite`, `hey_kanye.json`, `hey_kanye.tflite`).
2. Set `name` and `friendly_name` to what Home Assistant shows for your Voice PE, so it stays the same device.
3. `esphome compile voice-pe.yaml`, then `esphome upload voice-pe.yaml --device <the speaker's IP>`. Over
   Wi-Fi this takes about a minute; Home Assistant keeps the device and its API key.

Besides the models, the file changes four things in the official firmware:

- **No speech detector in front of the wake words** (`vad: !remove`). The firmware only lets a wake word
  through while a separate speech model also fires. Simulated on our recordings, that blocked about one call
  in ten that the wake word model had caught, more from across the room.
- **The wake words pause while the speaker listens.** The official firmware ends a running conversation
  whenever a wake word fires, so answering a follow-up with "Okay Alfred, do it" ended it.
- **`set_follow_up_wake_word`**: when Alfred speaks first (a morning briefing through
  `assist_satellite.start_conversation`), call it with "Hey Alfred" first. Otherwise the answer goes to the
  assistant of the last wake word the speaker heard.
- **`set_wake_word_cutoff`** changes a wake word's cutoff until the next restart, as ESPHome stores it
  (`probability_cutoff` times 255, rounded down): stricter while the TV plays, or lower once a verifier
  checks every wake word.

Since package 26.12.0 the firmware also sends Home Assistant the 1.5 s of audio before each wake word, so
Home Assistant's `voice_support` app (a Labs preview) can refuse a false wake before anything is said. OHF's
app verifies only Okay Nabu, Hey Jarvis and Hey Mycroft; with your own wake words it is not asked and nothing
changes. A wake word it refuses ends the run, and the file starts the wake words again at once. Turn off
the **Wake sound** switch so a refused wake word stays silent: the light ring still shows that it listens.

The firmware is no longer the official one, so Home Assistant offers no updates from Nabu Casa. To update,
change the package tag and flash again. To go back, flash the official firmware over USB from
[esphome.github.io/home-assistant-voice-pe](https://esphome.github.io/home-assistant-voice-pe/).

## How well it works

Measured on audio the models never trained on: our held-out recordings through the speaker, 2.6 h of a
recorded dinner party, and 2.6 h of noise and music.

| Model, cutoff | Our recordings caught | Other wake word | False wakes/h, party | Noise and music | Near misses |
|---|---|---|---|---|---|
| Hey Alfred v1 (phone clips), 0.8 | 41 % | 7 % | 3.84 | 0 | 7 % |
| Hey Alfred v3, 0.97 | 100 % | 0 % | 0.77 | 0.39 | 4 % |
| Hey Kanye v3, 0.9 | 99 % | 0 % | 4.23 | 1.54 | 8 % |
| Hey Kanye v3, 0.95 | 93 % | 0 % | 2.7 | | |

For comparison, Nabu Casa's "Hey Jarvis" gives 0.56 to 0.94 false wakes an hour on the same party audio.

In the room, Kanye at 0.9 woke about four times an hour on music, meetings and talk, as the party test had
predicted, so we flashed 0.95. The device's "Wake word sensitivity" setting only changes the official models;
your own keep the `probability_cutoff` from their manifest, so a new cutoff means editing the `.json` and
flashing again. Fed straight into the models, 31.5 hours of an animated TV series woke Alfred 0.48 times and
Kanye 0.89 times an hour at 0.9, and Kanye woke 6 times in 9.3 hours of Kanye West songs.

Two more things that helped:

- A Home Assistant automation switches wake word 2 to *No wake word* while the speaker in the same room plays
  Kanye West, and back 15 seconds after the music stops.
- "Stay quiet on overheard speech" can suppress the reply. The ring still lights up and the speaker
  still sends audio for transcription.

### False wakes on TV and speech

On 2026-12-11 we flashed v4e for both names. We wanted at least 75% fewer false triggers while keeping
as many real calls as v3. Raising Kanye's cutoff from 0.95 to 0.99 alone took it from 23 triggers to 12
on 4.69 hours of development TV. Adding ordinary speech and TV clips in the first retrain gave 25 at
0.95. The [v4e training notes](../../wakeword/README.md#when-ordinary-speech-wakes-the-speaker) explain
how we found the frames that caused each mistake and compared checkpoints.

We chose the cutoff and averaging window together. For each window we kept the highest cutoff that
matched or beat v3 on the owner's held-out calls and on 600 synthetic calls both clean and mixed with
noise at +5 dB. We compared the surviving settings on development audio before scoring the final
recordings. These settings belong to these particular models.

| Wake word | v3 cutoff / window | v4e cutoff / window | Voice PE calls caught, v3 → v4e |
|---|---|---|---|
| Hey Kanye | 0.95 / 5 | 0.93 / 5 | 13/14 → 14/14 |
| Hey Alfred | 0.97 / 5 | 0.994 / 8 | 12/12 → 12/12 |

Set `micro.probability_cutoff` and `micro.sliding_window_size` in each manifest. ESPHome 2026.11.2
converted the cutoffs to 237 and 253 with `int(cutoff * 255)`. It triggers when the sum of the last
outputs exceeds that integer times the window size. Each output spans one 30 ms step. Check the
generated firmware values before uploading. With ESPHome's input rounding, Alfred caught 543 of 600
noisy synthetic calls, down from 545. It still caught every held-out Voice PE call.

| Audio played directly into the models | Kanye v3 → v4e | Alfred v3 → v4e |
|---|---|---|
| 12 episodes from six other shows, 9.35 h | 34 → 6 (82% fewer) | 13 → 0 (100% fewer) |
| [LibriSpeech](https://www.openslr.org/12/) test-clean, test-other and dev-clean, 16.13 h | 63 → 7 (89% fewer) | 15 → 1 (93% fewer) |
| Five fresh dictations, 3 min 50 s | 1 → 0 | 0 → 0 |

The table counts each rise above the cutoff during offline playback. The microphone, room acoustics
and device cooldown all affect the number of wakes in a room. In 12 simulated rooms, the same pair of
dictations triggered Kanye in one room with either version. We still need more everyday speech to
measure the improvement for the owner.

For a room trial, note the time, wake word, distance and background noise whenever you have to repeat
a call. Home Assistant can show when listening started. A call the speaker missed leaves no such entry.
Keep the previous firmware and both manifests until you've checked quiet and far-field calls.
