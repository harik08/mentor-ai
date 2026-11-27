"""Local speech on the owner's laptop: Whisper (speech-to-text) and Kokoro (voice).

Nothing here leaves the machine. Models are loaded on first use (or warmed at
startup) from app/models/voice; fetch them with scripts/setup_voice.py.
"""
import asyncio
import importlib.util
import io
import os
import re
import sys
import threading
import wave
from pathlib import Path

from app.utils.logger import get_logger

logger = get_logger(__name__)

VOICE_DIR = Path(__file__).resolve().parents[1] / "models" / "voice"
WHISPER_DIR = VOICE_DIR / "whisper-large-v3-turbo"
KOKORO_MODEL = VOICE_DIR / "kokoro" / "kokoro-v1.0.onnx"
KOKORO_VOICES = VOICE_DIR / "kokoro" / "voices-v1.0.bin"
DEFAULT_VOICE = "af_heart"

_whisper = None
_kokoro = None
_whisper_lock = threading.Lock()
_kokoro_lock = threading.Lock()


def local_voice_enabled() -> bool:
    """False (the default) means Groq and Edge TTS in the cloud; the laptop models are never loaded."""
    from app.config.settings import settings
    return settings.VOICE_ENGINE.strip().lower() == "local"


def stt_available() -> bool:
    return (WHISPER_DIR / "model.bin").exists() and importlib.util.find_spec("faster_whisper") is not None


def tts_available() -> bool:
    return KOKORO_MODEL.exists() and KOKORO_VOICES.exists() and importlib.util.find_spec("kokoro_onnx") is not None


def _add_nvidia_dlls():
    """Windows does not search the pip-installed CUDA libraries unless told to."""
    if os.name != "nt":
        return
    # CUDA 12 wheels (Whisper) use nvidia/<lib>/bin; CUDA 13 wheels (Kokoro's onnxruntime-gpu) use nvidia/cu13/bin/x86_64.
    for base in sys.path:
        for folder in [*Path(base, "nvidia").glob("*/bin"), *Path(base, "nvidia").glob("*/bin/x86_64")]:
            os.add_dll_directory(str(folder))
            if str(folder) not in os.environ.get("PATH", ""):
                os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ.get('PATH', '')}"


def _load_whisper():
    global _whisper
    if _whisper is None:
        _add_nvidia_dlls()
        import numpy as np
        from faster_whisper import WhisperModel
        try:
            model = WhisperModel(str(WHISPER_DIR), device="cuda", compute_type="int8_float16")
            # CUDA library problems only appear on the first real run, so prove it works now.
            list(model.transcribe(np.zeros(16000, dtype=np.float32), language="en", beam_size=1)[0])
            logger.info("Speech-to-text ready on the GPU")
        except Exception as error:
            logger.warning("GPU speech-to-text unavailable (%s); using the CPU", type(error).__name__)
            model = WhisperModel(str(WHISPER_DIR), device="cpu", compute_type="int8")
        _whisper = model
    return _whisper


def _decode(audio: bytes):
    """16 kHz mono samples. faster-whisper's own file reader fails on newer PyAV releases."""
    import av
    import numpy as np
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    chunks = []
    with av.open(io.BytesIO(audio)) as container:
        for frame in container.decode(audio=0):
            chunks.extend(out.to_ndarray() for out in resampler.resample(frame))
        chunks.extend(out.to_ndarray() for out in resampler.resample(None))
    if not chunks:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(chunks, axis=1)[0].astype(np.float32) / 32768.0


def _transcribe(audio: bytes) -> str:
    samples = _decode(audio)
    if not samples.size:
        return ""
    with _whisper_lock:
        segments, _ = _load_whisper().transcribe(
            samples, language="en", beam_size=3, vad_filter=True,
            condition_on_previous_text=False)
        return " ".join(segment.text.strip() for segment in segments).strip()


async def transcribe(audio: bytes) -> str:
    return await asyncio.to_thread(_transcribe, audio)


def _load_kokoro():
    global _kokoro
    if _kokoro is None:
        _add_nvidia_dlls()
        import onnxruntime
        # About 3x faster on the GPU. Ask for CUDA only: kokoro-onnx would otherwise also try
        # TensorRT, which is not installed. If CUDA cannot load, onnxruntime falls back to the CPU.
        if "CUDAExecutionProvider" in onnxruntime.get_available_providers():
            os.environ.setdefault("ONNX_PROVIDER", "CUDAExecutionProvider")
        from kokoro_onnx import Kokoro
        _kokoro = Kokoro(str(KOKORO_MODEL), str(KOKORO_VOICES))
        on_gpu = "CUDAExecutionProvider" in _kokoro.sess.get_providers()
        logger.info("Local voice ready on the %s", "GPU" if on_gpu else "CPU")
    return _kokoro


def list_voices() -> list:
    """English Kokoro voices; ids look like af_heart (a=American, b=British; f/m=gender)."""
    with _kokoro_lock:
        ids = _load_kokoro().get_voices()
    voices = []
    for voice_id in ids:
        if len(voice_id) < 4 or voice_id[0] not in "ab":
            continue
        accent = "US" if voice_id[0] == "a" else "UK"
        gender = "Female" if voice_id[1] == "f" else "Male"
        voices.append({"ShortName": voice_id, "FriendlyName": f"{voice_id[3:].title()} ({accent} {gender.lower()})",
                       "Locale": f"en-{'US' if accent == 'US' else 'GB'}", "Gender": gender})
    voices.sort(key=lambda v: (v["ShortName"] != DEFAULT_VOICE, v["Locale"] != "en-US", v["FriendlyName"]))
    return voices


def speakable(text: str) -> str:
    """Drop symbols a voice would read aloud awkwardly (markdown, emoji, links)."""
    text = re.sub(r"```.*?```", " ", text, flags=re.DOTALL)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[*_`#>|~]", "", text)
    text = re.sub(r"[\U0001F000-\U0001FAFF☀-➿️‍]", "", text)
    return " ".join(text.split())


def _synthesize(text: str, voice: str, speed: float) -> bytes:
    import numpy as np
    with _kokoro_lock:
        engine = _load_kokoro()
        if voice not in engine.get_voices():
            voice = DEFAULT_VOICE
        lang = "en-gb" if voice.startswith("b") else "en-us"
        samples, rate = engine.create(text, voice=voice, speed=min(max(speed, 0.5), 1.8), lang=lang)
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(pcm)
    return output.getvalue()


async def synthesize(text: str, voice: str = DEFAULT_VOICE, speed: float = 1.0) -> bytes:
    return await asyncio.to_thread(_synthesize, text, voice, speed)


def _warm():
    try:
        if tts_available():
            # A full sentence: one word leaves the GPU half warmed and the first real reply slow.
            for text in ("Ready.", "Okay, I am here and listening, so tell me what is on your mind today."):
                _synthesize(text, DEFAULT_VOICE, 1.0)
        if stt_available():
            with _whisper_lock:
                _load_whisper()
    except Exception:
        logger.exception("Voice warm-up failed; models will load on first use")


def warm_in_background():
    """Load the models after startup so the first spoken turn is not slow."""
    if stt_available() or tts_available():
        threading.Thread(target=_warm, name="voice-warmup", daemon=True).start()
