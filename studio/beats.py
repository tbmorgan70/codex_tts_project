"""Non-destructive, sample-aligned vocal clips for the Beat Sync panel."""
from collections import OrderedDict
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import io
import math
import os
from pathlib import Path
import re
import subprocess
import threading
from typing import Literal
import uuid

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import FileResponse
import numpy as np
from pydantic import BaseModel, ConfigDict, Field
import soundfile as sf

from . import OUTPUT, WORK, catalog

router = APIRouter(prefix="/api/beats")
EXPORTS = OUTPUT / "beat-sync"
CACHE_LIMIT = 80 * 1024**2
RENDER_LOCK = threading.Lock()
CACHE_LOCK = threading.Lock()
CACHE = OrderedDict()


class BeatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    take: str = Field(pattern=r"^[a-f0-9]{24}$")
    bpm: float = Field(ge=30, le=300, multiple_of=.01)
    bars: int = Field(ge=1, le=64)
    meter: Literal["2/4", "3/4", "4/4", "5/4", "6/8", "7/4"] = "4/4"
    lead: float = Field(default=0, ge=0, le=448, multiple_of=.25)
    fit: Literal["auto", "fill", "keep"] = "auto"
    rate: Literal[24000, 44100, 48000] = 48000


@dataclass(frozen=True)
class Plan:
    frames: int
    lead: int
    spoken: int
    speed: float


def plan(request, src_frames, src_rate):
    """BPM and lead use quarter notes, even in 6/8. Round once for the whole clip."""
    q = request
    per_bar = Fraction(q.meter) * 4
    quarter = Fraction(q.rate * 60, 1) / Fraction(str(q.bpm))
    length = round(quarter * q.bars * per_bar)
    lead = round(quarter * Fraction(str(q.lead)))
    available = length - lead
    source = Fraction(src_frames * q.rate, src_rate)
    if length > 240 * q.rate:
        raise ValueError("Choose a shorter loop. The maximum duration is four minutes.")
    if available <= 0:
        raise ValueError("Move the start of the voice inside the clip.")
    if source <= 0:
        raise ValueError("This take has no audio.")
    speed = float(source / available)
    natural = round(source)
    if q.fit != "fill" and natural <= available:
        return Plan(length, lead, natural, 1.0)
    if q.fit == "keep" or speed > 2:
        minimum = 1 if q.fit == "keep" else 2
        bars = math.ceil((lead + source / minimum) / (quarter * per_bar))
        suggestion = (f"Try at least {bars} bars." if bars <= 64 else "Try a shorter take or lower BPM.")
        raise ValueError(f"The full vocal needs {speed:.2f}× speed. {suggestion}")
    if speed < .5:
        raise ValueError("That would slow the vocal below 0.50×. Use Auto fit to leave space at the end.")
    return Plan(length, lead, available, speed)


