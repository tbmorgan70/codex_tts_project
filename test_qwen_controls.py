"""Regression checks for text preservation and safe preset controls (no downloads)."""
import tempfile
from pathlib import Path
import unittest

from run_qwen import MODEL, free_output, instructions, split_text, validate


class ControlsTests(unittest.TestCase):
    def config(self, **changes):
        return {"model_name": MODEL, "output_wav": "output/demo.wav", **changes}

    def test_chunking_preserves_words_and_sentence_boundaries(self):
        text = 'One sentence ends here.\nAnother sentence has quite a few words. ' * 12
        chunks = split_text(text, 75)
        self.assertEqual(" ".join(chunks), " ".join(text.split()))
        self.assertTrue(all(0 < len(chunk) <= 75 for chunk in chunks))
        self.assertTrue(chunks[0].endswith("."))

    def test_chunking_preserves_unbroken_long_text(self):
        text = "x" * 201
        chunks = split_text(text, 50)
        self.assertEqual("".join(chunks), text)
        self.assertTrue(all(len(chunk) <= 50 for chunk in chunks))

    def test_instruction_control_changes_only_emotion(self):
        calm = instructions(self.config(emotion="calm", pace="slow", instruct="Enunciate clearly."))
        excited = instructions(self.config(emotion="excited", pace="slow", instruct="Enunciate clearly."))
        self.assertNotEqual(calm, excited)
        self.assertEqual(calm.split("Use a slower")[1], excited.split("Use a slower")[1])

    def test_reject_ignored_or_wrong_model_controls(self):
        cases = [
            {"speed": 1.2}, {"model_name": "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"},
            {"voice": "fake"}, {"generation": {"temperatur": 0.9}},
            {"generation": {"temperature": float("nan")}}, {"seed": True},
            {"chunk_chars": 0}, {"generation": {"top_p": 1.1}},
        ]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                validate(self.config(**case))

    def test_retains_audio_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "demo.wav"
            path.write_bytes(b"existing recording")
            path.with_name("demo_2.json").write_text("{}")
            self.assertEqual(free_output(path).name, "demo_3.wav")
            self.assertEqual(path.read_bytes(), b"existing recording")


if __name__ == "__main__":
    unittest.main()
