# Changelog

## Unreleased

### Voice privacy

- Default to source files and reviewed examples. Ignore local references, custom voices, take metadata, generated recordings, archives and model data.
- Install repository-local commit and push checks during Windows setup. The push check inspects intermediate commits as well as the final version. [Install on an existing checkout](docs/PRIVACY.md).
- Added offline Git tests using synthetic fixtures and temporary local repositories.

## v0.3.0 - 2026-12-19

Formant adds a local Windows voice studio to the existing command-line tools. [Installation](INSTALL.md) · [Studio guide](FORMANT.md) · [Migration](INSTALL.md#move-an-existing-project)

### Beat Sync

- Fit a complete vocal to a chosen BPM, bar count and meter. Set a lead-in in sixteenth-note increments. Audition with a metronome that stays out of the export.
- Select Auto fit, Fill bars or Keep speed. Pitch-preserving stretching is limited to 0.5×–2×. The panel asks for a different fit when the requested change is out of range.
- Export a separate 24-bit mono WAV at 24, 44.1 or 48 kHz with tempo, meter and bar count in the filename. Use the Windows drag window to place it on an Ableton Live track or import it from Explorer.

### Voice Designer

- Describe an original voice, supply an audition script and generate three seeded Qwen3-TTS VoiceDesign samples.
- Reopen auditions, save multiple favorites and use them from Studio → Custom. Each saved voice keeps its own audio, transcript and design metadata. Qwen3-TTS Base uses that pair to read new lines.

### Punch In

- Select a line in the script or waveform, listen in context, adjust the cut and generate three alternate readings with the recorded voice settings.
- New takes store line boundaries. Older eligible takes use adjustable estimates. A missing reference or favorite must be restored before regeneration.
- Save a new take with the updated text and the original duration. Level matching, time adjustment and edge blends stay inside the selected interval. The original and all samples outside the edit are preserved.

### Studio and engines

- Added a loopback web app, Windows start and stop launchers, script and audio import, slider controls, waveform playback, a searchable take library and cancellable renders.
- Added nine Qwen preset voices, emotion and pace prompts, comparison takes and a model download command for presets, designer models or both.
- Integrated XTTS v2 reference preparation for single files and voice folders. The CLI reuses prepared copies. The web worker prepares temporary copies.
- Updated the fresh XTTS install to pair Coqui TTS 0.27.5 with Transformers 4.57.3. Added model-free tests and optional synthesis checks.

### Upgrade notes

- **The repository layout changed.** Run the app and both CLIs from the root. The duplicate starter directories, machine settings, logs and recordings are absent from this version. Earlier commits retain their original contents.
- Install into a separate checkout before migrating private inputs, references, generated voices and take metadata. Follow the [migration checklist](INSTALL.md#move-an-existing-project). Model weights and generated preview clips are installed locally.

## v0.2.0 - 2026-08-01

### Added

- File-based scripts through the optional `text_file` setting.
- `speed` control for faster or slower output.
- Three named generation presets: `focused`, `natural`, and `expressive`.
- Optional `seed` for repeatable comparison renders.
- Multi-reference voice input: `speaker_wav` can now be one audio file or a folder of WAV, MP3, FLAC, M4A, and OGG clips.
- `docs/VOICE_WORKFLOW.md` with reference preparation and generation guidance.

### Changed

- `run_xtts.py` passes selected generation controls to XTTS and reports the chosen reference files, preset, seed, and settings.
- `settings.example.json` now documents the current workflow controls.

### Validated

- Generated focused, natural, and expressive takes from one text using the same five-reference voice folder, fixed seed, and speed.
