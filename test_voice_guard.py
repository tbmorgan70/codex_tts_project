"""Exercise real Git commits and pushes using only disposable local repositories."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave


ROOT = Path(__file__).resolve().parent
GUARD = ROOT / "tools" / "voice_guard.py"


@unittest.skipUnless(shutil.which("git"), "Git is required for local hook tests")
class VoiceGuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="Formant guard ")
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0")
        self.git("init", "--quiet", "--template=", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "core.ignorecase", "false")
        shutil.copyfile(ROOT / ".gitignore", self.repo / ".gitignore")
        self.write("README.md", b"# Test\n")
        self.run_command(sys.executable, "-I", str(GUARD), "install")
        self.git("add", ".")
        self.git("commit", "-qm", "Safe initial files")

    def run_command(self, *args, blocked=False):
        result = subprocess.run(args, cwd=self.repo, env=self.env, capture_output=True,
                                text=True, errors="replace", timeout=30)
        if blocked:
            self.assertNotEqual(result.returncode, 0, args)
            self.assertIn("Formant stopped Git", result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def git(self, *args, **kwargs):
        return self.run_command("git", *args, **kwargs)

    def write(self, path, data):
        dest = self.repo / path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)

    @staticmethod
    def audio():
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(b"\0\0" * 480)
        return buf.getvalue()

    def test_bulk_stage_skips_private_data(self):
        for name in ("input/private.txt", "voices/actor/prepared/voice.WAV",
                     "output/formant/voices/id/info.json", "output/formant/references/clip.wav",
                     "output/formant/designs/id/A.wav", "output/formant/beat-sync/export.wav",
                     ".tmp/formant/punch/alternate.wav", "output/qwen/sidecar.json",
                     "voices/subfolder/name.md", "output/formant/notes.py",
                     "copy.WaV", "Demo.Mp3", "take.aiff", "clip.OPUS", "backup.bundle",
                     "session.als", "archive.zip", "embedding.npy", "settings.json"):
            self.write(name, b"private")
        self.write("studio/change.py", b"# code\n")
        self.git("add", "-A")
        self.assertEqual(self.git("diff", "--cached", "--name-only").strip(), "studio/change.py")

    def test_force_added_paths_and_disguised_content(self):
        for name, data in [
            ("voice.WaV", b"not audio yet"), ("output/formant/script.md", b"private"),
            ("VoIcEs/person.md", b"private"), ("favorite.json", b"{}"),
            ("voices/.gitkeep", b"not empty"), ("renamed.md", self.audio()),
            ("custom.py", b'{"text":"sample","description":"test"}'),
            ("take.md", b'{"settings":{},"line_frames":[]}'),
            ("pointer.md", b"version https://git-lfs.github.com/spec/v1\n"),
        ]:
            with self.subTest(name=name):
                self.write(name, data)
                self.git("add", "-f", "--", name)
                self.git("commit", "-qm", "Should fail", blocked=True)
                self.git("restore", "--staged", "--", name)

    def test_inspects_index_instead_of_working_copy(self):
        self.write("README.md", self.audio())
        self.git("add", "README.md")
        self.write("README.md", b"# Looks safe now\n")
        self.git("commit", "-qm", "Should fail", blocked=True)

    def test_guard_source_is_safe_but_embedded_audio_is_not(self):
        self.write("guard.py", GUARD.read_bytes())
        self.git("add", "guard.py")
        self.git("commit", "-qm", "Guard source")
        self.write("preview.html", b"data:" + b"audio/wav;base64,UklGRg==")
        self.git("add", "preview.html")
        self.git("commit", "-qm", "Should fail", blocked=True)

    def test_push_checks_intermediate_commits_and_tags(self):
        # File protocol only. Even a failure of the safeguard cannot publish anything.
        self.git("init", "--quiet", "--bare", "--template=", "receiver.git")
        self.git("push", "./receiver.git", "main")
        clean = self.git("rev-parse", "HEAD").strip()
        self.write("sample.md", self.audio())
        self.git("add", "sample.md")
        self.git("commit", "--no-verify", "-qm", "Bypass commit hook in test")
        self.git("rm", "-q", "sample.md")
        self.git("commit", "-qm", "Clean tip")
        self.git("tag", "-a", "candidate", "-m", "Test")
        self.git("push", "./receiver.git", "main", blocked=True)
        self.git("push", "./receiver.git", "candidate", blocked=True)
        self.assertEqual(self.git("ls-remote", "./receiver.git", "refs/heads/main").split()[0], clean)
        self.assertFalse(self.git("ls-remote", "./receiver.git", "refs/tags/candidate"))

    def test_install_preserves_foreign_hooks(self):
        other = self.repo / ".git/hooks/pre-push"
        other.write_bytes(b"#!/bin/sh\n# existing hook\n")
        self.run_command(sys.executable, "-I", str(GUARD), "install", blocked=True)
        self.assertEqual(other.read_bytes(), b"#!/bin/sh\n# existing hook\n")
        self.git("config", "core.hooksPath", "another")
        self.run_command(sys.executable, "-I", str(GUARD), "install", blocked=True)
        self.assertFalse((self.repo / "another").exists())
