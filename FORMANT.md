# Formant studio guide

[Install](INSTALL.md) · [Make a take](#make-a-take) · [Voice Designer](#voice-designer) · [Punch In](#punch-in) · [Beat Sync](#beat-sync-for-ableton-live) · [Reference audio](#working-with-a-reference) · [Files and settings](#performance-and-storage)

## Open the studio

Double-click **Start Formant.cmd** in the repository root after [installation](INSTALL.md). It opens [Formant on this PC](http://127.0.0.1:8765/). If the server is already running, the launcher opens it without starting another copy. Close the tab whenever you like. **Stop Formant.cmd** stops the background server once no render is active. To stop a foreground launch, press Ctrl+C in its console.

There is no public link or startup service. The studio binds to IPv4 loopback and expects a single trusted user on this Windows PC. Other local processes can access the service. Keep it on loopback.

## Make a take

1. **Start with a script, a sample, or both.** Type in Script, import a UTF-8 TXT or Markdown file, or drop one script and one recording together. Markdown is read as plain text. The three dots beside Import script open the project's saved scripts. Start a new line where you want a pause. Use up to 12,000 characters and 250 lines per render. Imported scripts must fit within 100,000 bytes.
2. **Choose your voice.** Under Preset, click the voice name to choose from nine Qwen3-TTS voices. For one-click playback, [generate the preview clips](INSTALL.md#add-preset-auditions) once. Choose Custom for saved voices. For XTTS v2, choose Reference, then browse or select an existing voice folder. The preview plays the first clip. Generation uses the whole selected set.
3. **Direct the performance.** Choose the script language. Try Warm, 0.95× speed and a direction like “Keep the first sentence close and quiet. Let the last two words ring out.” On Qwen, emotion, tone, expressiveness and cadence are requests to the model. Their strength varies by speaker and seed. XTTS uses the speaker sample and three delivery presets.
4. **Generate speech** with Ctrl+Enter, or click the arrow beside Generate speech to compare three takes. Qwen compares Natural, Calm and Excited. XTTS compares Focused, Natural and Expressive. The seed, script, voice and other settings are held constant. Use the rows in Recent takes to switch between them.
5. **Listen and export.** Click the waveform to seek. Use the loop button to repeat a passage from the beginning of the recording. Playback volume only affects monitoring. Download WAV saves the 24 kHz, 16-bit mono take. In Library, click a title to inspect its script and load its controls. Older WAVs without settings support playback and download.

## Voice Designer

1. Open [Voice Designer](http://127.0.0.1:8765/#designer). Lead with the most important traits. Try “Female, 55 years old, low alto with a slightly grainy texture, a soft Dublin accent and the relaxed timing of a storyteller.” The example buttons change the description and keep your audition script. Listen for the qualities you want. The model can miss details such as range, accent and age.
2. Give the voice one or two sentences in the selected language. Aim for 6–12 seconds with a mix of sounds and a natural pause. **Generate 3 samples** or press Ctrl+Enter. Qwen3-TTS VoiceDesign reads the same line three times with different seeds. Each run picks fresh seeds. You may hear three different voices or subtler changes in delivery.
3. Play A, B and C. Listen for clear words, a clean ending and a voice you want to hear again. **Save voice** gives that sample a name. You can keep several from one set. To explore a variation, choose a previous set from the Auditions menu, load its description and script, edit and generate again.
4. Under **My voices**, click **Use voice** to return to your current Studio script. You can also choose **Studio → Custom** at any time. Write a new line and generate speech. Speed, pitch, pauses, gain, language and seed are available. The saved sample guides delivery, so the preset emotion prompts and comparison menu are hidden. Your finished take works in Library and Beat Sync.

Formant follows [Qwen's Voice Design then Clone workflow](https://github.com/QwenLM/Qwen3-TTS#voice-design-then-clone). Qwen3-TTS Base uses the saved WAV and its audition transcript on each new rendering. No training is required. A misread word in an audition can interfere with reuse. Repeated performances may vary, especially across languages.

The design draft is separate from the Studio draft. Audition sets stay under `output/formant/designs/`. Each favorite has an independent folder under `output/formant/voices/` with the WAV, transcript, prompt, language, seed and source model revision. Keep those folders when backing up. The menu next to a favorite lets you download its WAV or reuse the description. A WAV alone does not contain the script or design settings.

## Punch In

Open [Punch In](http://127.0.0.1:8765/#punch) beside Beat Sync in Output, or select a take title in **Library** and choose **Punch In**. The saved take supplies the voice, language, performance settings and source script. Your current Studio settings can be different.

1. Select the line in the original script or click the corresponding part of the waveform. **Original** plays the selection. **In context** adds up to 1.25 seconds on each side for checking the joins. Turn it off to hear just the line.
2. Check the **Start** and **End** sliders. New multiline renders store the exact boundaries of each nonempty line. Pauses between lines stay outside the edit. Formant estimates boundaries in older recordings and between sentences in a single paragraph using text length and nearby quiet moments. Listen before committing an estimated cut. The reset arrow restores both boundaries.
3. Type the replacement line or leave it unchanged to try another delivery. **Generate 3 readings** uses three fresh seeds and the original voice. Each playback button selects that reading. Click **Original** to compare it with the source. Changing the words or timing requires a matching preview before saving.
4. Select **Save new take**. The edited WAV and script appear in Output and the Library. You can make another punch on that copy, run Beat Sync, or return to the untouched original. A different Studio draft stays intact.

The selection stays the same length. Formant matches the level, preserves pitch when adjusting speed and blends the edges over 8 ms inside the selection. Short readings can leave a pause. A reading that needs more than 2× speed is unavailable. Try fewer words or another round. All samples outside the selected interval are copied exactly.

Punch In uses the original mono 24 kHz, 16-bit recording, saved script and voice settings. Keep the original reference or saved custom voice available. Older WAVs without that information are playable in Library. The latest alternate set for each source reopens from the local cache under `.tmp/formant/punch/`. Saved takes and their scripts remain independent of that cache.

## Beat Sync for Ableton Live

1. Generate a vocal, or choose **Library → take title → Open in player**. Select **Beat Sync** beside Download WAV. The panel works on the take in Output even when your script has changed.
2. Match the tempo, number of bars and meter to your Live Set. The starting example is 128 BPM, four bars, 4/4. That gives a 7.500-second clip. The browser remembers your last grid.
3. Use **Start after** to leave space before the vocal in sixteenth-note steps. A value of 1 starts on the second beat in 4/4. Double-click the slider to reset. This offsets the entire recording, including any silence already in the source.
4. Press play and toggle **Click**. The first beat of each bar has a higher tone. The metronome stays out of the exported WAV. The grid fits the whole take and does not quantize individual words.
5. Choose **Drag to Live**. In the floating Windows window, drag the blue strip onto an audio track at a bar line. The title bar moves the window. Esc closes it. Alternatively, **Export WAV → Show in folder** selects the saved file for dragging from Explorer.

Match the BPM in Live and turn Warp off on the imported clip to keep the rendered timing. Live can apply warping on import depending on your preferences. See [Ableton's warping guide](https://www.ableton.com/en/manual/audio-clips-tempo-and-warping/). If Windows shows a forbidden cursor, check [whether Live is running as administrator](https://help.ableton.com/hc/en-us/articles/360011998859-Unable-to-import-files-when-Live-is-run-as-administrator-Windows).

| Vocal timing | Behavior |
| --- | --- |
| Auto fit | Keeps the original speed and pads the end with silence when possible. Speeds up longer vocals with pitch preserved. |
| Fill bars | Stretches or compresses the take across the time remaining after the lead-in. |
| Keep speed | Leaves the take at its original speed. Suggests more bars if needed. |

The panel accepts 30–300 quarter notes per minute, up to two decimal places, and 1–64 bars up to four minutes. In 6/8 the click counts eighths. Speed changes above 20% trigger a listening reminder. Requests beyond 0.5×–2× require a different fit or bar count. Pronounced stretching can affect vocal quality.

Exports are separate 24-bit mono WAVs in `output/formant/beat-sync/` with tempo, bars and meter in their names. Select 48 kHz, 44.1 kHz or the original 24 kHz. Upsampling does not add detail to the source. Re-exporting the same preview reuses the same file. The gap before the vocal and the silent tail count toward the total length. The studio leaves the original WAV and Live Set untouched.

## Working with a reference

Use speech you have permission to use. The uploader accepts WAV, MP3, M4A, FLAC and OGG files up to 25 MB and 3–60 seconds. A single, dry voice for 6–20 seconds works well. For a voice folder, keep each clip short and use unique file names. Leave the script empty with English selected to render “Take a breath. Feel the rhythm.” as an audition. This does not transcribe the sample.

The [Coqui Public Model License](https://huggingface.co/coqui/XTTS-v2/blob/main/LICENSE.txt) limits XTTS v2 and its generated output to non-commercial use. Check the applicable model terms and recording permissions before releasing material.

## Performance and storage

- Double-click a slider to reset it. Pitch is in semitones. FFmpeg's Rubber Band filter applies pitch changes and Qwen speed changes. XTTS uses native speed. Expressiveness has five instruction levels.
- Advanced controls include a seed, silence between sections, output gain and Qwen cadence. Peak protection limits output to 99% of full scale. Word-based time estimates are approximate. The player shows actual playback time.
- Automatic chooses the GPU with at least 4,800 MiB free for Qwen or 2,400 MiB for XTTS. Otherwise it selects the CPU. These are local heuristics. Choose CPU in Settings if a GPU render runs out of memory. Each job loads one model and releases it when the job ends. CPU generation of long scripts can take a while.
- The browser remembers the last draft on this origin. New renders go to `output/formant/` as matching WAV and JSON files containing script and settings. The library also reads the old output and Qwen folders. Uploads are kept as local mono WAVs in `output/formant/references/`. Original input files stay unchanged. Moving a reference can break a saved take's link to it.
- Uploaded references and saved scripts can contain private information. The app uses no online speech service. Removing a file from the original source folder does not remove a saved copy, a take, or the browser draft.

## When something goes wrong

| Symptom | First thing to try |
| --- | --- |
| Generate is disabled | Open Settings. Check the selected model is installed. For Custom, choose a saved voice. For Reference, select a recording. |
| The right words have the wrong delivery | Compare with the same seed and a single change in direction. Keep punctuation simple. With Custom, check the audition was read correctly. |
| An edit starts halfway through a word | Listen with **In context** and adjust Start and End before generating again. Plan one phrase per line for the next take. |
| Punch In cannot find the voice | Restore the original reference or favorite with its original relative path and file name. The edited WAV remains playable on its own. |
| The vocal sounds rushed | Give it more bars, shorten the text or choose **Keep speed**. Check the lead-in before stretching. |
| The clip drifts in Live | Confirm meter and BPM, turn Warp off for the exported clip and align the **start of the WAV** with the bar line. The lead-in is already printed. |

For dependency and model issues see [Installation and troubleshooting](INSTALL.md#troubleshooting). For repeatable batch work see the [command-line guide](docs/VOICE_WORKFLOW.md).