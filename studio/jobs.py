"""Validate controls and serialize cancellable renders across browser tabs."""
import datetime
import json
import os
import subprocess
import tempfile
import threading
import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

import run_qwen as qwen
from download_designer import DESIGN_MODEL, BASE_MODEL
from . import ROOT, OUTPUT, WORK, XTTS, COMPARISONS
from . import catalog, designer


class Controls(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    text: str = Field(max_length=12000)
    engine: Literal["qwen", "xtts", "custom"] = "qwen"
    custom_id: str = ""
    compare: bool = False
    voice: str = "Ryan"
    reference: str = ""
    language: str = "English"
    emotion: str = "natural"
    tone: str = "Neutral"
    expression: int = Field(default=50, ge=0, le=100, multiple_of=25)
    direction: str = Field(default="", max_length=600)
    pace: Literal["normal", "slow", "fast"] = "normal"
    preset: Literal["focused", "natural", "expressive"] = "natural"
    speed: float = Field(default=1, ge=.7, le=1.3)
    pitch: float = Field(default=0, ge=-6, le=6)
    pause: int = Field(default=200, ge=0, le=2000)
    gain: float = Field(default=0, ge=-12, le=6)
    seed: int = Field(default=42, ge=0, le=4294967295)
    device: Literal["auto", "cpu", "cuda:0"] = "auto"

    @model_validator(mode="after")
    def check(self):
        if self.engine == "custom" and self.compare:
            raise ValueError("Performance comparisons are unavailable for saved voices.")
        if self.language not in catalog.LANGS[self.engine]:
            raise ValueError("Choose a supported language.")
        if self.voice not in qwen.VOICES or self.emotion not in qwen.EMOTIONS or self.tone not in catalog.TONES:
            raise ValueError("Choose a valid voice, emotion and tone.")
        if not self.text.strip():
            if self.engine == "xtts" and self.language == "en":
                self.text = catalog.DEMO
            else:
                raise ValueError("Enter some text or import a script.")
        if len(self.text.splitlines()) > 250 or "\0" in self.text:
            raise ValueError("Use a plain-text script of up to 250 lines.")
        return self


def gpu():
    try:
        output = subprocess.check_output(["nvidia-smi", "--query-gpu=name,memory.free",
                                          "--format=csv,noheader,nounits", "-i", "0"],
                                         timeout=5, text=True, stderr=subprocess.DEVNULL)
        name, free = output.strip().rsplit(",", 1)
        return dict(name=name.replace("NVIDIA GeForce ", ""), free=int(free))
    except (OSError, ValueError, subprocess.SubprocessError):
        return dict(name="CPU", free=0)


def executable(engine):
    return ROOT / (".venv" if engine == "xtts" else ".venv-qwen") / "Scripts/python.exe"


def ready(engine):
    if not executable(engine).is_file():
        return False
    if engine == "xtts":
        return all((XTTS / name).exists() for name in ("model.pth", "config.json", "vocab.json"))
    name = {"design": DESIGN_MODEL, "custom": BASE_MODEL, "qwen": qwen.MODEL}[engine]
    repo = ROOT / ".cache/qwen/hub" / ("models--" + name.replace("/", "--"))
    ref = repo / "refs/main"
    if not ref.exists():
        return False
    model = repo / "snapshots" / ref.read_text().strip()
    return all((model / name).is_file() for name in ("model.safetensors","speech_tokenizer/model.safetensors"))


class Jobs:
    def __init__(self):
        self.lock = threading.RLock()
        self.stopping = False
        self.history = {}
        self.process = None
        self.current = None

    def start(self, controls, edit=None):
        settings = controls.model_dump()
        refs = []
        transcript = None
        if controls.engine == "custom":
            voice = designer.metadata(designer.VOICES, controls.custom_id)
            if not voice:
                raise ValueError("Choose a saved voice in Voice Designer.")
            settings["custom_name"] = voice["name"]
            transcript = voice["text"]
            refs = [str(designer.VOICES / controls.custom_id / "sample.wav")]
        if controls.engine == "xtts":
            item = catalog.references().get(controls.reference)
            if not item:
                raise ValueError("Choose an existing reference or upload a voice sample.")
            settings["reference_name"], files = item
            refs = [str(f) for f in files]
        if not ready(controls.engine):
            raise ValueError("Missing model files. Check this engine's local installation.")
        with self.lock:
            if self.stopping:
                raise RuntimeError("Formant is shutting down.")
            if self.current:
                raise RuntimeError("A render is already running.")
            job = dict(id=uuid.uuid4().hex, engine=controls.engine, state="running", stage="Starting render")
            if edit:
                job.update(engine="punch", source=edit.take)
                settings["_edit"] = edit.model_dump()
            self.history[job["id"]] = self.current = job
            if len(self.history) > 80:
                del self.history[next(iter(self.history))]
            threading.Thread(target=self.run, args=(job, settings, refs, transcript), daemon=True).start()
            return job.copy()

    def cancel(self, job_id):
        with self.lock:
            if self.current and self.current["id"] == job_id:
                self.current.update(state="stopping", stage="Cancelling")
                if self.process and self.process.poll() is None:
                    self.process.terminate()

    def run(self, job, settings, paths, transcript):
        try:
            engine = settings["engine"]
            device = settings["device"]
            if device == "auto":
                device = "cuda:0" if gpu()["free"] >= (2400 if engine == "xtts" else 4800) else "cpu"
            WORK.mkdir(parents=True, exist_ok=True)
            OUTPUT.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=WORK, ignore_cleanup_errors=True) as temp:
                work = ROOT / temp
                compare = settings.pop("compare", False)
                edit = settings.pop("_edit", None)
                request = dict(settings=settings, device=device, paths=paths, compare=compare,
                               transcript=transcript, punch=bool(edit))
                (work / "job.json").write_text(json.dumps(request), encoding="utf-8")
                env = dict(os.environ, PYTHONUTF8="1", OMP_NUM_THREADS="6", MKL_NUM_THREADS="6")
                command = [str(executable(engine)), "-u", "-m", "studio.engine", str(work)]
                with self.lock:
                    if job["state"] == "stopping":
                        return
                    self.process = proc = subprocess.Popen(
                        command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                last = ""
                with proc:
                    for line in proc.stdout:
                        if line.startswith("@stage "):
                            job["stage"] = line[7:].strip()
                        if line.strip():
                            last = line.strip()[:300]
                if edit and not proc.returncode and job["state"] == "running":
                    from . import punch
                    job["stage"] = "Matching timing and levels"
                    draft = punch.prepare(work, edit, job["id"])
                with self.lock:
                    if job["state"] == "stopping":
                        return
                    if proc.returncode:
                        if "out of memory" in last.lower():
                            last = "Out of memory. Try CPU in Settings or a shorter script."
                        raise RuntimeError(last or "The speech engine exited. Check available memory.")
                    if edit:
                        punch.publish(work, draft)
                        job.update(state="done", stage="Ready", draft=draft)
                        self.process = self.current = None
                        return
                    if engine == "design":
                        designer.publish(work, job["id"])
                        job.update(state="done", stage="Ready", design=job["id"])
                        self.process = self.current = None
                        return
                    prefix = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
                    field = "emotion" if engine == "qwen" else "preset"
                    styles = COMPARISONS[engine] if compare else ["custom" if engine == "custom" else settings[field]]
                    takes = []
                    for style in styles:
                        wav = OUTPUT / f"{prefix}-{engine}-{style}-{job['id'][:8]}.wav"
                        (work / f"{style}.json").rename(wav.with_suffix(".json"))
                        (work / f"{style}.wav").rename(wav)
                        takes.append(catalog.key(wav))
                    job.update(state="done", stage="Ready", take=takes[0], takes=takes)
                    self.process = self.current = None
        except Exception as error:
            with self.lock:
                if job["state"] != "stopping":
                    job.update(state="failed", stage=str(error)[:350])
        finally:
            with self.lock:
                if job["state"] == "stopping":
                    job.update(state="cancelled", stage="Cancelled")
                if self.current is job:
                    self.process = self.current = None
