# "Hey Hermes" wake word (microWakeWord)

A reproducible pipeline that trains a [microWakeWord](https://github.com/kahrendt/microWakeWord) model for
"hey hermes" and writes the two files Home Assistant voice devices load: `model/hey_hermes.tflite` and the
ESPHome-format manifest `model/hey_hermes.json` (micro_wake_word v2).

It follows microWakeWord's own `notebooks/basic_training_notebook.ipynb` (commit `4665173`) as a script with
resumable stages, and trains **only on data whose license allows any use** (below), so the model can be
MIT like the code. Upstream code is downloaded at the pinned commits at run time; none of it is copied here.

> **Status (2026-11-06):** the pipeline trains on permissive data. The bundled `model/hey_hermes.tflite` is
> still the first model (non-commercial, see `model/MODEL_NOTICE.md`) until the new one has been tested with
> real voices on an Echo. Evidence and numbers: [the research log](../docs/research/2026-11-06-wake-word-permissive.md).

## Run it

```bash
# macOS (Apple Silicon) or Linux; Python 3.10-3.12 built with lzma
uv python install 3.11                       # if your Python lacks lzma (pyenv builds without xz do)
PYTHON=$(uv python find --python-preference only-managed 3.11) wakeword/train.sh
```

On a Linux + NVIDIA box over SSH, copying the model back: `wakeword/remote_linux_cuda.sh user@gpu-box`.

Stages (each skips finished work, so re-running resumes): `download` → `generate` → `prepare` →
`features` → `train` → `evaluate` → `export`. Run one with `.venv/bin/python wakeword/pipeline.py <stage>`.

Time on a Mac Studio (M1 Max, CPU): downloads depend on the mirror (31 GB); clip generation about 5 min;
unpacking and sorting about 10 min; features about 75 min (speech runs as 4 processes); training about
8 min (20,000 steps); evaluation about 5 min. Disk: about 75 GB under `wakeword/work/` (git-ignored).

## Data, and why each is allowed

| Data | License | Used for |
|---|---|---|
| [LibriSpeech](https://www.openslr.org/12/) train-clean-100, dev-other | CC BY 4.0 | speech the model must ignore (8,000 utterances) |
| [MUSAN](https://www.openslr.org/17/) noise and music | per file: only CC BY, CC0, public domain | noise and music to ignore, and as background |
| [OpenSLR 28](https://www.openslr.org/28/) simulated room impulse responses | Apache 2.0 | room echo (the recorded ones come from other databases: not used) |
| [DiPCo](https://zenodo.org/record/8122551) dinner party corpus | CDLA-Permissive-1.0 | party chatter; its eval sessions only for the test |
| Piper LibriTTS-R generator (`rhasspy/piper-checkpoints`, trained from scratch on LibriTTS-R) | MIT, data CC BY 4.0 | "hey hermes" clips and near misses |
| [microWakeWord](https://github.com/kahrendt/microWakeWord) @ `4665173` | Apache 2.0 | training code |

MUSAN mixes licenses inside the corpus. `prepare` reads its `LICENSE` files and keeps a file only under CC
BY, CC0, public domain or US government; NonCommercial, NoDerivatives and ShareAlike (which could reach the
model) are left out, and so is anything unclear. Each decision is in `work/permissive/sets/musan_licenses.tsv`.

## The test

`evaluate` checks the streaming quantized model, fed the way a device feeds it, on audio it never trained
on: held-out "hey hermes" clips (clean and mixed with noise at 10, 5 and 0 dB), 2.6 h of dinner party, 2.6 h
of noise and music, and held-out near-miss phrases ("hey hermit", "hey thermos", ...). `--model` runs it on
any other `.tflite`, so models can be compared on the same audio. Results go to `work/permissive/evaluation-<run>.json`.

## Tune it to your voice (optional)

The published model is trained on synthetic voices and public recordings only. If it misses you, train a
copy that knows your voice. It stays on your computer.

1. On your phone, record one voice memo saying "Hey Hermes" 60–100 times with about a second between: near
   and across the room, quiet and loud, mumbled and clear.
2. Cut it into clips: `wakeword/.venv/bin/python wakeword/record.py split memo.m4a` (needs ffmpeg for phone
   formats). Or record at the computer: `record.py mic --count 60` (needs `pip install sounddevice`).
3. Train with them: `wakeword/train.sh --my-voice wakeword/work/my_voice --run my_voice --out wakeword/work/my_model`.
   20 % of your clips are held out, and `evaluate` reports how often the model misses *your* voice.
4. Upload `my_model/hey_hermes.tflite` and `.json` on the Echo's settings page, like the published model
   (to the microWakeWord plugin's card where the Echo uses the plugin; see the
   [Echo guide](../devices/echo/README.md#wake-word-hey-hermes)).

This is the full training run (the downloads and about 2 hours). A faster fine-tune is not built yet.

## Your own wake word

The pipeline trains any phrase, not only "hey hermes". Give it the phrase, the words that sound close to it
(near misses, which it learns to ignore) and the name for the manifest. The files are named after the wake
word: `--wake-word "Hey Alfred"` writes `hey_alfred.tflite` and `hey_alfred.json`.

```bash
wakeword/train.sh --work wakeword/work/alfred --run hey_alfred_v1 --wake-word "Hey Alfred" \
  --phrase "hey alfred" --phrase "okay alfred" --phrase "hey al fred" \
  --near-miss "hey alfredo" --near-miss "alfred" --near-miss "hey albert" --near-miss "hey wilfred" \
  --near-miss "hey alpha" --near-miss "okay google"
```

- **Check how Piper says it.** The clips come from a text-to-speech voice, and it can say your phrase wrong:
  Piper reads "kanye" as "can I", so half the clips taught "hey can I" and the model woke on chatter. Run a
  few generated clips through speech-to-text, and spell the phrase the way it sounds ("hey kahn yay").
- **Near misses** help with similar phrases. Include the name alone, names that rhyme, your other wake
  words and phrases the spelling trick can collide with ("hey can you" for "hey kahn yay").
- **Two wake words on one speaker:** train each with the other one's phrases as near misses, and with
  `--my-negatives <folder>` give it your own recordings of the other phrase. Without that, a model trained on
  your voice learns "your voice" as much as the phrase: ours woke on 9 to 15 % of the other wake word.
- **`--my-voice-weight`** (default 1.0, synthetic clips 2.0) raises the weight of your own clips. Use 3.0 for
  clips recorded through the speaker itself, the only audio that sounds like what it hears.
- `--neg-weight` (default 20) trades misses for fewer false wakes; 40 helped a short, common-sounding phrase.
- A second model can reuse the first one's downloads and long-audio features: link `downloads`, `raw`,
  `sets/{speech,noise_train,noise_test,party_train,rirs,ambient_validation,ambient_test}` and the matching
  `features/` folders into its `--work` folder before you run it.

## When ordinary speech wakes the speaker

On 2026-12-11 we retrained two custom Voice PE models. The biggest improvement came when we kept the
audio leading up to each false trigger and ended the training example right where the model's score
peaked. A random cut can miss the few frames that fooled the model. On 12 previously unseen TV episodes,
"Hey Kanye" went from 34 triggers to 6 and "Hey Alfred" from 13 to 0.
See the [Voice PE results and settings](../devices/voice-pe/README.md#false-wakes-on-tv-and-speech).

We ran this experiment (v4e) with a private extension of `pipeline.py`. The commands above cover the
baseline. The extra feature sets and checkpoint comparison below need custom training code. We kept
the recordings and models private. The additional [microWakeWord features](https://huggingface.co/datasets/kahrendt/microwakeword)
carry a CC BY-NC 4.0 license and stay out of the permissive training pipeline.

### Building the negative examples

1. **Split before cutting clips.** Keep whole episodes and recording sessions together. Reserve separate
   audio for tuning and the final comparison. We used 51 TV and film files for training and six episodes
   for tuning. We also kept every fifth good wake phrase recorded through the Voice PE out of training.
2. **Collect ordinary speech.** We cut multilingual speech and dictation into 3 s windows every 0.5 s.
   Keep the other wake phrase as a negative too. Our 649 overlapping speech clips came from only a few
   minutes of talking. In an early run the model ignored those recordings but scored a fresh dictation
   higher than before.
3. **Find the mistakes separately for each name.** Run the streaming model over 16 kHz mono training
   audio. We took peaks of the five-output average at least 1.5 s apart, down to a score of 0.1, up to
   120 per file. Keep 3 s of audio ending 0.3 s after each peak. Add random windows for variety and
   screen all clips for actual calls before labelling them negative. Check a sample by ear too.
   We started with one random window a minute and later used one every 10 seconds.
4. **Find the exact frames.** Run the intermediate model again on the difficult clips and on unused
   `train-clean-100` utterances. Use its raw outputs before averaging. With our MixedNet at stride 3,
   output index `i` (zero-based) ends at feature offset `end = 3 * (i + 1)`. Pick the highest score
   with enough preceding audio in that clip. Save `features[end - 204 : end]` and repeat with the end
   shifted by -6 and +6 frames where the full window still fits. Never cross a clip boundary.
   For the extra speech we kept all peaks scoring at least 0.04 and sampled about a quarter of the
   rest. We kept all the difficult media clips.

Read `spectrogram_length` from the trained model's configuration. Ours was 204 frames at a 10 ms hop,
even though `clip_duration_ms` was 1500. The model needs extra context. Saving exactly that many frames
also keeps a random crop from moving the example away from the peak. This gave us 7,952 media windows
and 14,171 speech windows for Kanye, and 3,807 and 17,942 respectively for Alfred.

### Training and choosing the export

We kept the baseline synthetic positives, near misses, speech, party and noise sets. The sampling
weights for the speaker's own calls, personal negatives, media clips and peak windows were 3, 5, 15
and 9 respectively. Extra speech, dinner party and non-speech features had weights 10, 10 and 5.
The separate negative class weight was 40 for Kanye and 20 for Alfred. We ran 10,000 steps at 0.001
and 10,000 at 0.0001. Use a fresh run name and rebuild features for changed inputs. A new `--run`
alone still reuses feature directories marked `.done`.

Export both `best_weights` and `last_weights` as streaming quantized models in separate directories.
The trainer's validation metric picked an earlier checkpoint. The final weights won for both names
when we compared false triggers at matched recall. The stock pipeline exports `best_weights` and
averages five outputs. Recompute the average from raw predictions to compare other window sizes.

## Using the model

- **echo-dot-assist** accepts a microWakeWord `.tflite` with its `.json` manifest. Its built-in
  microWakeWord engine is deprecated there; the microWakeWord plugin replaces it:
  https://github.com/Gamer92000/echo-dot-assist/wiki/Wake-words#microwakeword-built-in-deprecated.
  Tested on a second-generation Echo Dot and an Echo Show 5 (1st gen) running echo-dot-assist.
- ESPHome devices such as the Home Assistant Voice PE: `micro_wake_word: models: - model: <path to the .json>`
  in your own firmware build, see [devices/voice-pe](../devices/voice-pe/README.md).
- `probability_cutoff` in the manifest comes from the evaluation; tune it on the device if it triggers too
  often or too rarely.

## License

The pipeline code is [MIT-licensed](../LICENSE). For the bundled model, see [model/MODEL_NOTICE.md](model/MODEL_NOTICE.md).
