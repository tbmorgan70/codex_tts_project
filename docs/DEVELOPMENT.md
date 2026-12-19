# Developing Formant

[Install the full studio](../INSTALL.md) · [Studio guide](../FORMANT.md) · [Project roadmap](../ROADMAP.md)

## Run the fast tests

Before committing, install the [voice privacy checks](PRIVACY.md) in this clone. Run `python -m unittest test_voice_guard -v` with Git installed to test the hooks independently. These tests use temporary repositories, synthetic silence and a file-only Git transport.

Use 64-bit CPython 3.11, FFmpeg with Rubber Band on PATH and the Windows .NET Framework compiler for the drag helper test. The fast suite generates temporary audio and exercises the UI assets, API, audio processing, editing and storage. It runs without PyTorch, downloaded models or personal recordings.

~~~powershell
$python = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python311\python.exe'
& $python -m venv .venv-test
$test = '.\.venv-test\Scripts\python.exe'
& $test -m pip install -r requirements_studio.txt
& $test -m pip check
& $test -m unittest discover -v
~~~

Adjust `$python` to the path of your CPython install. The two real synthesis tests are opt-in. The Windows file drop test compiles [DragVocal.cs](../studio/DragVocal.cs), checks the saved WAV with `--check` and verifies the launch request. It does not open a Live Set. If Node is available, use `node --check` on each `studio/web/*.js` file. The app serves static files directly.

## Run real synthesis tests

Use a complete [model installation](../INSTALL.md), with the corresponding model files in their normal locations. These tests can be slow. Run them when the machine is free. The first uses VoiceDesign and Base. The second requires the preset model, a configured XTTS installation and a generated Ryan comparison sample.

~~~powershell
$qwen = '.\.venv-qwen\Scripts\python.exe'
$env:FORMANT_DESIGN_TEST = '1'
try {
    & $qwen -m unittest test_designer.DesignerTests.test_real_pair -v
} finally {
    Remove-Item Env:\FORMANT_DESIGN_TEST
}
~~~

Generate the sample once with the bundled settings and verify `output/qwen/ryan_demo_natural_seed42.wav` exists. This preparation step creates three ordinary comparison takes. The tests use temporary folders for their own outputs.

~~~powershell
& $qwen run_qwen.py --config settings.qwen.example.json --offline --device cpu --compare
$env:FORMANT_RENDER_TEST = '1'
try {
    & $qwen -m unittest test_formant.StudioTests.test_render -v
} finally {
    Remove-Item Env:\FORMANT_RENDER_TEST
}
~~~

## Code map

| Component | Responsibility |
| --- | --- |
| [formant.py](../formant.py) and [studio/app.py](../studio/app.py) | Start or stop the loopback server, serve the UI, validate local requests and expose studio controls. |
| [studio/web](../studio/web) | HTML, CSS and browser JavaScript. The browser keeps draft text and UI preferences locally. |
| [studio/catalog.py](../studio/catalog.py) | Discover scripts, recordings and reference folders. Decode uploads through FFmpeg and expose files using identifiers derived from relative paths. |
| [studio/jobs.py](../studio/jobs.py) | Validate settings, check local models, serialize jobs and handle cancellation. |
| [studio/engine.py](../studio/engine.py) | Load one offline model in a child process, render sections, apply processing and save line positions in sample frames. |
| [studio/designer.py](../studio/designer.py) | Publish an audition set and copy a chosen sample and transcript into a standalone favorite. |
| [studio/punch.py](../studio/punch.py) | Resolve line timing, check the source revision, conform three readings and splice a selection into a new WAV and JSON pair. |
| [studio/beats.py](../studio/beats.py) | Compute frame counts from tempo, render a preview, save its exact audio and support the Windows handoff. |

The browser fetches `GET /api/studio`. Mutating requests use `X-Formant: 1` and the local origin. `POST /api/jobs` returns a job ID for polling at `GET /api/jobs/{id}`. The worker reads a temporary job file, reports progress and exits after the batch. The server exposes completed results in the library. Local request checks are designed for a single trusted desktop. Keep the service on loopback.

## What to back up

| Location | Contents |
| --- | --- |
| `input/` and `voices/` | Local scripts and original references. Keep relative names stable to preserve identifiers. |
| `output/formant/` | Studio WAVs and matching JSON files. Back up both. |
| `output/formant/references/` | Converted uploads used for reference takes. |
| `output/formant/designs/` and `output/formant/voices/` | Audition history and reusable favorites respectively. Each favorite must retain its own folder. |
| `output/formant/beat-sync/` | Exported 24-bit clips. |
| `output/qwen/` and `output/` | Command-line output and earlier recordings. |
| `settings.json` and `settings.qwen.json` | Private local command-line preferences. |
| `.tmp/formant/` | Working files, compiled drag helper and Punch In previews. Save a new take before discarding previews. |
| `.cache/qwen/` and `output/formant/previews/` | Model downloads and locally generated auditions that can be recreated. |

## Before merging a change

1. Work from an up-to-date feature branch. Keep source and documentation changes easy to review. Update [the changelog](../CHANGELOG.md) when behavior or setup changes.
2. Check a fresh copy without user settings or prior output. Run the fast suite and the relevant model tests. For UI changes, also listen to a short take and test keyboard navigation.
3. For editing changes, check the length and samples outside the Punch In region. For Beat Sync, four bars at 128 BPM in 4/4 should export **360,000 frames at 48 kHz**, including lead-in and tail. Listen for clicks at joins and confirm the metronome is absent.
4. Run `git diff --check` and `git diff --cached --check`. Review `git status --short` and the staged file list for private data. The ignore file cannot protect content already tracked in Git.
5. Merge the verified branch into `main` and verify the published revision. Keep model weights, voice samples, generated media and user-specific configuration out of release commits.
