"""Frame-aligned, non-destructive line replacements for Formant takes."""
import datetime
import hashlib
import json
import re
import secrets
import tempfile
import threading
from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import catalog, beats, OUTPUT, WORK, DESIGN_SLOTS

DRAFTS = WORK / "punch"
RATE = 24000
MIN_LINE = RATE // 10
FADE = round(.008 * RATE)
save_lock = threading.Lock()


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    take: str = Field(pattern=r"^[0-9a-f]{24}$")
    revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    index: int = Field(ge=0)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    text: str = Field(min_length=1, max_length=12000)
    device: Literal["auto", "cpu", "cuda:0"] = "auto"

    @field_validator("text")
    @classmethod
    def single_line(cls, value):
        value = value.strip()
        if not value or "\0" in value or len(value.splitlines()) != 1:
            raise ValueError("Write one nonempty replacement line.")
        return value


def spans(text):
    """Retain character offsets, including original whitespace between lines."""
    rows, pos = [], 0
    for line in text.splitlines(keepends=True):
        if line.strip():
            rows.append((pos + len(line)-len(line.lstrip()), pos + len(line.rstrip())))
        pos += len(line)
    if len(rows) > 1:
        return rows
    # Imported scripts and single paragraphs may have been spoken in one pass.
    offsets = [0]
    for match in re.finditer(r"""[.!?]+['"”’)]*(?=\s|$)|[。！？]+[」』”’]*""", text):
        offsets.append(match.end())
    offsets.append(len(text))
    return [(a + len(part) - len(part.lstrip()), a + len(part.rstrip()))
            for a, b in zip(offsets, offsets[1:]) if (part := text[a:b]).strip()]


