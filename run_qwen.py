"""Local Qwen3-TTS preset voices and instruction control; no reference audio."""
import argparse
import hashlib
import importlib.metadata
import json
import math
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parent
MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"
VOICES = {
    "Ryan": "English male, dynamic, rhythmic",
    "Aiden": "English male, sunny American, clear midrange",
    "Vivian": "Chinese female, bright young voice",
    "Serena": "Chinese female, warm gentle young voice",
    "Uncle_Fu": "Chinese male, low mellow voice",
    "Dylan": "Chinese male, youthful Beijing voice",
    "Eric": "Chinese male, lively Chengdu voice",
    "Ono_Anna": "Japanese female, playful light voice",
    "Sohee": "Korean female, warm expressive voice",
}
EMOTIONS = {
    "natural": "Speak naturally with clear articulation and a conversational tone.",
    "calm": "Speak calmly and gently with a relaxed, reassuring tone.",
    "excited": "Speak with excitement and enthusiasm, with lively emotional expression.",
    "serious": "Speak seriously with a firm, composed tone.",
    "happy": "Speak cheerfully with a warm, happy tone.",
    "sad": "Speak sadly with a subdued, sorrowful tone.",
    "whisper": "Whisper softly and intimately while keeping the words intelligible.",
}
PACES = {
    "normal": "Use a normal conversational speaking pace.",
    "slow": "Use a slower speaking pace with deliberate articulation.",
    "fast": "Use a faster speaking pace while keeping every word clear.",
}
LANGUAGES = {"auto", "english", "chinese", "japanese", "korean", "german",
             "french", "russian", "portuguese", "spanish", "italian"}
KEYS = {"model_name", "text", "text_file", "voice", "language", "emotion", "pace",
        "instruct", "seed", "device", "chunk_chars", "pause_ms", "volume_db",
        "generation", "output_wav"}
GEN_KEYS = {"temperature", "top_p", "top_k", "repetition_penalty", "max_new_tokens"}


def local_path(value):
    return (ROOT / value).resolve()


