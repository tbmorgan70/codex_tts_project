# Keeping voices local

Use Git for the source code. Keep your voice library and its backups on storage you control. When you have separate studio and development folders, keep working audio in the studio folder. There is no need to copy it into the checkout to update the app.

## Activate protection in each clone

[Windows setup](../INSTALL.md) installs the checks when it finds a Git checkout. For an existing clone, a second computer or a development install, run these commands from the repository root with CPython 3.11 and Git on PATH.

~~~powershell
python -I tools/voice_guard.py install
python -I tools/voice_guard.py check
python -m unittest test_voice_guard -v
~~~

The installer puts a copy of [the checker](../tools/voice_guard.py) and two executable hooks in this repository's Git hooks directory. They remain active across branch switches. Installation leaves global Git settings alone. Run it again after updating the checker or moving your Python installation. If another hook or a custom `core.hooksPath` is present, the installer stops to avoid overwriting it. Keep the existing hook and have its maintainer chain both checks. The pre-push check needs the complete original standard input, including every ref update.

## Private data

| Keep local | What it can contain |
| --- | --- |
| `voices/`, `prepared/`, `output/formant/references/` | Original audio, prepared XTTS copies and studio uploads |
| `output/formant/designs/`, `output/formant/voices/` | Auditions, saved samples, names, prompts, transcripts and seeds |
| `output/`, including `qwen/` and `formant/` | Generated takes, metadata, punched edits, previews and Beat Sync exports |
| `input/`, `settings.json`, `settings.qwen.json` | Your scripts and personal settings |
| `.tmp/`, `.cache/`, model files, archives and Git bundles | Temporary readings, working data, downloaded models and backups |

**Public examples are tracked.** Create a new script under `input/` instead of editing the bundled demo files. Copy the example settings to the private settings filenames before editing. Avoid pasting transcripts or personal information into source files, commit messages, issues or pull requests.

## What gets checked

1. [Git ignore rules](../.gitignore) let ordinary staging pick up source code, documentation and specific public examples. Audio, sidecars and unfamiliar file formats stay untracked by default. Local data directories are excluded even when they contain source-like files.
2. The pre-commit hook checks the exact staged snapshot, including forced additions. It rejects private paths, non-source formats, unexpected links, binary or non-UTF-8 content, Git LFS pointers, common Formant metadata, embedded audio and files over 4 MiB. It reads Git objects locally without playing or uploading any recordings.
3. The pre-push hook checks each outgoing branch and tag before Git transfers objects. It examines every distinct snapshot after the two verified, recording-free history tips in the checker. A recording added in an earlier commit still blocks a push after a later deletion. A missing checker dependency or an unreadable Git object stops the operation.

## If a check blocks a commit or push

- For a staged file, use `git restore --staged -- "path/to/file"` to unstage it and keep the working copy. Review `git status --short` and `git diff --cached --name-only` before retrying.
- For an earlier local commit, keep a private backup. Start a clean branch from the current remote and bring over only reviewed source changes. Deleting a recording in a later commit leaves it in the earlier history.
- For an accidental public upload, stop pushing. Follow [GitHub's sensitive-data removal procedure](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository). Historical pull requests and cached objects can require separate cleanup.

## Limits

Git hooks are local. Git does not install them automatically when cloning. Use the setup above in every new clone. A direct website upload, an API client, a tool that skips Git hooks or deliberately bypassing a hook can still publish data. GitHub's [push rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets#push-rulesets) for file-type restrictions are unavailable for this public repository. These checks do not control cloud backup or sync software.
