"""Local voice endpoints and mentor-offered reminders. Models are replaced with fakes."""
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, UploadFile
import io
import wave

import app.main as main
from app.services import voice_service
from app.services.cognitive_analyzer import accepts_reminder_offer, prepare_actions


def test_speakable_removes_symbols_a_voice_should_not_read():
    text = "**Nice** work 🎉 see [this](https://x.test) https://y.test\n```code```\n- done"
    assert voice_service.speakable(text) == "Nice work see this - done"


def test_recordings_are_decoded_to_16khz_mono():
    pytest.importorskip("av")
    recording = io.BytesIO()
    with wave.open(recording, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(bytes(48000 * 4))
    samples = voice_service._decode(recording.getvalue())
    assert samples.dtype.name == "float32" and abs(samples.size - 16000) < 100


async def test_cloud_mode_transcribes_with_groq_and_never_loads_the_laptop_model(monkeypatch):
    monkeypatch.setattr(main.settings, "VOICE_ENGINE", "cloud")
    monkeypatch.setattr(voice_service, "stt_available", lambda: True)
    local = AsyncMock()
    monkeypatch.setattr(voice_service, "transcribe", local)
    monkeypatch.setattr(main.groq_service, "transcribe_audio", AsyncMock(return_value={"text": "hi from groq"}))
    result = await main.transcribe_audio(UploadFile(io.BytesIO(b"audio"), filename="a.wav"))
    assert result == {"text": "hi from groq"}
    local.assert_not_awaited()


async def test_cloud_mode_speaks_with_edge_tts_and_maps_unknown_voices(monkeypatch):
    monkeypatch.setattr(main.settings, "VOICE_ENGINE", "cloud")
    local = AsyncMock()
    monkeypatch.setattr(voice_service, "synthesize", local)
    cloud = AsyncMock(return_value=b"ID3mp3")
    monkeypatch.setattr(main, "_cloud_speech", cloud)
    response = await main.text_to_speech(main.SpeechRequest(text="Hello there", voice="af_heart", speed=1.2))
    assert response.media_type == "audio/mpeg" and response.body == b"ID3mp3"
    cloud.assert_awaited_once_with("Hello there", "af_heart", 1.2)
    local.assert_not_awaited()
    assert (await main.audio_status())["server_tts"] is True


async def test_transcription_prefers_the_laptop_and_never_calls_groq(monkeypatch):
    monkeypatch.setattr(main.settings, "VOICE_ENGINE", "local")
    monkeypatch.setattr(voice_service, "stt_available", lambda: True)
    monkeypatch.setattr(voice_service, "transcribe", AsyncMock(return_value="hello mentor"))
    groq = AsyncMock()
    monkeypatch.setattr(main.groq_service, "transcribe_audio", groq)
    result = await main.transcribe_audio(UploadFile(io.BytesIO(b"audio"), filename="a.wav"))
    assert result == {"text": "hello mentor"}
    groq.assert_not_awaited()


async def test_speech_returns_wav_and_reports_a_missing_voice(monkeypatch):
    monkeypatch.setattr(main.settings, "VOICE_ENGINE", "local")
    monkeypatch.setattr(voice_service, "tts_available", lambda: True)
    monkeypatch.setattr(voice_service, "synthesize", AsyncMock(return_value=b"RIFFdata"))
    response = await main.text_to_speech(main.SpeechRequest(text="Hello there"))
    assert response.media_type == "audio/wav" and response.body == b"RIFFdata"
    assert (await main.text_to_speech(main.SpeechRequest(text="🎉"))).status_code == 204
    monkeypatch.setattr(voice_service, "tts_available", lambda: False)
    with pytest.raises(HTTPException) as error:
        await main.text_to_speech(main.SpeechRequest(text="Hello"))
    assert error.value.status_code == 503


def test_agreeing_to_an_offered_reminder_creates_a_proposal_not_a_saved_action():
    offer = [{"role": "ai", "content": "Want a reminder at 10:30 tonight to put the phone away?"}]
    assert accepts_reminder_offer("yeah sure", offer)
    assert not accepts_reminder_offer("no thanks", offer)
    assert not accepts_reminder_offer("yes", [{"role": "ai", "content": "How was work?"}])
    state = {"extracted_task": {"title": "Phone away", "schedule_time": "2026-11-25 22:30:00",
                               "auto_execute": True, "request_quote": "yeah sure"}}
    prepare_actions(state, "yeah sure", accepted_offer="yeah sure")
    assert state["extracted_task"]["title"] == "Phone away"
    assert state["extracted_task"]["auto_execute"] is False
