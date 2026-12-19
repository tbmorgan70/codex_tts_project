"""Local audition sets and reusable, independently stored voice samples."""
import json
import re
import secrets
import shutil
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import OUTPUT, DESIGN_SLOTS, catalog

DESIGNS = OUTPUT / "designs"
VOICES = OUTPUT / "voices"
save_lock = threading.Lock()


class Design(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    engine: Literal["design"] = "design"
    description: str = Field(min_length=3, max_length=600)
    text: str = Field(min_length=3, max_length=240)
    language: str = "English"
    device: Literal["auto", "cpu", "cuda:0"] = "auto"
    seed: int = Field(default_factory=lambda: secrets.randbelow(2**32-2), ge=0, le=2**32-3)

    @field_validator("text", "description", mode="before")
    @classmethod
    def plain_text(cls, value):
        if not isinstance(value, str) or "\0" in value:
            raise ValueError("Enter plain text.")
        return " ".join(value.split())

    @field_validator("language")
    @classmethod
    def supported(cls, value):
        if value not in catalog.LANGS["qwen"]:
            raise ValueError("Choose a supported audition language.")
        return value


class Favorite(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    design: str = Field(pattern=r"^[0-9a-f]{32}$")
    slot: Literal["A", "B", "C"]
    name: str = Field(min_length=1, max_length=48, pattern=r"^[^\x00-\x1f\x7f]+$")


def metadata(base, key):
    if not re.fullmatch("[0-9a-f]{32}", key):
        return None
    folder = base / key
    path = folder / "info.json"
    files = ("sample",) if base == VOICES else DESIGN_SLOTS
    if not catalog.valid(path, base) or not all(catalog.valid(folder / (s + ".wav"), base) for s in files):
        return None
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        required = {"description", "text", "language", "date"}
        required.update(("name", "slot", "design") if base == VOICES else ("samples",))
        if isinstance(info, dict) and required <= info.keys():
            return dict(info, id=key)
    except (OSError, ValueError):
        pass
    return None


def inventory(base):
    entries = [meta for path in base.glob("*") if (meta := metadata(base, path.name))]
    return sorted(entries, key=lambda item: item["date"], reverse=True)


def library():
    return {"designs": inventory(DESIGNS), "favorites": inventory(VOICES)}


def publish(work, design_id):
    DESIGNS.mkdir(parents=True, exist_ok=True)
    (work / "auditions").rename(DESIGNS / design_id)


def save(item):
    with save_lock:
        source = metadata(DESIGNS, item.design)
        if not source:
            raise ValueError("Auditions unavailable. Refresh Voice Designer.")
        for existing in inventory(VOICES):
            if existing["design"] == item.design and existing["slot"] == item.slot:
                return existing
            if existing["name"].casefold() == item.name.casefold():
                raise ValueError("That voice name is taken. Choose another name.")
        sample = next(s for s in source["samples"] if s["slot"] == item.slot)
        voice_id = uuid.uuid4().hex
        info = {k: source[k] for k in ("description", "text", "language", "model", "revision")}
        info.update(item.model_dump(), **sample, date=int(time.time() * 1000))
        VOICES.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=VOICES) as tmp:
            # Publish a complete, self-contained favorite in a single rename.
            folder = Path(tmp) / voice_id
            folder.mkdir()
            shutil.copyfile(DESIGNS / item.design / (item.slot + ".wav"), folder / "sample.wav")
            (folder / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
            folder.rename(VOICES / voice_id)
        return dict(info, id=voice_id)