def number(value, name, low, high, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    if not math.isfinite(value) or not low <= value <= high or (integer and not isinstance(value, int)):
        raise ValueError(f"{name} must be {'an integer' if integer else 'a number'} in [{low}, {high}]")


def validate(cfg):
    unknown = set(cfg) - KEYS
    if unknown:
        raise ValueError(f"Unknown settings: {sorted(unknown)}")
    if cfg.get("model_name", MODEL) != MODEL:
        raise ValueError("Use the 1.7B CustomVoice model: 0.6B ignores instructions; Base requires cloning.")
    if cfg.get("voice", "Ryan").lower() not in {v.lower() for v in VOICES}:
        raise ValueError(f"Unknown voice. Choose from: {', '.join(VOICES)}")
    if cfg.get("language", "English").lower() not in LANGUAGES:
        raise ValueError(f"Unknown language. Choose from: {', '.join(sorted(LANGUAGES))}")
    for key, choices, default in [("emotion", EMOTIONS, "natural"), ("pace", PACES, "normal")]:
        if cfg.get(key, default) not in choices:
            raise ValueError(f"Unknown {key}. Choose from: {', '.join(choices)}")
    if not isinstance(cfg.get("instruct", ""), str):
        raise ValueError("instruct must be text")
    device = cfg.get("device", "cuda:0")
    if device != "cpu" and not re.fullmatch(r"cuda:\d+", device):
        raise ValueError("device must be cpu or cuda:<index>")
    for key, default, low, high, integer in [
        ("seed", 42, 0, 2**32-1, True), ("chunk_chars", 350, 50, 1000, True),
        ("pause_ms", 200, 0, 5000, True), ("volume_db", 0, -40, 12, False),
    ]:
        number(cfg.get(key, default), key, low, high, integer)
    gen = cfg.get("generation", {})
    if not isinstance(gen, dict) or set(gen) - GEN_KEYS:
        raise ValueError(f"generation accepts only: {', '.join(sorted(GEN_KEYS))}")
    limits = {"temperature": (0.01, 2, False), "top_p": (0.01, 1, False),
              "top_k": (1, 1000, True), "repetition_penalty": (1, 2, False),
              "max_new_tokens": (64, 4096, True)}
    for key, value in gen.items():
        number(value, key, *limits[key])
    if not isinstance(cfg.get("output_wav"), str) or local_path(cfg["output_wav"]).suffix.lower() != ".wav":
        raise ValueError("output_wav must be a WAV filename")


def split_text(text, limit):
    """Prefer sentence boundaries, then whitespace; never discard text."""
    remaining = re.sub(r"\s+", " ", text).strip()
    chunks = []
    while len(remaining) > limit:
        candidates = list(re.finditer(r"[.!?][\"')]*\s+", remaining[:limit + 1]))
        cut = candidates[-1].end() if candidates else remaining.rfind(" ", 0, limit + 1)
        if cut <= 0:
            cut = limit
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def instructions(cfg):
    # A custom direction is additive; the effective prompt is saved in metadata.
    return " ".join(filter(None, [EMOTIONS[cfg.get("emotion", "natural")],
                                PACES[cfg.get("pace", "normal")], cfg.get("instruct", "").strip()]))


def free_output(path):
    """Retain earlier comparisons and their metadata."""
    candidate = path
    index = 2
    while candidate.exists() or candidate.with_suffix(".json").exists():
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        index += 1
    return candidate


def load_model(cfg, offline, model_name=MODEL):
    # Set before importing Hugging Face. Downloads stay in this project.
    os.environ.setdefault("HF_HOME", str(ROOT / ".cache" / "qwen"))
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    if offline:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
    import torch
    from qwen_tts import Qwen3TTSModel
    from huggingface_hub import snapshot_download

    device = cfg.get("device", "cuda:0")
    if device.startswith("cuda:") and not torch.cuda.is_available():
        raise ValueError("CUDA unavailable. Check setup_qwen.ps1 or explicitly select --device cpu (slow).")
    # SDPA avoids FlashAttention's Windows build dependency.
    dtype = (torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16) if device != "cpu" else torch.float32
    print(f"Loading {model_name} on {device} ({dtype}, SDPA)", flush=True)
    # Upstream's tokenizer downloader contacts the Hub even with offline env flags.
    # A local snapshot skips that branch and keeps processor/tokenizer loading local.
    model_path = snapshot_download(model_name, local_files_only=True) if offline else model_name
    model = Qwen3TTSModel.from_pretrained(model_path, device_map=device, dtype=dtype,
                                       attn_implementation="sdpa", local_files_only=offline)
    return model, model_path, device, dtype


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="Defaults to settings.qwen.json or the bundled example")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--text")
    source.add_argument("--text-file")
    parser.add_argument("--voice")
    parser.add_argument("--emotion", choices=EMOTIONS)
    parser.add_argument("--pace", choices=PACES)
    parser.add_argument("--instruct")
    parser.add_argument("--output")
    parser.add_argument("--device")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--offline", action="store_true", help="Use cached weights only")
    parser.add_argument("--dry-run", action="store_true", help="Validate and show the prompt without importing the model")
    parser.add_argument("--list-voices", action="store_true", help="Show documented presets without downloading weights")
    parser.add_argument("--compare", action="store_true", help="Render natural, calm, excited; change only emotion")
    args = parser.parse_args()
    if args.list_voices:
        for voice, description in VOICES.items():
            print(f"{voice:12} {description}")
        return
    config = local_path(args.config or "settings.qwen.json")
    if args.config is None and not config.exists():
        config = ROOT / "settings.qwen.example.json"
    cfg = json.loads(config.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict):
        raise ValueError("Config must be a JSON object")
    for key in ("voice", "emotion", "pace", "instruct", "device", "seed"):
        value = getattr(args, key)
        if value is not None:
            cfg[key] = value
    if args.output:
        cfg["output_wav"] = args.output
    if args.text is not None:
        cfg.pop("text_file", None)
        cfg["text"] = args.text
    elif args.text_file:
        cfg["text_file"] = args.text_file
    validate(cfg)
    text = (local_path(cfg["text_file"]).read_text(encoding="utf-8-sig")
            if cfg.get("text_file") else cfg.get("text", ""))
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Provide nonempty text or text_file")
    chunks = split_text(text, cfg.get("chunk_chars", 350))
    runs = []
    for emotion in (["natural", "calm", "excited"] if args.compare else [cfg.get("emotion", "natural")]):
        run = {**cfg, "emotion": emotion}
        output = local_path(cfg["output_wav"])
        if args.compare:
            output = output.with_name(f"{output.stem}_{emotion}_seed{cfg.get('seed', 42)}.wav")
        runs.append((run, free_output(output)))
    for run, output in runs:
        print(f"Voice: {run.get('voice', 'Ryan')}; chunks: {len(chunks)}; output: {output}")
        print(f"Instructions: {instructions(run)}")
    if args.dry_run:
        print(json.dumps(chunks, ensure_ascii=False, indent=2))
        return

    model, model_path, device, dtype = load_model(cfg, args.offline)
    import numpy as np
    import soundfile as sf
    import torch
    from transformers import set_seed

    for run, output in runs:
        started = time.perf_counter()
        if device != "cpu":
            torch.cuda.reset_peak_memory_stats()
        set_seed(run.get("seed", 42))
        audio_parts = []
        for index, chunk in enumerate(chunks):
            print(f"Generating {run['emotion']}: chunk {index + 1}/{len(chunks)}", flush=True)
            wavs, sr = model.generate_custom_voice(
                text=chunk, language=run.get("language", "English"), speaker=run.get("voice", "Ryan"),
                instruct=instructions(run), non_streaming_mode=True, **run.get("generation", {}))
            audio = np.asarray(wavs[0], dtype=np.float32).reshape(-1)
            if not audio.size or not np.isfinite(audio).all():
                raise ValueError("Model returned empty or non-finite audio")
            if audio.size / sr >= run.get("generation", {}).get("max_new_tokens", 2048) / 12 - 1:
                raise ValueError("Generation may have hit max_new_tokens. Reduce chunk_chars or raise the token limit.")
            if index:
                audio_parts.append(np.zeros(round(sr * run.get("pause_ms", 200) / 1000), dtype=np.float32))
            audio_parts.append(audio)
        audio = np.concatenate(audio_parts) * (10 ** (run.get("volume_db", 0) / 20))
        peak = float(np.max(np.abs(audio)))
        if peak > 0.99:
            print("Reducing gain to prevent clipping.")
            audio *= 0.99 / peak
        output.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive create protects recordings even if another process writes concurrently.
        with output.open("xb") as wav_file:
            sf.write(wav_file, audio, sr, format="WAV", subtype="PCM_16")
        metadata = {
            "settings": run, "effective_instruct": instructions(run), "text": text,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "chunks": chunks,
            "sample_rate": sr, "duration_seconds": len(audio)/sr,
            "generation_seconds": time.perf_counter() - started,
            "torch_version": torch.__version__, "dtype": str(dtype),
            "model_revision": getattr(model.model.config, "_commit_hash", None) or (Path(model_path).name if args.offline else None),
            "package_versions": {name: importlib.metadata.version(name) for name in
                                 ("qwen-tts", "transformers", "accelerate", "numpy", "soundfile")},
            "peak_cuda_memory_gb": torch.cuda.max_memory_allocated()/1024**3 if device != "cpu" else None,
        }
        with output.with_suffix(".json").open("x", encoding="utf-8") as manifest:
            json.dump(metadata, manifest, indent=2, ensure_ascii=False)
        print(f"Saved {output} ({len(audio)/sr:.1f}s audio in {metadata['generation_seconds']:.1f}s)", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
