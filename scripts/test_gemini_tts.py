import os
import sys
import json
import base64
import wave
import io
import argparse
import httpx
from pathlib import Path
from dotenv import load_dotenv

# Reconfigure stdout for UTF-8 compatibility on Windows
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Load environment variables from .env if present
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# All 30 Official Gemini Prebuilt HD Voices
ALL_GEMINI_VOICES = {
    # Upbeat / Popular Defaults
    "Puck": "Upbeat (Male - Default)",
    "Charon": "Informative (Male)",
    "Kore": "Firm (Female)",
    "Fenrir": "Excitable (Male)",
    "Aoede": "Breezy (Female)",
    "Zephyr": "Bright (Female)",
    "Leda": "Youthful (Female)",
    "Orus": "Firm (Male)",
    "Callirrhoe": "Easy-going (Female)",
    "Autonoe": "Bright (Female)",
    "Enceladus": "Breathy (Male)",
    "Iapetus": "Clear (Male)",
    "Umbriel": "Easy-going (Male)",
    "Algieba": "Smooth (Male)",
    "Despina": "Smooth (Female)",
    "Erinome": "Clear (Female)",
    "Algenib": "Gravelly (Male)",
    "Rasalgethi": "Informative (Male)",
    "Laomedeia": "Upbeat (Female)",
    "Achernar": "Soft (Female)",
    "Alnilam": "Firm (Male)",
    "Schedar": "Even (Male)",
    "Gacrux": "Mature (Female)",
    "Achird": "Friendly (Male)",
    "Zubenelgenubi": "Casual (Neutral)",
    "Sadachbia": "Lively (Neutral)",
    "Sadaltager": "Knowledgeable (Neutral)",
    "Pulcherrima": "Forward (Neutral)",
    "Vindemiatrix": "Gentle (Neutral)",
    "Sulafat": "Warm (Neutral)"
}

AVAILABLE_VOICE_NAMES = list(ALL_GEMINI_VOICES.keys())

def pcm_to_wav(pcm_bytes: bytes, sample_rate: int = 24000, channels: int = 1, sample_width: int = 2) -> bytes:
    """Wraps raw PCM bytes in a standard WAV header if not already a WAV file."""
    if pcm_bytes.startswith(b"RIFF"):
        return pcm_bytes
    
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as wav_file:
        wav_file.setnchannels(channels)
        wav_file.setsampwidth(sample_width)  # 16-bit PCM = 2 bytes per sample
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(pcm_bytes)
    return wav_buffer.getvalue()

def play_audio(file_path: str):
    """Plays the audio file on Windows."""
    print(f"\n[Playback] Playing audio file: {file_path} ...")
    try:
        import winsound
        winsound.PlaySound(file_path, winsound.SND_FILENAME)
        print("[Playback] Finished playing.")
    except Exception as e:
        print(f"[Playback] winsound notice: {e}. Opening with system default player...")
        try:
            os.startfile(file_path)
        except Exception as e2:
            print(f"[Playback] Could not launch default player: {e2}")

