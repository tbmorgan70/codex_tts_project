"""One isolated offline synthesis process per job. Neither engine stays in VRAM."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import soundfile as sf

import run_qwen as qwen
from download_designer import BASE_MODEL, DESIGN_MODEL
from . import ROOT, XTTS, PREVIEWS, COMPARISONS, DESIGN_SLOTS

os.environ.update(HF_HOME=str(ROOT / ".cache/qwen"), HF_HUB_OFFLINE="1",
                  TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                  TOKENIZERS_PARALLELISM="false")
SR = 24000
DEMO = "Take a breath. Feel the rhythm."
EXPRESSION = [
    "Make the delivery very restrained and even.",
    "Use subtle emotional inflections.",
    "", "Use noticeably expressive phrasing.", "Make the delivery highly dramatic and animated."
]


def direction(s):
    notes = []
    if s["tone"] != "Neutral":
        notes.append(f'Keep the vocal tone {s["tone"].lower()}.')
    notes.extend([EXPRESSION[round(s["expression"] / 25)], s["direction"].strip()])
    return qwen.instructions(dict(emotion=s["emotion"], pace=s["pace"],
                                  instruct=" ".join(filter(None, notes))))


def status(message):
    print("@stage " + message, flush=True)


def load_qwen(device, name=qwen.MODEL):
    model, path, _, dtype = qwen.load_model({"device": device}, True, name)
    return model, dict(model=name, revision=Path(path).name, dtype=str(dtype))


def speak(model, text, voice, language, instructions):
    waves, rate = model.generate_custom_voice(
        text=text, language=language, speaker=voice, instruct=instructions,
        non_streaming_mode=True, max_new_tokens=2048, temperature=0.9,
        top_k=50, top_p=1.0, repetition_penalty=1.05)
    return checked(waves, rate)


def checked(waves, rate, tokens=2048):
    if rate != SR or len(waves[0]) / rate >= tokens / 12 - 1:
        raise ValueError("Unexpected sample rate or incomplete speech. Try shorter lines.")
    return waves[0]


def seed_all(seed):
    import torch
    import random
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def load_xtts(s, paths, work, device):
    # Import the CLI first to install its version-specific Transformers shims.
    from run_xtts import PRESETS, prepare_file
    from TTS.utils.synthesizer import Synthesizer

    refs = []
    for index, src in enumerate(paths):
        dst = work / f"clean-{index}.wav"
        prepare_file(Path(src), dst)
        refs.append(str(dst))
    model = Synthesizer(model_dir=str(XTTS), use_cuda=device != "cpu").tts_model
    cfg = model.config
    latents = model.get_conditioning_latents(
        refs, max_ref_length=cfg.max_ref_len, gpt_cond_len=cfg.gpt_cond_len,
        gpt_cond_chunk_len=cfg.gpt_cond_chunk_len, sound_norm_refs=cfg.sound_norm_refs)
    def synthesize(text):
        return model.inference(text, s["language"], *latents, speed=s["speed"],
                               length_penalty=cfg.length_penalty, **PRESETS[s["preset"]])["wav"]

    limit = model.tokenizer.char_limits.get(s["language"].split("-")[0], 150)
    return synthesize, min(limit, 200), dict(model="XTTS v2")


def process(audio, tempo, pitch, gain):
    data = np.asarray(audio, dtype="<f4").reshape(-1)
    if pitch or tempo != 1:
        # Compensate for the speed change when shifting pitch. Preserve formants.
        effect = f"rubberband=tempo={tempo}:pitch={2**(pitch/12):.8f}:formant=preserved"
        command = ["ffmpeg", "-v", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                   "-i", "pipe:0", "-af", effect, "-f", "f32le", "pipe:1"]
        result = subprocess.run(command, input=data.tobytes(), capture_output=True,
                                check=True, timeout=120)
        data = np.frombuffer(result.stdout, dtype="<f4")
    if not data.size or not np.isfinite(data).all() or np.max(np.abs(data)) < .0001:
        raise ValueError("The engine returned silent or invalid audio. Try a different seed.")
    return data * (10 ** (gain / 20))


def write_audio(path, data):
    peak = float(np.max(np.abs(data)))
    if peak > .99:
        data *= .99 / peak
    with path.open("xb") as handle:
        sf.write(handle, data, SR, format="WAV", subtype="PCM_16")


def auditions(work, s, device):
    model, info = load_qwen(device, DESIGN_MODEL)
    folder = work / "auditions"
    folder.mkdir()
    samples = []
    for index, slot in enumerate(DESIGN_SLOTS):
        status(f"Designing sample {slot} · {index + 1} of {len(DESIGN_SLOTS)}")
        seed = s["seed"] + index
        seed_all(seed)
        waves, rate = model.generate_voice_design(
            text=s["text"], language=s["language"], instruct=s["description"],
            non_streaming_mode=True, max_new_tokens=768)
        audio = process(checked(waves, rate, 768), 1, 0, 0)
        write_audio(folder / (slot + ".wav"), audio)
        samples.append(dict(slot=slot, seed=seed, seconds=len(audio) / SR))
    info.update(description=s["description"], text=s["text"], language=s["language"],
                samples=samples, date=int(time.time() * 1000), device=device)
    (folder / "info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def render(work):
    request = json.loads((work / "job.json").read_text(encoding="utf-8"))
    s = request["settings"]
    device = request["device"]
    start = time.monotonic()
    is_preset = s["engine"] == "qwen"
    status("Loading " + ("XTTS v2" if s["engine"] == "xtts" else "Qwen3-TTS") + " on " +
           ("CPU" if device == "cpu" else "GPU"))
    if s["engine"] == "design":
        return auditions(work, s, device)
    if s["engine"] == "custom":
        model, info = load_qwen(device, BASE_MODEL)
        status("Preparing saved voice")
        sample, rate = sf.read(request["paths"][0], dtype="float32")
        prompt = model.create_voice_clone_prompt(ref_audio=(sample, rate), ref_text=request["transcript"])

        def generate(text):
            return checked(*model.generate_voice_clone(
                text=text, language=s["language"], voice_clone_prompt=prompt,
                non_streaming_mode=True, max_new_tokens=2048))

        limit = 350
    elif is_preset:
        model, info = load_qwen(device)
        limit = 350

        def generate(text):
            return speak(model, text, s["voice"], s["language"], info["instructions"])
    else:
        generate, limit, info = load_xtts(s, request["paths"], work, device)
    groups = [qwen.split_text(line, limit) for line in s["text"].splitlines() if line.strip()]
    chunks = [chunk for group in groups for chunk in group]
    line_ends = set(np.cumsum([len(group) for group in groups]))
    if is_preset:
        info["instructions"] = direction(s)
    if request.get("punch"):
        for index, slot in enumerate(DESIGN_SLOTS):
            variant = dict(s, seed=(s["seed"] + index) % 2**32)
            render_take(work / slot, variant, chunks, generate, info, device, start,
                        f"Reading {slot} · {index + 1}/3 · ", line_ends)
            start = time.monotonic()
        return
    if s["engine"] == "custom":
        return render_take(work / "custom", s, chunks, generate, info, device, start, "", line_ends)
    field = "emotion" if is_preset else "preset"
    styles = COMPARISONS[s["engine"]] if request["compare"] else [s[field]]
    for index, style in enumerate(styles):
        s[field] = style
        if is_preset:
            info["instructions"] = direction(s)
        else:
            from run_xtts import PRESETS
            info["sampling"] = PRESETS[style]
        progress = f"Take {index + 1}/{len(styles)} · " if len(styles) > 1 else ""
        render_take(work / style, s, chunks, generate, info, device, start, progress, line_ends)
        start = time.monotonic()


def render_take(path, s, chunks, generate, info, device, start, progress, line_ends):
    seed_all(s["seed"])
    blocks = []
    line_frames = []
    cursor = first = 0
    pause = round(SR * s["pause"] / 1000)
    for index, text in enumerate(chunks, 1):
        status(f"{progress}Rendering section {index} of {len(chunks)}")
        if blocks:
            blocks.append(np.zeros(pause, dtype=np.float32))
            cursor += pause
        blocks.append(process(generate(text), 1 if s["engine"] == "xtts" else s["speed"], s["pitch"], s["gain"]))
        cursor += len(blocks[-1])
        if index in line_ends:
            line_frames.append([first, cursor])
            first = cursor + pause
    status("Writing WAV")
    audio = np.concatenate(blocks)
    write_audio(path.with_suffix(".wav"), audio)
    info.update(settings=s, sections=chunks, line_frames=line_frames, device=device, sample_rate=SR,
                seconds=len(audio) / SR, render_seconds=time.monotonic() - start)
    path.with_suffix(".json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def previews(device):
    """Bake the same short English audition for each preset using one model load."""
    PREVIEWS.mkdir(parents=True, exist_ok=True)
    model, _ = load_qwen(device)
    for voice in qwen.VOICES:
        dst = PREVIEWS / (voice + ".wav")
        if dst.exists():
            continue
        status(voice)
        seed_all(42)
        data = speak(model, DEMO, voice, "English", qwen.instructions({}))
        write_audio(dst, process(data, 1, 0, 0))


if __name__ == "__main__":
    if sys.argv[1] == "--previews":
        previews(sys.argv[2])
    else:
        render(Path(sys.argv[1]))
