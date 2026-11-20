"""Regression checks for adaptive mentoring, context, and independent output limits."""
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from app.config.settings import settings
from app.memory.memory_retriever import format_memories_for_prompt
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.services.cognitive_analyzer import CognitiveAnalyzer
from app.services.gemini_service import GeminiService
from app.services.ollama_service import OllamaService
from app.services.openrouter_service import OpenRouterService
from app.services.reflection_agent import analyze_mentee_progress


@pytest.mark.parametrize("service_cls", [GeminiService, OpenRouterService, OllamaService])
@pytest.mark.parametrize("streaming", [False, True])
async def test_provider_omits_unset_reply_cap_and_honors_explicit_limits(service_cls, streaming, monkeypatch):
    service = service_cls()
    chunk = SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="Complete answer."), finish_reason='stop')])

    async def chunks():
        yield chunk

    async def complete(**kwargs):
        return chunks() if streaming else SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="Complete answer."))]
        )

    method = service.generate_response_stream if streaming else service.generate_response

    async def invoke(**kwargs):
        result = method(user_message="Explain this", system_prompt="Be concise", **kwargs)
        if streaming:
            assert "".join([part async for part in result]) == "Complete answer."
        else:
            assert await result == "Complete answer."

    with patch("litellm.acompletion", new=AsyncMock(side_effect=complete)) as call:
        monkeypatch.setattr(settings, "MAX_TOKENS", None)
        await invoke()
        assert "max_tokens" not in call.call_args.kwargs
        await invoke(max_tokens=400)
        assert call.call_args.kwargs["max_tokens"] == 400
        monkeypatch.setattr(settings, "MAX_TOKENS", 1200)
        await invoke()
        assert call.call_args.kwargs["max_tokens"] == 1200


def test_current_projects_survive_packet_without_duplicate_identity(temp_db):
    temp_db.add_single_memory(1, "stable", "Confirmed background sentinel")
    temp_db.add_single_memory(1, "dynamic", "Current project sentinel")
    temp_db.add_single_memory(1, "pattern", "Tentative pattern sentinel")
    context = format_memories_for_prompt(1, temp_db, include_identity=False)
    for packet in ("", "[ACCOUNTABILITY STATE] TODAY 0/0 done"):
        prompt = generate_dynamic_prompt(1, temp_db, memory_context=context, state_packet=packet)
        for sentinel in ("Confirmed background sentinel", "Current project sentinel", "Tentative pattern sentinel"):
            assert prompt.count(sentinel) == 1
        assert packet in prompt
    assert format_memories_for_prompt(2, temp_db, include_identity=False) == ""


@pytest.mark.parametrize("response", ["not JSON", "[]", '{"mode_confidence": 0.2}'])
async def test_failed_or_uncertain_analysis_does_not_force_a_question(response):
    with patch("app.services.cognitive_analyzer.llm_router.get_response", new=AsyncMock(return_value=response)) as call:
        result = await CognitiveAnalyzer.analyze_state("Explain how this database works", [])
    assert result["recommended_mode"] == "adaptive"
    assert call.call_args.kwargs["max_tokens"] == settings.ANALYZER_MAX_TOKENS
    assert call.call_args.kwargs["temperature"] == settings.ANALYZER_TEMPERATURE


async def test_reflection_updates_suggestions_without_inventing_facts_or_goals(temp_db):
    temp_db.update_cognitive_profile(1, mindset="Confirmed mindset", probing_questions='["Old question"]')
    before = temp_db.get_cognitive_profile(1)
    response = json.dumps({
        "coaching_strategy": "Answer technical questions directly; explore avoidance when relevant.",
        "reflection_insights": ["User asked for practical support."],
        "probing_questions": [],
        "mindset": "Invented mindset",
        "deduced_goals": [{"title": "Unapproved goal"}],
    })
    with patch("app.services.reflection_agent.llm_router.get_response", new=AsyncMock(return_value=response)) as call:
        await analyze_mentee_progress(1, "reflection-test", [{"role": "user", "content": "Help with my project"}], temp_db)
    call.assert_awaited_once()
    assert "User: Help with my project" in call.call_args.kwargs["system_prompt"]
    after = temp_db.get_cognitive_profile(1)
    assert after["mindset"] == before["mindset"]
    assert after["cognitive_style"] == before["cognitive_style"]
    assert after["coaching_strategy"] == json.loads(response)["coaching_strategy"]
    assert json.loads(after["probing_questions"]) == []
    assert len(temp_db.get_mentor_reflections(1)) == 1
    assert temp_db.get_user_goals(1) == []


@pytest.mark.parametrize("response", ['{}', '{"coaching_strategy": "New", "reflection_insights": "bad", "probing_questions": []}',
                                           '{"coaching_strategy": "New", "reflection_insights": [], "probing_questions": [1]}'])
async def test_invalid_reflection_cannot_overwrite_profile(response, temp_db):
    before = temp_db.get_cognitive_profile(1)
    with patch("app.services.reflection_agent.llm_router.get_response", new=AsyncMock(return_value=response)):
        await analyze_mentee_progress(1, "invalid-reflection", [{"role": "user", "content": "A conversation"}], temp_db)
    assert temp_db.get_cognitive_profile(1) == before
    assert temp_db.get_mentor_reflections(1) == []
