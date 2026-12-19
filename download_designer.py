"""Install the optional Formant Voice Designer pair into the project's Qwen cache."""
import os
from pathlib import Path

DESIGN_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
BASE_MODEL = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"


def download(models):
    os.environ["HF_HOME"] = str(Path(__file__).resolve().parent / ".cache" / "qwen")
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    from huggingface_hub import snapshot_download

    for model in models:
        print(f"Downloading {model}", flush=True)
        path = snapshot_download(model, max_workers=2, token=False,
                                 allow_patterns=["*.json", "*.safetensors", "*.txt", "LICENSE*"])
        print(f"Ready at {path}", flush=True)


def main():
    download((DESIGN_MODEL, BASE_MODEL))


if __name__ == "__main__":
    main()