def estimate(parts, pcm):
    """Snap length-weighted sentence breaks to nearby quiet 40 ms windows."""
    if len(parts) == 1 or len(pcm) < MIN_LINE * len(parts):
        return [[0, len(pcm)]]
    step = RATE // 100
    x = pcm[:len(pcm)//step*step].astype(np.float32).reshape(-1, step)
    energy = np.convolve((x*x).mean(axis=1), np.ones(4)/4, mode="same")
    levels = 10 * np.log10(energy + 1)
    levels = np.maximum(levels, levels.max() - 45)
    weights = np.array([len(re.sub(r"\s", "", part)) + 3 for part in parts])
    expected = weights.cumsum() * len(pcm) / weights.sum()
    cuts = [0]
    for i, center in enumerate(expected[:-1]):
        left = cuts[-1] + MIN_LINE
        right = len(pcm) - (len(parts)-1-i) * MIN_LINE
        center = np.clip(center, left, right)
        radius = min(RATE*.75, (expected[i+1]-cuts[-1])*.21)
        lo = int(np.ceil(max(left, center-radius)/step))
        hi = int(min(right, center+radius)/step)
        if lo >= hi:
            cuts.append(round(center))
            continue
        grid = np.arange(lo, hi+1)
        costs = levels[grid] + 14 * ((grid*step-center)/radius)**2
        cuts.append(int(grid[costs.argmin()])*step)
    cuts.append(len(pcm))
    return [[a,b] for a,b in zip(cuts,cuts[1:])]


def source(key):
    path = catalog.recordings().get(key)
    if not path:
        raise ValueError("That recording is no longer available.")
    meta = path.with_suffix(".json")
    if not catalog.valid(meta, path.parent):
        raise ValueError("Punch In needs a take with its original script and voice settings.")
    raw = meta.read_bytes()
    info = json.loads(raw.decode("utf-8-sig"))
    settings = info["settings"]
    if path.parent.name == "qwen":
        settings = catalog.describe(path, path.stat().st_mtime)["settings"]
    with sf.SoundFile(path) as wav:
        if wav.channels != 1 or wav.samplerate != RATE or wav.subtype != "PCM_16":
            raise ValueError("Open the original mono 24 kHz, 16-bit take in Formant.")
        pcm = wav.read(dtype="int16")
    digest = hashlib.sha256(raw)
    digest.update(pcm)
    text = settings["text"]
    if info.get("punch_lines"):
        rows = info["punch_lines"]
    else:
        offsets = spans(text)
        if not offsets or len(pcm) < MIN_LINE:
            raise ValueError("This take has no editable line.")
        frames = info.get("line_frames")
        exact = frames and len(frames) == len(offsets)
        if not exact:
            frames = estimate([text[a:b] for a,b in offsets], pcm)
            if len(frames) != len(offsets):
                offsets = [(0,len(text))]
        rows = [dict(lo=a, hi=b, start=start, end=end, estimated=not exact and len(frames)>1)
                for (a,b),(start,end) in zip(offsets,frames)]
    previous = 0
    for row in rows:
        if not (previous <= row["start"] < row["end"] <= len(pcm) and 0 <= row["lo"] < row["hi"] <= len(text)):
            raise ValueError("The script timing does not match this recording.")
        previous = row["end"]
    return settings, rows, pcm, digest.hexdigest()


def sheet(key):
    settings, rows, pcm, revision = source(key)
    lines = [dict(start=r["start"], end=r["end"], estimated=r["estimated"],
                  text=settings["text"][r["lo"]:r["hi"]], limits=limits(rows,i,len(pcm)))
             for i,r in enumerate(rows)]
    latest = None
    for path in sorted((DRAFTS / key).glob("*/draft.json"), key=lambda p:p.stat().st_mtime_ns, reverse=True):
        if catalog.valid(path, DRAFTS):
            draft = json.loads(path.read_text(encoding="utf-8"))
            if draft["revision"] == revision:
                latest = draft
                break
    return dict(revision=revision, lines=lines, frames=len(pcm), rate=RATE, minimum=MIN_LINE, draft=latest)


def limits(rows, i, length):
    """Protect timed neighbors. Only estimated boundaries may cross a suggested cut."""
    left, right = 0, length
    if i:
        prev = rows[i-1]
        left = prev["start"]+MIN_LINE if prev["estimated"] else prev["end"]
    if i+1 < len(rows):
        nxt = rows[i+1]
        right = nxt["end"]-MIN_LINE if nxt["estimated"] else nxt["start"]
    return left, right


def check_edit(edit):
    settings, rows, pcm, revision = source(edit.take)
    if revision != edit.revision:
        raise ValueError("The source changed. Reopen Punch In and review the line.")
    if edit.index >= len(rows):
        raise ValueError("Select an existing line.")
    i = edit.index
    left, right = limits(rows,i,len(pcm))
    if not left <= edit.start <= edit.end-MIN_LINE or edit.end > right:
        raise ValueError("Keep at least 100 ms of audio and stay inside the neighboring lines.")
    row = rows[i]
    text = settings["text"]
    if len(text) + len(edit.text) - (row["hi"]-row["lo"]) > 12000:
        raise ValueError("The edited script would exceed 12,000 characters.")
    return settings, rows, pcm


def controls(edit):
    from .jobs import Controls
    settings, _, _ = check_edit(edit)
    # Never take a voice, reference path, delivery or seed from the browser.
    data = {key:value for key,value in settings.items() if key in Controls.model_fields}
    data.update(text=edit.text, compare=False, device=edit.device, seed=secrets.randbits(32))
    return Controls(**data)


def speech_span(data):
    # Retain 30 ms either side of detectable speech for soft consonants.
    gate = max(.0005, np.max(np.abs(data))*.004)
    indices = np.flatnonzero(np.abs(data) > gate)
    if not indices.size:
        raise ValueError("No audible voice in this selection.")
    margin = int(.03 * RATE)
    return max(0, int(indices[0])-margin), min(len(data), int(indices[-1])+1+margin)


def conform(old, new):
    """Only the replacement is stretched, level matched and faded."""
    before = old.astype(np.float32)/32768
    after = new.astype(np.float32)/32768
    start, stop = speech_span(before)
    a, b = speech_span(after)
    core = after[a:b]
    room = stop-start
    speed = max(.85, len(core)/room)
    if speed > 2:
        raise ValueError("Too long. Shorten the words or widen the selection.")
    spoken = min(room, round(len(core)/speed))
    fitted = beats.fit_audio(core, RATE, RATE, beats.Plan(len(old),start,spoken,speed))
    def rms(x):
        return np.sqrt(np.mean(x*x))
    scale = np.clip(rms(before[start:stop])/max(1e-6,rms(fitted[start:start+spoken])),.5,2.)
    fitted *= min(scale, .99/max(1e-6,np.max(np.abs(fitted))))
    # The first and last frames of the splice exactly match the source.
    n = min(FADE, len(old)//2)
    fade = (.5-.5*np.cos(np.linspace(0,np.pi,n))).astype(np.float32)
    fitted[:n] = before[:n]*(1-fade) + fitted[:n]*fade
    fitted[-n:] = before[-n:]*fade + fitted[-n:]*(1-fade)
    return np.rint(fitted*32768).clip(-32768,32767).astype(np.int16), speed


def prepare(work, request, batch):
    edit = Edit(**request)
    _, _, pcm = check_edit(edit)
    folder = work / "fitted"
    folder.mkdir()
    options = []
    for slot in DESIGN_SLOTS:
        info = json.loads((work / (slot+".json")).read_text(encoding="utf-8"))
        audio, rate = sf.read(work / (slot+".wav"), dtype="int16")
        if rate != RATE:
            raise ValueError("Unexpected reading sample rate.")
        option = dict(slot=slot, seed=info["settings"]["seed"], seconds=len(audio)/rate)
        try:
            clip, speed = conform(pcm[edit.start:edit.end],audio)
            sf.write(folder / (slot+".wav"),clip,RATE,subtype="PCM_16")
            option.update(speed=speed, digest=hashlib.sha256(clip).hexdigest())
        except ValueError as error:
            option["error"] = str(error)
        options.append(option)
    if all("error" in item for item in options):
        raise ValueError(options[0]["error"])
    draft = dict(**request, batch=batch, options=options, model=info["model"], device_used=info["device"])
    (folder/"draft.json").write_text(json.dumps(draft,ensure_ascii=False),encoding="utf-8")
    return draft


def publish(work, draft):
    parent = DRAFTS / draft["take"]
    parent.mkdir(exist_ok=True, parents=True)
    (work / "fitted").rename(parent / draft["batch"])


def candidate(take, batch, slot):
    if not re.fullmatch("[a-f0-9]{24}", take) or not re.fullmatch("[a-f0-9]{32}", batch) or slot not in DESIGN_SLOTS:
        raise ValueError("Unknown reading.")
    folder = DRAFTS / take / batch
    path = folder / (slot+".wav")
    if not catalog.valid(path, DRAFTS) or not catalog.valid(folder/"draft.json", DRAFTS):
        raise ValueError("Reading unavailable. Generate again.")
    draft = json.loads((folder/"draft.json").read_text(encoding="utf-8"))
    if draft["take"] != take or draft["batch"] != batch:
        raise ValueError("Reading does not match this take.")
    return path, draft


def commit(take, batch, slot):
    path, draft = candidate(take,batch,slot)
    edit = Edit(**{k:draft[k] for k in Edit.model_fields})
    settings, rows, pcm = check_edit(edit)
    option = next(o for o in draft["options"] if o["slot"] == slot)
    clip, rate = sf.read(path, dtype="int16")
    if (rate != RATE or len(clip) != edit.end-edit.start or
            hashlib.sha256(clip).hexdigest() != option.get("digest")):
        raise ValueError("The preview has changed. Generate again.")
    pcm[edit.start:edit.end] = clip
    i = edit.index
    row = rows[i]
    text = settings["text"]
    new_text = text[:row["lo"]] + edit.text + text[row["hi"]:]
    delta = len(new_text) - len(text)
    row.update(hi=row["hi"]+delta, start=edit.start, end=edit.end, estimated=False)
    for other in rows[i+1:]:
        other.update(lo=other["lo"]+delta, hi=other["hi"]+delta)
    if i and rows[i-1]["end"] > edit.start:
        rows[i-1]["end"] = edit.start
    if i+1 < len(rows) and rows[i+1]["start"] < edit.end:
        rows[i+1]["start"] = edit.end
    settings = dict(settings,text=new_text)
    info = dict(settings=settings, model=draft["model"], sample_rate=RATE, seconds=len(pcm)/RATE,
                sections=[new_text[r["lo"]:r["hi"]] for r in rows], punch_lines=rows,
                punch=dict(parent=take, revision=edit.revision, batch=batch, index=i, slot=slot,
                           start=edit.start, end=edit.end, seed=option["seed"], speed=option["speed"],
                           device=draft["device_used"], fade_frames=FADE))
    with save_lock:
        # Retrying the same choice reuses the saved take.
        OUTPUT.mkdir(parents=True,exist_ok=True)
        suffix = f"-punch-{slot}-{batch}.wav"
        existing = next(OUTPUT.glob("*"+suffix),None)
        if existing:
            return catalog.key(existing)
        dst = OUTPUT / (datetime.datetime.now().strftime("%Y%m%d-%H%M%S") + suffix)
        with tempfile.TemporaryDirectory(dir=OUTPUT) as tmp:
            wav = Path(tmp) / dst.name
            sf.write(wav, pcm, RATE, subtype="PCM_16")
            wav.with_suffix(".json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf-8")
            wav.with_suffix(".json").rename(dst.with_suffix(".json"))
            wav.rename(dst)
        return catalog.key(dst)