def fit_audio(data, src_rate, rate, p):
    """Time-stretch in float PCM. Add only empty space to reach the sample grid."""
    if not np.isfinite(data).all() or not np.any(data):
        raise ValueError("This take is silent or contains invalid samples.")
    if p.speed != 1 or src_rate != rate:
        cmd = ["ffmpeg", "-v", "error", "-nostdin", "-f", "f32le", "-ar", str(src_rate),
               "-ac", "1", "-i", "pipe:0"]
        if p.speed != 1:
            cmd += ["-af", f"rubberband=tempo={p.speed:.14g}:pitch=1:formant=preserved"]
        cmd += ["-ar", str(rate), "-f", "f32le", "pipe:1"]
        proc = subprocess.run(cmd, input=data.astype("<f4", copy=False).tobytes(), capture_output=True,
                              timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if proc.returncode or not proc.stdout:
            raise ValueError("Could not stretch this take. Check FFmpeg with Rubber Band support.")
        data = np.frombuffer(proc.stdout, dtype="<f4")
    # FFmpeg can return an extra resampling frame or a short tail from the stretcher.
    if (len(data) > p.spoken + 4 or len(data) < p.spoken - rate*.12 or
            not np.isfinite(data).all() or not np.any(data)):
        raise ValueError("The stretch missed its target. Try a closer tempo or bar count.")
    out = np.zeros(p.frames, dtype=np.float32)
    n = min(p.spoken, len(data))
    out[p.lead:p.lead+n] = data[:n]
    peak = np.max(np.abs(out))
    if peak >= 1:
        out *= .999 / peak
    return out


def render(q):
    source = catalog.recordings().get(q.take)
    if not source:
        raise HTTPException(404, "The source take is missing. Refresh the library.")
    with sf.SoundFile(source) as file:
        if file.channels != 1:
            raise ValueError("Beat Sync currently uses mono vocal takes.")
        p = plan(q, len(file), file.samplerate)
        data = fit_audio(file.read(dtype="float32"), file.samplerate, q.rate, p)
    wav = io.BytesIO()
    sf.write(wav, data, q.rate, format="WAV", subtype="PCM_24")
    payload = wav.getvalue()
    digest = hashlib.sha256(q.model_dump_json().encode())
    digest.update(payload)
    token = digest.hexdigest()[:24]
    take = catalog.describe(source, source.stat().st_mtime)
    label = "-".join([take["voice"], take["style"]]).strip("-")
    label = re.sub("[^a-zA-Z0-9]+", "-", label).strip("-")[:32] or "Vocal"
    bpm = f"{q.bpm:.2f}".rstrip("0").rstrip(".")
    filename = f"Formant_{label}_{bpm}BPM_{q.bars}bar_{q.meter.replace('/','-')}_{token}.wav"
    return token, filename, payload, p


@router.post("/preview")
def preview(request: BeatRequest):
    try:
        with RENDER_LOCK:
            token, name, wav, p = render(request)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        raise HTTPException(422, "Cannot process this recording. Check the source WAV and FFmpeg.") from exc
    with CACHE_LOCK:
        CACHE[token] = (name, wav)
        CACHE.move_to_end(token)
        while sum(len(item[1]) for item in CACHE.values()) > CACHE_LIMIT:
            CACHE.popitem(last=False)
    return Response(wav, media_type="audio/wav", headers={
        "X-Beat-Id": token, "X-Beat-Speed": str(p.speed), "X-Beat-Frames": str(p.frames),
        "X-Beat-Tail": str(p.frames-p.lead-p.spoken), "X-Beat-Name": name})


@router.post("/{token}/save")
def save(token: str):
    # Persist exactly what was auditioned, even if the original changes on disk.
    with CACHE_LOCK:
        if token not in CACHE:
            raise HTTPException(409, "Preview expired. Change a control or reopen Beat Sync to refresh it.")
        name, wav = CACHE[token]
        EXPORTS.mkdir(exist_ok=True, parents=True)
        path = EXPORTS / name
        if path.exists():
            if not catalog.valid(path, EXPORTS) or path.stat().st_size != len(wav) or path.read_bytes() != wav:
                raise HTTPException(409, "The existing export has been edited. Rename it before saving again.")
        else:
            partial = EXPORTS / (uuid.uuid4().hex + ".partial")
            try:
                with partial.open("xb") as stream:
                    stream.write(wav)
                partial.rename(path)
            finally:
                partial.unlink(missing_ok=True)
    return {"filename": name, "id": token}


def exported(token):
    if re.fullmatch(r"[a-f0-9]{24}", token):
        for path in EXPORTS.glob(f"Formant_*_{token}.wav"):
            if catalog.valid(path, EXPORTS):
                return path
    raise HTTPException(404, "Save the synced WAV first.")


@router.get("/{token}/wav")
def download(token: str):
    path = exported(token)
    return FileResponse(path, media_type="audio/wav", filename=path.name)


@router.post("/{token}/show")
def show(token: str):
    path = exported(token)
    subprocess.Popen([str(Path(os.environ["SystemRoot"]) / "explorer.exe"), "/select,", str(path)])
    return {"filename": path.name}


BUILD_LOCK = threading.Lock()


def drag_program():
    """Build the small WinForms file drag source locally with the Windows .NET compiler."""
    source = Path(__file__).with_name("DragVocal.cs")
    compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    key = hashlib.sha256(source.read_bytes()).hexdigest()[:16]
    program = WORK / f"DragVocal-{key}.exe"
    with BUILD_LOCK:
        if not program.is_file():
            WORK.mkdir(parents=True, exist_ok=True)
            subprocess.run([str(compiler), "/nologo", "/target:winexe", "/optimize+",
                            "/reference:System.Windows.Forms.dll", "/reference:System.Drawing.dll",
                            "/out:" + str(program), str(source)], check=True, timeout=20,
                           creationflags=subprocess.CREATE_NO_WINDOW)
    return program


@router.post("/{token}/drag")
def drag(token: str):
    path = exported(token)
    try:
        subprocess.Popen([str(drag_program()), str(path)])
    except (OSError, KeyError, subprocess.SubprocessError) as exc:
        raise HTTPException(503, "Drag window unavailable. Use Show in folder and drag the saved WAV.") from exc
    return {"filename": path.name}
