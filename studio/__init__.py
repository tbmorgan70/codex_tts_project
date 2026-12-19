"""Formant local speech workstation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output" / "formant"
PREVIEWS = OUTPUT / "previews"
DESIGN_SLOTS = ("A", "B", "C")
COMPARISONS = {"qwen": ("natural", "calm", "excited"), "xtts": ("focused", "natural", "expressive")}
UPLOADS = OUTPUT / "references"
WORK = ROOT / ".tmp" / "formant"
XTTS = Path.home() / "AppData/Local/tts/tts_models--multilingual--multi-dataset--xtts_v2"
