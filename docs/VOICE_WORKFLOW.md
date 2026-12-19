# Command-line voice workflows

Use PowerShell in the repository root after [installation](../INSTALL.md). The GUI and these runners use the same model families. Use the [studio](../FORMANT.md) when you need saved line boundaries, Voice Designer, Punch In or Beat Sync.

## Qwen preset voices

`run_qwen.py` uses Qwen3-TTS 1.7B CustomVoice. The runner reads `settings.qwen.json` if present and otherwise uses [settings.qwen.example.json](../settings.qwen.example.json). Copy the example to the private file to save your own defaults. Use `--config` for another settings file.

~~~powershell
$qwen = '.\.venv-qwen\Scripts\python.exe'
& $qwen run_qwen.py --list-voices
& $qwen run_qwen.py --dry-run --compare
& $qwen run_qwen.py --offline --device cpu --voice Aiden --emotion calm --pace slow --instruct "Keep the first sentence close and quiet." --text "We have one more song." --output output/qwen/close.wav
~~~

Use `cuda:0` on a supported GPU. The [PowerShell wrapper](../run_qwen.ps1) accepts the same options. After the [preset download](../INSTALL.md#first-install), `--offline` loads the project cache by default. The CLI can contact Hugging Face when that flag is omitted.

| Control | How to use it |
| --- | --- |
| `--voice` | Ryan, Aiden, Vivian, Serena, Uncle_Fu, Dylan, Eric, Ono_Anna or Sohee |
| `--text` or `--text-file` | Choose one. A file in the config takes precedence over inline text unless overridden on the command line. |
| `--emotion` | natural, calm, excited, serious, happy, sad or whisper |
| `--pace` and `--instruct` | slow, normal or fast, plus free-form performance direction. The model interprets the prompt. Use Beat Sync for an exact duration. |
| `--compare` | Render natural, calm and excited with the same voice, text, seed and generation settings. |
| `--seed` | Hold the seed constant while comparing delivery. Hardware and model revisions can still affect a result. |
| JSON only | Set `language`, `chunk_chars`, `pause_ms`, `volume_db` and sampling values under `generation`. Use `--dry-run` to check the effective instructions and text chunks. |

The runner keeps WAV and JSON together. If a name is in use, a numbered suffix protects the earlier files. The JSON includes the text, settings, generation time, model information and package versions. Treat it as private.

## XTTS reference voices

Follow [XTTS setup and model terms](../INSTALL.md#add-reference-voices-with-xtts-v2) before rendering. Start with [settings.example.json](../settings.example.json). The runner uses `settings.json` when it exists. Set `text_file` to a UTF-8 script or remove that property and supply `text`. Use a different `output_wav` for each render you want to keep. The XTTS runner writes to that exact name.

For `speaker_wav`, use one authorized audio file or a folder of clips from the same speaker. Try two to five clean clips of 6–15 seconds each. Avoid music, reverb, overlapping voices, clipped peaks and heavy denoising. Files are read in name order, directly inside the folder. WAV, MP3, FLAC, M4A and OGG are supported. Use distinct stems so the prepared files have distinct names.

~~~powershell
.\.venv\Scripts\python.exe run_xtts.py
~~~

### How reference preparation works

With `prepare_references` enabled, the CLI creates `prepared/<name>_xtts.wav` beside each source. It converts to mono at 24 kHz, trims quiet edges, applies a 70 Hz high-pass filter and normalizes the peak to −1 dBFS. Originals stay untouched. Prepared files are reused until the source has a newer modification time. A folder named `prepared` is used directly. To use raw audio, set `prepare_references` to `false`.

For a manual preparation pass, use this command. It regenerates the prepared copies. The web worker prepares its own temporary copies for each render.

~~~powershell
.\.venv\Scripts\python.exe prepare_references.py .\voices\my_voice
~~~

### Delivery presets

| Preset | Intended use | Temperature | Top-p | Top-k | Repetition penalty |
| --- | --- | ---: | ---: | ---: | ---: |
| `focused` | More controlled takes | 0.35 | 0.75 | 30 | 7.0 |
| `natural` | Balanced starting point | 0.75 | 0.85 | 50 | 5.0 |
| `expressive` | More animated variations | 0.95 | 0.95 | 100 | 3.0 |

Start at `speed` 1.0 with a fixed `seed`. Change only the preset, compare the results, then adjust speed. To override any of the four sampling controls, put `temperature`, `top_p`, `top_k` or `repetition_penalty` at the top level of `settings.json`. The console reports the selected files and effective settings.