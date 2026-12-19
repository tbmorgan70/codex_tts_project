"""Populate Formant's offline Qwen cache without running a synthesis job."""
import argparse

from download_designer import BASE_MODEL, DESIGN_MODEL, download
from run_qwen import MODEL


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=("presets", "designer", "all"),
                        help="CustomVoice, the VoiceDesign and Base pair, or all three")
    group = parser.parse_args().group
    models = {"presets": (MODEL,), "designer": (DESIGN_MODEL, BASE_MODEL),
              "all": (MODEL, DESIGN_MODEL, BASE_MODEL)}
    download(models[group])


if __name__ == "__main__":
    main()
