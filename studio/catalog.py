"""Local inventory. Clients get opaque keys, never arbitrary filesystem access."""
from functools import lru_cache
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import uuid

import numpy as np
import soundfile as sf

from . import ROOT, OUTPUT, UPLOADS
from run_qwen import LANGUAGES

AUDIO = {".mp3", ".m4a", ".ogg", ".wav", ".flac"}
LANGS = {
    "qwen": {k.capitalize(): k.capitalize() for k in sorted(LANGUAGES)},
    "xtts": dict(zip("en es fr de it pt pl tr ru nl cs ar zh-cn hu ko ja hi".split(),
                     "English Spanish French German Italian Portuguese Polish Turkish Russian Dutch Czech Arabic Chinese Hungarian Korean Japanese Hindi".split()))
}
LANGS["custom"] = LANGS["qwen"]
TONES = ["Neutral", "Warm", "Bright", "Intimate", "Confident", "Dry", "Gritty",
         "Authoritative", "Playful", "Mysterious", "Cinematic"]
DEMO = "Take a breath. Feel the rhythm."


def key(path):
    return hashlib.sha256(path.relative_to(ROOT).as_posix().encode()).hexdigest()[:24]


def valid(path, directory):
    return path.is_file() and path.resolve().is_relative_to(directory.resolve())


def scripts():
    return {key(f): f for f in sorted((ROOT / "input").glob("*.txt"))
            if valid(f, ROOT / "input") and 0 < f.stat().st_size <= 100000}


def references():
    base = ROOT / "voices"
    items = {}
    for path in sorted(base.glob("*")):
        if path.is_dir() and path.name != "prepared":
            clips = [f for f in sorted(path.glob("*")) if f.suffix.lower() in AUDIO and valid(f, base)]
        elif path.suffix.lower() in AUDIO and valid(path, base):
            clips = [path]
        else:
            continue
        if clips:
            items[key(path)] = (path.stem, clips)
    for path in sorted(UPLOADS.glob("*.wav")):
        if valid(path, UPLOADS):
            items[key(path)] = (path.stem[13:], [path])
    return items


def reference_list():
    return [dict(id=k, name=name, count=len(paths)) for k, (name, paths) in references().items()]


def save_upload(body, name):
    if Path(name).suffix.lower() not in AUDIO:
        raise ValueError("Choose a WAV, MP3, FLAC, OGG or M4A recording.")
    # Only accept audio through stdin. No filenames, playlists or network protocols.
    # The MOV demuxer often has to seek backwards after reading a trailing moov atom.
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "cache,pipe",
           "-format_whitelist", "wav,mp3,flac,ogg,mov,mp4,m4a,3gp,3g2,mj2",
           "-read_ahead_limit", "-1", "-i", "cache:pipe:0",
           "-vn", "-t", "61", "-ac", "1", "-ar", "24000", "-f", "f32le", "pipe:1"]
    result = subprocess.run(cmd, input=body, capture_output=True, timeout=35)
    if result.returncode or not result.stdout:
        raise ValueError("Can't decode this audio. Try exporting it as a WAV file.")
    samples = np.frombuffer(result.stdout, dtype="<f4")
    if not 3 * 24000 <= samples.size <= 60 * 24000:
        raise ValueError("Choose 3–60 seconds of clear speech. A 6–20 second clip works well.")
    if not np.isfinite(samples).all() or np.std(samples) < .0001:
        raise ValueError("No audible speech detected. Try another recording.")
    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^\w .()-]", "_", Path(name).stem)[:64].strip(" .") or "Reference"
    dst = UPLOADS / f"{uuid.uuid4().hex[:12]}_{stem}.wav"
    encoded = io.BytesIO()
    sf.write(encoded, samples, 24000, format="WAV", subtype="PCM_16")
    with dst.open("xb") as out:
        out.write(encoded.getvalue())
    return key(dst)


def recordings():
    base = ROOT / "output"
    return {key(f): f for folder in (base, base / "qwen", OUTPUT)
            for f in folder.glob("*.wav") if valid(f, base)}


@lru_cache(maxsize=512)
def describe(path, stamp):
    info = sf.info(path)
    settings = None
    engine = "XTTS v2"
    title = path.stem.replace("_", " ")
    voice, style = "Reference", ""
    if path.parent == OUTPUT:
        meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        settings = meta["settings"]
        if settings["engine"] == "qwen":
            voice, style, engine = settings["voice"], settings["emotion"], "Qwen3-TTS"
        elif settings["engine"] == "custom":
            voice, style, engine = settings["custom_name"], "Custom", "Qwen3-TTS"
        else:
            voice, style = settings["reference_name"], settings["preset"]
        if "punch" in meta:
            style += " · Punch " + meta["punch"]["slot"]
        title = settings["text"]
    elif path.parent.name == "qwen":
        engine = "Qwen3-TTS"
        if path.with_suffix(".json").exists():
            meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8-sig"))
            s = meta["settings"]
            voice, style = s["voice"], s["emotion"]
            title = meta["text"]
            settings = dict(engine="qwen", text=title.strip(), voice=voice, emotion=style,
                            direction=s.get("instruct", ""), language=s["language"],
                            pace=s.get("pace","normal"), gain=s["volume_db"],
                            pause=s["pause_ms"], seed=s["seed"])
    else:
        match = re.search(r"_(focused|natural|expressive)_", path.stem)
        if match:
            style = match.group(1)
    title = " ".join(title.split())
    return dict(id=key(path), title=title if len(title) <= 120 else title[:117]+"…", voice=voice,
                style=style[:1].upper()+style[1:], engine=engine, seconds=info.duration,
                rate=info.samplerate, date=int(stamp*1000), settings=settings,
                filename=path.name)


def library():
    takes = []
    for path in recordings().values():
        try:
            takes.append(describe(path, path.stat().st_mtime))
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            continue
    return sorted(takes, key=lambda a: a["date"], reverse=True)
