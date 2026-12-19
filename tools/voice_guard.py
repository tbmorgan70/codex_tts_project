"""Keep Formant voice assets out of Git. Requires only Python 3.11 and Git."""
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys


# Immutable tips verified clean after removing the original recordings. Older
# snapshots contain the previous starter layout. Never trust a moving branch,
# a local tracking ref or the tip alone as evidence that its ancestry is safe.
CLEAN_HISTORY = (
    "974e6806e3a047095c35e28f0b04daa3612aeba6",
    "ebc7b97fef00b969e1749295aae6b6dde831a1ed",
)
PRIVATE = set("""
input voices output notes references prepared designs previews recordings
samples custom-voices beat-sync punch formant-data codex_tts_project
.cache .tmp __pycache__ .pytest_cache .idea .vscode
""".split())
SOURCE = set(".py .ps1 .cmd .sh .cs .js .ts .html .css .svg .md .yml .yaml .toml".split())
PUBLIC = set("""
.gitignore .gitattributes requirements_studio.txt requirements_qwen.txt
requirements_xtts.txt environment_qwen.lock.txt settings.example.json
settings.qwen.example.json input/preset_voice_demo.txt input/sample_text.txt
""".split())
MARKERS = {"voices/.gitkeep", "output/.gitkeep"}
STAMP = "# Formant voice guard v1"
COPY = "formant_voice_guard.py"


class Blocked(Exception):
    pass


def git(*args, data=b""):
    return subprocess.run(["git", "--no-replace-objects", *args], input=data,
                          stdout=subprocess.PIPE, check=True).stdout


def check_path(name):
    if name in PUBLIC or name in MARKERS:
        return
    parts = [p.casefold().rstrip(" .") for p in name.replace("\\", "/").split("/")]
    if (any(p in PRIVATE or p.startswith((".venv", ".env")) for p in parts)
            or parts[-1] == "formant-github-support.md"
            or Path(parts[-1]).suffix not in SOURCE):
        raise Blocked(f"Private folder or non-source file: {name!r}")


def check_content(name, content):
    if name in MARKERS and content.strip():
        raise Blocked(f"Directory marker must stay empty: {name!r}")
    if b"\x00" in content or content.startswith((b"RIFF", b"RF64", b"fLaC", b"OggS", b"ID3")):
        raise Blocked(f"Audio or binary data in {name!r}")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Blocked(f"Non-UTF-8 data in {name!r}") from None
    if text.startswith("version https://git-lfs.github.com/spec/") or re.search(
            r"data:audio/[a-z0-9.+_-]+(?:;[^,\s]*)?,|[a-z0-9+/]{4096}", text, re.IGNORECASE):
        raise Blocked(f"Embedded media or Git LFS pointer in {name!r}")
    # A renamed sidecar can still contain transcripts, prompts and voice names.
    if text.lstrip().startswith("{"):
        try:
            info = json.loads(text)
        except ValueError:
            return
        if isinstance(info, dict) and (
                "settings" in info or "line_frames" in info or "punch_lines" in info
                or {"text", "description"} <= info.keys()
                or {"engine", "text"} <= info.keys()
                or {"model", "samples"} <= info.keys()
                or {"batch", "options", "take"} <= info.keys()):
            raise Blocked(f"Voice or recording metadata in {name!r}")


def inspect_trees(trees):
    blobs = {}
    for tree in set(trees):
        for row in git("ls-tree", "-rz", tree).split(b"\0"):
            if not row:
                continue
            header, path = row.split(b"\t", 1)
            mode, kind, oid = header.split()
            name = path.decode("utf-8")
            check_path(name)
            if kind != b"blob" or mode not in (b"100644", b"100755"):
                raise Blocked(f"Unsupported link or submodule: {name!r}")
            # Check every path, but read identical content just once. Directory
            # markers have the strictest content rule, even for duplicate blobs.
            if oid not in blobs or name in MARKERS:
                blobs[oid] = name
    if not blobs:
        return
    # Inspect Git's actual objects, even if working files differ or were deleted.
    with subprocess.Popen(["git", "--no-replace-objects", "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as proc:
        try:
            for oid, name in blobs.items():
                proc.stdin.write(oid + b"\n")
                proc.stdin.flush()
                actual, kind, size = proc.stdout.readline().split()
                if actual != oid or kind != b"blob" or int(size) > 4 * 1024 * 1024:
                    raise Blocked(f"Unreadable or unusually large source file: {name!r}")
                content = proc.stdout.read(int(size))
                if len(content) != int(size) or proc.stdout.read(1) != b"\n":
                    raise Blocked("Incomplete Git object")
                check_content(name, content)
        finally:
            proc.stdin.close()
            proc.stdout.close()
    if proc.returncode:
        raise Blocked("Git could not read every object")


def check_push(lines):
    tips = set()
    for line in lines:
        _, new, _, _ = line.split()
        if not new.strip(b"0"):  # Deleting a remote ref sends no new history.
            continue
        tips.add(git("rev-parse", "--verify", new.decode("ascii") + "^{commit}").strip())
    if not tips:
        return
    bases = git("cat-file", "--batch-check=%(objectname) %(objecttype)",
                data=("\n".join(CLEAN_HISTORY) + "\n").encode()).splitlines()
    tips.update(b"^" + line.split()[0] for line in bases if line.endswith(b" commit"))
    trees = git("rev-list", "--no-commit-header", "--format=%T", "--stdin",
                data=b"\n".join(tips) + b"\n")
    inspect_trees(trees.decode("ascii").splitlines())


def install():
    config = subprocess.run(["git", "config", "--get", "core.hooksPath"], stdout=subprocess.PIPE)
    if config.returncode != 1:
        raise Blocked("Custom core.hooksPath or unreadable Git configuration. Existing hooks left alone.")
    folder = Path(os.fsdecode(git("rev-parse", "--git-path", "hooks").strip())).resolve()
    folder.mkdir(exist_ok=True)
    executable = shlex.quote(Path(sys.executable).as_posix())
    # Keep an installed copy independent of the branch being checked out.
    files = {folder / COPY: (STAMP + "\n").encode() + Path(__file__).read_bytes()}
    for action in ("pre-commit", "pre-push"):
        command = f'exec {executable} -I "${{0%/*}}/{COPY}" {action}'
        files[folder / action] = f"#!/bin/sh\n{STAMP}\n{command}\n".encode("utf-8")
    for path in files:
        if path.is_symlink() or (path.exists() and STAMP.encode() not in path.read_bytes().splitlines()[:2]):
            raise Blocked(f"Existing hook left intact: {path.name}. Install manually as documented.")
    for path, data in files.items():
        path.write_bytes(data)
        path.chmod(0o755)
    print("Formant voice checks installed for commits and pushes in this repository.")


def main():
    action = sys.argv[1:] or ["check"]
    if action == ["install"]:
        install()
    elif action == ["pre-push"]:
        check_push(sys.stdin.buffer)
    elif action in (["check"], ["pre-commit"]):
        inspect_trees([git("write-tree").decode("ascii").strip()])
    else:
        raise Blocked("Usage: python tools/voice_guard.py [install|check]")


if __name__ == "__main__":
    try:
        main()
    except (Blocked, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"Formant stopped Git. {error}\n"
                 "Keep voices, audio and take metadata local. Check the index and outgoing history.")
