"""Local-only Formant HTTP API and desktop UI."""
from contextlib import asynccontextmanager
from pathlib import Path
import subprocess
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from . import PREVIEWS, COMPARISONS, DESIGN_SLOTS, catalog, designer, punch
from .jobs import Controls, Jobs, gpu, ready
from .beats import router as beats
import run_qwen as qwen

PORT = 8765
URL = f"http://127.0.0.1:{PORT}"
WEB = Path(__file__).parent / "web"
jobs = Jobs()


@asynccontextmanager
async def lifespan(app):
    if WEB.joinpath("index.html").is_file():
        print("Formant is available at " + URL, flush=True)
    yield
    if jobs.current:
        jobs.cancel(jobs.current["id"])


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def local_only(request, call_next):
    headers = request.headers
    host = headers.get("host")
    if (host not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") or
            headers.get("origin", "http://" + host) != "http://" + host or
            headers.get("sec-fetch-site") == "cross-site" or
            (request.method not in ("GET", "HEAD") and headers.get("x-formant") != "1")):
        return JSONResponse({"detail": "Local requests only."}, status_code=403)
    if request.method == "POST":
        length = headers.get("content-length", "")
        maximum = 25 * 1024 * 1024 if request.url.path == "/api/upload" else 150000
        if not length.isdigit() or len(length) > 10 or int(length) > maximum:
            return JSONResponse({"detail": "Request too large. Audio limit is 25 MB."}, status_code=413)
    response = await call_next(request)
    response.headers.update({
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                   "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    })
    return response


@app.get("/api/health")
def health():
    return {"application": "Formant"}


@app.post("/api/stop")
def shutdown():
    with jobs.lock:
        if jobs.current or not hasattr(app.state, "server"):
            raise HTTPException(409, "Finish or cancel the active render before stopping.")
        jobs.stopping = True
        app.state.server.should_exit = True
    return {"stopping": True}


@app.get("/api/studio")
def studio():
    return dict(voices=qwen.VOICES, emotions=list(qwen.EMOTIONS), tones=catalog.TONES, comparisons=COMPARISONS,
                languages=catalog.LANGS, references=catalog.reference_list(),
                scripts={k: p.stem for k, p in catalog.scripts().items()},
                takes=catalog.library(), job=jobs.current, demo=catalog.DEMO,
                engines={k: ready(k) for k in (*catalog.LANGS, "design")}, **designer.library(),
                previews=[voice for voice in qwen.VOICES if (PREVIEWS/(voice+".wav")).is_file()])


@app.get("/api/gpu")
def hardware():
    return gpu()


@app.get("/api/script/{script}")
def script_text(script: str):
    path = catalog.scripts().get(script)
    if not path:
        raise HTTPException(404, "Script not found.")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(400, "Save as UTF-8 first.")
    return {"text": text.strip()}


@app.get("/api/takes")
def takes():
    return catalog.library()


@app.get("/api/audio/{take}")
def audio(take: str):
    file = catalog.recordings().get(take)
    if not file:
        raise HTTPException(404, "Take not found.")
    return FileResponse(file, media_type="audio/wav")


@app.get("/api/preview/{voice}")
def preview(voice: str):
    if voice not in qwen.VOICES or not (PREVIEWS / (voice + ".wav")).is_file():
        raise HTTPException(404, "Preview is unavailable.")
    return FileResponse(PREVIEWS / (voice + ".wav"), media_type="audio/wav")


@app.get("/api/reference/{reference}")
def reference_preview(reference: str):
    item = catalog.references().get(reference)
    if not item:
        raise HTTPException(404, "Reference not found.")
    return FileResponse(item[1][0])


@app.post("/api/upload")
async def upload(request: Request):
    name = unquote(request.headers.get("x-filename", ""))
    try:
        ref = await run_in_threadpool(catalog.save_upload, await request.body(), name)
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        raise HTTPException(400, str(error))
    return dict(selected=ref, references=catalog.reference_list())


@app.get("/api/designer")
def designs():
    return designer.library()


@app.get("/api/designs/{design_id}/{slot}")
def audition(design_id: str, slot: str):
    if slot not in DESIGN_SLOTS or not designer.metadata(designer.DESIGNS, design_id):
        raise HTTPException(404, "Sample unavailable.")
    return FileResponse(designer.DESIGNS / design_id / (slot + ".wav"), media_type="audio/wav")


@app.get("/api/voices/{voice_id}")
def voice_sample(voice_id: str):
    if not designer.metadata(designer.VOICES, voice_id):
        raise HTTPException(404, "Voice unavailable.")
    return FileResponse(designer.VOICES / voice_id / "sample.wav", media_type="audio/wav")


@app.post("/api/voices")
def save_voice(item: designer.Favorite):
    try:
        return designer.save(item)
    except ValueError as error:
        raise HTTPException(409, str(error))


@app.post("/api/designs")
def design(controls: designer.Design):
    return generate(controls)


@app.post("/api/jobs")
def generate(controls: Controls):
    try:
        return jobs.start(controls)
    except (ValueError, RuntimeError) as error:
        raise HTTPException(409, str(error))


@app.get("/api/punch/{take}")
def edit_sheet(take: str):
    try:
        return punch.sheet(take)
    except (ValueError, KeyError, OSError) as error:
        raise HTTPException(409, str(error))


@app.post("/api/punch")
def readings(edit: punch.Edit):
    try:
        return jobs.start(punch.controls(edit), edit)
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        raise HTTPException(409, str(error))


@app.get("/api/punch/{take}/{batch}/{slot}")
def listen_edit(take: str, batch: str, slot: str):
    try:
        path, _ = punch.candidate(take, batch, slot)
        return FileResponse(path, media_type="audio/wav")
    except (ValueError, OSError) as error:
        raise HTTPException(404, str(error))


@app.post("/api/punch/{take}/{batch}/{slot}")
def save_edit(take: str, batch: str, slot: str):
    try:
        return dict(take=punch.commit(take, batch, slot))
    except (ValueError, KeyError, OSError) as error:
        raise HTTPException(409, str(error))


@app.get("/api/jobs/{job_id}")
def progress(job_id: str):
    with jobs.lock:
        if job_id not in jobs.history:
            raise HTTPException(404, "Render not found. Check the take library.")
        return jobs.history[job_id].copy()


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: str):
    jobs.cancel(job_id)
    return progress(job_id)


app.include_router(beats)
app.mount("/", StaticFiles(directory=WEB, html=True))