def generate_gemini_tts(
    text: str,
    model: str = "gemini-2.5-flash-preview-tts",
    voice: str = "Puck",
    output_path: str = "test_output.wav",
    api_key: str = None
):
    key = api_key or os.getenv("GEMINI_API_KEY")
    if not key:
        print("\n[!] No GEMINI_API_KEY detected in environment or .env file.")
        try:
            key = input("Please paste your Gemini API Key: ").strip()
        except EOFError:
            key = ""
        
        if not key:
            print("[ERROR] GEMINI_API_KEY is required to test.")
            return False, "Missing API key"

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"

    headers = {
        "Content-Type": "application/json"
    }

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": text}
                ]
            }
        ],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {
                        "voiceName": voice
                    }
                }
            }
        }
    }

    voice_desc = ALL_GEMINI_VOICES.get(voice, voice)
    print("=" * 65)
    print(f"[*] Target Model : {model}")
    print(f"[*] Voice        : {voice} ({voice_desc})")
    print(f"[*] Text Prompt  : \"{text}\"")
    print("=" * 65)
    print("[*] Sending request to Google Generative Language API...")

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, headers=headers, json=payload)
        
        if response.status_code != 200:
            print(f"[ERROR] API HTTP {response.status_code}:")
            print(response.text)
            return False, response.text

        data = response.json()
        candidates = data.get("candidates", [])
        if not candidates:
            print(f"[ERROR] No candidates returned: {json.dumps(data, indent=2)}")
            return False, json.dumps(data)

        parts = candidates[0].get("content", {}).get("parts", [])
        audio_data_b64 = None
        mime_type = "audio/wav"
        sample_rate = 24000

        for part in parts:
            if "inlineData" in part:
                inline = part["inlineData"]
                mime_type = inline.get("mimeType", mime_type)
                audio_data_b64 = inline.get("data")
                break

        if not audio_data_b64:
            print("[ERROR] No inline audio data found in response parts:")
            print(json.dumps(parts, indent=2))
            return False, json.dumps(parts)

        raw_audio = base64.b64decode(audio_data_b64)
        print(f"[*] Received {len(raw_audio)} bytes of audio data (MIME: {mime_type})")

        if "rate=" in mime_type:
            try:
                rate_str = mime_type.split("rate=")[1].split(";")[0].strip()
                sample_rate = int(rate_str)
            except Exception:
                pass

        wav_bytes = pcm_to_wav(raw_audio, sample_rate=sample_rate)

        out_file = Path(output_path).resolve()
        out_file.parent.mkdir(parents=True, exist_ok=True)
        with open(out_file, "wb") as f:
            f.write(wav_bytes)

        print(f"[SUCCESS] Audio saved to: {out_file} ({len(wav_bytes)} bytes)")
        return True, str(out_file)

    except Exception as e:
        print(f"[ERROR] Exception occurred: {e}")
        return False, str(e)

def main():
    parser = argparse.ArgumentParser(description="Test Gemini TTS with text input.")
    parser.add_argument(
        "--text",
        type=str,
        default="Hello! This is a test of the Gemini 2.5 Flash TTS model. How does this sound?",
        help="Text to convert to speech"
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gemini-2.5-flash-preview-tts",
        help="Model name (e.g. gemini-2.5-flash-preview-tts, gemini-2.0-flash)"
    )
    parser.add_argument(
        "--voice",
        type=str,
        default="Puck",
        choices=AVAILABLE_VOICE_NAMES,
        help="Voice name (Choose from 30 available Gemini prebuilt voices)"
    )
    parser.add_argument(
        "--list-voices",
        action="store_true",
        help="List all 30 available Gemini prebuilt voices with descriptions"
    )
    parser.add_argument(
        "--output",
        type=str,
        default="test_output.wav",
        help="Output audio file path"
    )
    parser.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="Gemini API Key (optional, defaults to GEMINI_API_KEY env)"
    )
    parser.add_argument(
        "--no-play",
        action="store_true",
        help="Do not play audio automatically after generation"
    )

    args = parser.parse_args()

    if args.list_voices:
        print("\n🗣️ Official Gemini 30 Prebuilt HD Voices:")
        print("-" * 55)
        for vname, vdesc in ALL_GEMINI_VOICES.items():
            print(f" • {vname:<15} : {vdesc}")
        print("-" * 55)
        return

    success, result = generate_gemini_tts(
        text=args.text,
        model=args.model,
        voice=args.voice,
        output_path=args.output,
        api_key=args.api_key
    )

    if success:
        if not args.no_play:
            play_audio(result)
    else:
        print("\n[TIP] If this preview model slug requires an alternate name on your tier, you can also test with:")
        print(f"python scripts/test_gemini_tts.py --model gemini-2.0-flash --text \"{args.text}\"")

if __name__ == "__main__":
    main()
