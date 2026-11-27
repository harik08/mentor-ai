"""Download the local voice models into app/models/voice (about 2 GB, one time).

Usage: python scripts/setup_voice.py
Speech-to-text: Whisper large-v3-turbo (Hugging Face). Voice: Kokoro-82M (kokoro-onnx releases).
"""
import sys
import urllib.request
from pathlib import Path

VOICE_DIR = Path(__file__).resolve().parents[1] / "app" / "models" / "voice"
KOKORO_BASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
KOKORO_FILES = ("kokoro-v1.0.onnx", "voices-v1.0.bin")


def main():
    kokoro = VOICE_DIR / "kokoro"
    kokoro.mkdir(parents=True, exist_ok=True)
    for name in KOKORO_FILES:
        target = kokoro / name
        if target.exists():
            print(f"{name}: already present")
            continue
        print(f"Downloading {name}...")
        partial = target.with_suffix(target.suffix + ".part")
        urllib.request.urlretrieve(KOKORO_BASE + name, partial)
        partial.replace(target)
        print(f"{name}: {target.stat().st_size / 1e6:.0f} MB")
    whisper = VOICE_DIR / "whisper-large-v3-turbo"
    if (whisper / "model.bin").exists():
        print("Whisper: already present")
    else:
        print("Downloading Whisper large-v3-turbo...")
        from faster_whisper import download_model
        download_model("large-v3-turbo", output_dir=str(whisper))
    print("Voice models are ready.")


if __name__ == "__main__":
    sys.exit(main())
