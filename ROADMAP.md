# Formant roadmap

[Beat Sync](FORMANT.md#beat-sync-for-ableton-live), [Voice Designer](FORMANT.md#voice-designer) and [Punch In](FORMANT.md#punch-in) are in [v0.3.0](CHANGELOG.md). The ideas below are candidates for later work. They have no scheduled release.

## Current limits

- Beat Sync fits a whole clip. The singer's syllables may still fall between beats.
- Punch In can estimate cuts on older takes. The safest input is a script with one phrase per line.
- A saved voice depends on its audition audio and exact transcript. A misread audition can carry through into later takes.
- A project spans folders and a browser draft. Moving only the WAV loses editing context.

## Ideas to evaluate

| Idea | A useful first test |
| --- | --- |
| Portable project folders | Reopen a song on a second PC with the same scripts, favorites, references and edit boundaries. |
| Word-level Punch In | Correct a name without changing either neighboring word. |
| Pronunciation dictionary | Keep a difficult name consistent across a dozen lines and multiple voices. |
| Multi-voice scenes | Assign a voice to each line and export separate tracks that line up in Live. |
| Second-line audition | Test each designed voice on a question and a difficult phrase before saving it. |
| Blind A/B/C playback | Match listening levels and switch at the same word before revealing the settings. |
| Reference check | Flag clipping, long pauses and noise before saving a voice. Keep the original recording. |
| Saved delivery settings | Reuse a favorite combination of cadence, seed and direction on a new script. |

## Model evaluation

Two possible experiments are performance guidance from a separate authorized reading and a lightweight CPU voice for draft timing. Evaluate each candidate separately before integrating it. Check its license, Windows support, peak memory use and offline operation. Use the same short station ID, 30-second passage with names and longer script for every comparison. Record first and subsequent render times, listen at matched volume and keep one failure case alongside the strongest take.