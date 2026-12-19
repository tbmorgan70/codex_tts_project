# <img src="studio/web/mark.svg" width="34" alt=""> Formant

**A local voice studio for Windows.** Write a script, direct a performance, replace a line and bring a finished vocal into Ableton Live. Formant runs in your browser on this PC. The speech engines run locally after setup.

[Install on Windows](INSTALL.md) · [Studio guide](FORMANT.md) · [Command line](docs/VOICE_WORKFLOW.md) · [Development and tests](docs/DEVELOPMENT.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

## What's in v0.3.0

| Tool | What you can do | What you keep |
| --- | --- | --- |
| [Beat Sync](FORMANT.md#beat-sync-for-ableton-live) | Set tempo, bars, meter and lead-in. Preview against a click. Pad, stretch or keep the original speed. | A separate 24-bit WAV at 24, 44.1 or 48 kHz, ready for a Live audio track. |
| [Voice Designer](FORMANT.md#voice-designer) | Describe a voice. Hear three readings of the same audition script. Name and save any favorites. | A reusable Custom voice with its sample, transcript and design settings. |
| [Punch In](FORMANT.md#punch-in) | Select a line, adjust its boundaries and compare three replacements in context using the original voice. | A new take of exactly the same length. The original stays available and samples outside the edit stay identical. |

## Start here

**New install** · Follow the [Windows setup instructions](INSTALL.md). Start with the preset model for nine voices, written direction and comparison renders. Add the Voice Designer pair for original voices or XTTS v2 for authorized reference recordings. Each is a separate download.

**Already set up** · Double-click **Start Formant.cmd** in the repository root. Open [127.0.0.1:8765](http://127.0.0.1:8765/) if the browser stays closed. Use **Stop Formant.cmd** after the last render finishes.

**Coming from the old nested folders** · Use a fresh checkout alongside the existing one. Follow the [migration checklist](INSTALL.md#move-an-existing-project) before moving any local material.

## Make a four-bar vocal

1. In **Studio**, choose **Preset → Ryan** and type these two lines. Newlines give Punch In exact edit boundaries.

   > Stay with the rhythm.<br>
   > Let the last light fade.

2. Choose **Calm**, set the tone to **Warm** and try the direction “Hold back on the first line. Let the last word open up.” Press **Ctrl+Enter**. Use the arrow beside **Generate speech** to compare three styles.
3. In **Punch In**, choose the second line. Change it to “Let the whole room shake.” Compare A, B and C with **In context** enabled. Select **Save new take**.
4. Open **Beat Sync**. At 128 BPM, four bars of 4/4 give exactly **7.5 seconds**. Choose **Auto fit**, preview with **Click**, then use **Drag to Live** or **Export WAV**. The click stays out of the file.

Beat Sync fits the whole clip. Individual words keep their relative timing. Live receives a WAV through a Windows file drag or an ordinary import. Formant does not change your Live Set.

## Choose a voice source

| Source in Formant | Model | Best for |
| --- | --- | --- |
| Preset | Qwen3-TTS 1.7B CustomVoice | Named voices with emotion, tone, pace, expressiveness and free-form direction |
| Voice Designer → Custom | Qwen3-TTS 1.7B VoiceDesign + Base | Designing a new voice and reusing the saved performance on new scripts |
| Reference | XTTS v2 | An authorized sample or folder of clips, with Focused, Natural and Expressive delivery |

Import UTF-8 TXT or Markdown, paste a script, or drop a script and recording together. An English reference without text uses a short audition line. Formant does not transcribe recordings. Speed, pitch, pauses, gain and seed controls are available in the studio. The **Library** keeps rendered takes and their settings.

## Local files and permissions

- Use recordings you have permission to use. Review the [XTTS v2 model license](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt) before working with that engine and check the terms for your chosen [Qwen models](https://github.com/QwenLM/Qwen3-TTS).
- The app listens on IPv4 loopback for a single trusted user. Keep it local. Other processes on this PC can reach it.
- Back up `input/`, `voices/`, `output/` and your personal settings separately. A saved voice needs its entire folder. A take needs its WAV, matching JSON and original voice source for later edits. Browser drafts live in that browser profile.
- This is a source-only repository. Formant ignores private data by default. The Windows setup installs local Git checks for commits and pushes, including files deleted in a later commit. On an existing clone, run `python -I tools/voice_guard.py install` once. See [Keeping voices local](docs/PRIVACY.md) for coverage and limits.

For the layout, test commands and release checks, see [Development](docs/DEVELOPMENT.md).
