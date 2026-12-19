# Install Formant on Windows

Start with **Preset** to make a first take without a microphone or voice reference. Add **Voice Designer** and **Reference** independently. Beat Sync and Punch In are part of the studio. Punch In uses the model that made the original take.

[First install](#first-install) · [Voice Designer](#add-voice-designer) · [XTTS v2](#add-reference-voices-with-xtts-v2) · [Migration](#move-an-existing-project) · [Troubleshooting](#troubleshooting)

## First install

Use 64-bit Windows, PowerShell, Git, 64-bit CPython 3.11 and a current browser. The tested interpreter is CPython 3.11.9. Install an [FFmpeg build](https://ffmpeg.org/download.html) with the Rubber Band audio filter and put its `bin` directory on PATH. Run these commands in PowerShell.

~~~powershell
git clone https://github.com/tbmorgan70/codex_tts_project.git Formant
Set-Location -LiteralPath .\Formant
$python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
& $python -c "import sys, struct; print(sys.executable, sys.version, struct.calcsize('P') * 8)"
ffmpeg -hide_banner -filters 2>&1 | Select-String 'rubberband'
~~~

If CPython is installed elsewhere, set `$python` to the full path of that executable. Verify Python **3.11**, **64** bits and a line containing **rubberband**. If you already have the checkout, start in the directory containing `formant.py` and `setup_qwen.ps1`. Run all remaining commands there. No shell activation, Node build or cloud API key is needed.

### 1. Install the web app and Qwen engine

In a Git checkout, setup first installs the [voice privacy checks](docs/PRIVACY.md) for that repository. They protect commits and pushes even when Formant is closed. Existing clones and developers skipping setup can install the checks separately with `& $python -I tools/voice_guard.py install`. Reinstall after changing Python locations or updating the guard.

~~~powershell
.\setup_qwen.ps1 -PythonExe $python
$qwen = '.\.venv-qwen\Scripts\python.exe'
& $qwen run_qwen.py --list-voices
& $qwen run_qwen.py --dry-run --compare
~~~

The setup script creates `.venv-qwen` and installs [PyTorch 2.7.1 and torchaudio 2.7.1](https://pytorch.org/get-started/previous-versions/) with CUDA 11.8 wheels, then [the Qwen and studio dependencies](requirements_qwen.txt). It runs `pip check` and prints the GPU status. CPU rendering is supported and can take considerably longer. The two checks above should list nine voices and print three sets of directions without loading any model.

If PowerShell cannot run scripts, use the equivalent commands below in place of the setup script.

~~~powershell
if (Test-Path -LiteralPath .git) { & $python -I tools/voice_guard.py install }
& $python -m venv .venv-qwen
$qwen = '.\.venv-qwen\Scripts\python.exe'
& $qwen -m pip install torch==2.7.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cu118
& $qwen -m pip install -r requirements_qwen.txt
& $qwen -m pip check
& $qwen check_gpu.py
~~~

### 2. Download the models you need

Use one command for your chosen group. The first download needs internet access. The figures below describe the model files alone. Allow additional space for Python packages, download caches and your recordings.

| Group | Models | Approximate size |
| --- | --- | ---: |
| `presets` | [CustomVoice](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice) for the nine preset voices | 4.5 GB |
| `designer` | [VoiceDesign](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign) for auditions and [Base](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-Base) for saved voices | 9.1 GB |
| `all` | All three Qwen models | 13.6 GB |

~~~powershell
.\.venv-qwen\Scripts\python.exe download_models.py presets
~~~

Substitute `all` for `presets` to install all Qwen features now. The downloader uses Hugging Face's local snapshot cache under `.cache/qwen/hub/`. Preserve its `refs`, `snapshots` and `blobs` together. The web workers load local snapshots offline. If you have a custom `HF_HUB_CACHE` or `HUGGINGFACE_HUB_CACHE`, see [Troubleshooting](#troubleshooting).

### 3. Open the studio and verify a take

Double-click **Start Formant.cmd** or launch it from the terminal.

~~~powershell
.\.venv-qwen\Scripts\python.exe formant.py --open
~~~

1. Open [Formant](http://127.0.0.1:8765/) and check **Settings**. The models you installed should read **Installed**. Uninstalled options can show **Missing**.
2. Select **Preset → Ryan** and **English**. Enter two short lines and press **Ctrl+Enter**. On a machine without a suitable GPU, select **CPU** in Settings.
3. Play the take, open **Library** and confirm the take is listed. Expect a WAV and a JSON file with the same stem in `output/formant/`. Try the [four-bar walkthrough](README.md#make-a-four-bar-vocal).
4. Finish or cancel any active render, then use **Stop Formant.cmd** or Ctrl+C in the server window. Closing a browser tab leaves the local server running.

### Add preset auditions

The short English clips in the voice picker are optional and generated locally. This command renders missing previews into `output/formant/previews/`. Use `cuda:0` in place of `cpu` for a compatible NVIDIA GPU with enough free memory.

~~~powershell
.\.venv-qwen\Scripts\python.exe -m studio.engine --previews cpu
~~~

Refresh the studio after installing models or previews.

## Add Voice Designer

Skip this download if you already installed `all`.

~~~powershell
.\.venv-qwen\Scripts\python.exe download_models.py designer
~~~

The original `download_designer.py` command still installs the same pair. In [Voice Designer](FORMANT.md#voice-designer), generate three samples, save one and select **Use voice**. Render a different line in **Custom** to check the Base model as well. Keep the entire saved voice directory, including the transcript.

## Add reference voices with XTTS v2

This engine is optional. Read the [Coqui Public Model License](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt) first. Its non-commercial terms cover the model and its outputs. Use only authorized recordings. Respond to any model terms prompt yourself and proceed only if you agree.

Use a separate `.venv` for XTTS. The tested pairing for a new installation is Coqui TTS 0.27.5 with Transformers 4.57.3. Use the same `$python` from the first step.

~~~powershell
& $python -m venv .venv
$xtts = '.\.venv\Scripts\python.exe'
& $xtts -m pip install torch==2.7.1 torchvision==0.22.1 torchaudio==2.7.1 --index-url https://download.pytorch.org/whl/cu118
& $xtts -m pip install -r requirements_xtts.txt
& $xtts -m pip check
& $xtts check_gpu.py
New-Item -ItemType Directory -Force -Path .\voices\my_voice
if (-not (Test-Path -LiteralPath .\settings.json)) {
    Copy-Item -LiteralPath .\settings.example.json -Destination .\settings.json
}
~~~

Place a clean, authorized WAV of a single speaker in `voices/my_voice/`. Check the input and output paths in `settings.json` before running the example. The CLI can replace a previous output at the same path.

~~~powershell
.\.venv\Scripts\python.exe run_xtts.py
~~~

The first run retrieves the XTTS model and uses the [sample script](input/sample_text.txt). With the example settings, listen to `output/xtts-demo.wav`. The studio checks for `model.pth`, `config.json` and `vocab.json` in `%USERPROFILE%\AppData\Local\tts\tts_models--multilingual--multi-dataset--xtts_v2`. Refresh Formant, select **Reference** and choose the folder. See [reference preparation and CLI options](docs/VOICE_WORKFLOW.md#xtts-reference-voices).

## Move an existing project

1. Save important browser drafts as text. Stop the old server when convenient. Both launchers use port 8765, so a second launch can reopen the old instance.
2. Keep the old folder as a backup. Clone to a new, short path. Earlier versions nested the scripts under repeated `codex_tts_project` folders. The new root holds the launchers, scripts and `studio/` together.
3. Create fresh virtual environments in the new folder. Download missing models or reuse a complete, working copy of the local Qwen cache with its links intact. Keep any working older XTTS environment separate from the new installation.
4. Privately copy the scripts and references you want from `input/` and `voices/`, preserving relative paths. Copy `output/` with each WAV and JSON together, including `formant/voices/`, `formant/references/` and any audition sets. Review personal JSON settings for old paths before reusing them.
5. Start the new checkout. Play an old take and test a favorite on a new sentence. Verify the matching voice is available before trying Punch In. Older WAVs without settings are still useful for listening and Beat Sync.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Model says Missing after download | Verify the matching Python executable exists under `.venv-qwen\Scripts` or `.venv\Scripts`. For Qwen, look under `.cache\qwen\hub`. If cache overrides point elsewhere, use a shell without those overrides and rerun the selected download. Refresh the page. |
| Model installed but no preset preview | Generate [preset auditions](#add-preset-auditions). They are separate from the model downloads. |
| FFmpeg cannot find rubberband | Run the filter check above and use `Get-Command ffmpeg` to confirm which executable is on PATH. Restart the server after updating PATH. |
| CUDA unavailable or out of memory | Choose **CPU** in Settings or `--device cpu` for the Qwen CLI. Shorten the script during testing. The studio serializes model jobs. |
| SoX or FlashAttention warning on import | The tested Qwen preset path uses PyTorch SDPA and can complete with these warnings. Check for a saved WAV or a subsequent error before treating a warning as a failure. |
| Dependency conflict with Transformers 4.46.2 | The older XTTS environment used a local compatibility workaround. Build a fresh environment with the versions above. Avoid installing one engine's requirements over the other. |
| Drag to Live unavailable | The drag helper uses the Windows .NET Framework 64-bit C# compiler at `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\csc.exe`. Use **Export WAV → Show in folder** and import the file from Explorer. |

For the test suite, including checks that run without downloading any models, see [Development](docs/DEVELOPMENT.md).
