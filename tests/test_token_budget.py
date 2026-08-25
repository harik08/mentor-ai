"""
tests/test_token_budget.py — Token Quality & Optimization Tests (Phase P8).
Guards against prompt bloat, duplicate history blocks, cache volatility, and verify soft-archive.
"""
import json
import sqlite3
import pytest
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.memory.memory_manager import MemoryManager
from app.accountability import store, engine, context_packet
from app.utils.tokens import count_tokens


def test_no_duplicate_history_block(temp_db):
    """The [RECENT CONVERSATION] block has been eliminated from the dynamic prompt (D1 fix)."""
    prompt = generate_dynamic_prompt(
        user_id=801,
        memory_manager=temp_db,
        session_hash="sess_test_1",
        per_chat_history=[{"role": "user", "content": "Hello"}, {"role": "ai", "content": "Hi"}]
    )
    assert "[RECENT CONVERSATION]" not in prompt


def test_no_repeated_blocks(temp_db):
    """No block of >= 40 characters appears twice in the prompt (guardrail 1)."""
    prompt = generate_dynamic_prompt(
        user_id=802,
        memory_manager=temp_db,
        session_hash="sess_test_2",
        memory_context="Some user context here."
    )
    # Check sliding window of 40 chars
    seen = set()
    window_size = 40
    for i in range(len(prompt) - window_size):
        chunk = prompt[i:i + window_size]
        # Ignore whitespace or delimiter repetitions
        if chunk.strip() and not chunk.startswith("="):
            # Check if this exact chunk occurred non-overlapping earlier
            first_idx = prompt.find(chunk)
            second_idx = prompt.find(chunk, first_idx + window_size)
            assert second_idx == -1, f"Duplicate block found: {repr(chunk)}"


def test_static_prefix_is_stable(temp_db):
    """Everything above === VOLATILE is byte-identical across two turns with different volatile data."""
    # Turn 1 with volatile data A
    prompt_1 = generate_dynamic_prompt(
        user_id=803,
        memory_manager=temp_db,
        session_hash="sess_turn_1",
        state_packet="[ACCOUNTABILITY STATE | 2026-08-25 Tue]\nTODAY 1/3 done",
        web_search_context="Source A: Results"
    )

    # Turn 2 with volatile data B
    prompt_2 = generate_dynamic_prompt(
        user_id=803,
        memory_manager=temp_db,
        session_hash="sess_turn_2",
        state_packet="[ACCOUNTABILITY STATE | 2026-08-25 Tue]\nTODAY 2/3 done",
        web_search_context="Source B: Other results"
    )

    assert "=== VOLATILE CONTEXT" in prompt_1
    assert "=== VOLATILE CONTEXT" in prompt_2

    static_1 = prompt_1.split("=== VOLATILE CONTEXT")[0]
    static_2 = prompt_2.split("=== VOLATILE CONTEXT")[0]

    assert static_1 == static_2


def test_history_respects_token_budget(temp_db):
    """select_history accumulates messages within the token budget without overflowing."""
    session_hash = "sess_budget_test"
    # Insert 10 messages of ~100 tokens each
    for i in range(10):
        role = "user" if i % 2 == 0 else "ai"
        content = f"Message {i}: " + ("word " * 60)  # ~65 tokens
        temp_db.add_chat_message(session_hash, role, content)

    # Ask for a budget of ~150 tokens -> should return the 2 most recent messages
    selected = temp_db.select_history(session_hash, token_budget=150)
    assert len(selected) <= 3
    assert selected[-1]["content"].startswith("Message 9")


def test_archive_not_delete(temp_db):
    """archive_old_messages sets archived=1; row count is preserved in DB while get_session_history excludes them."""
    session_hash = "sess_archive_test"
    for i in range(15):
        temp_db.add_chat_message(session_hash, "user", f"Turn {i}")

    # Initial history
    history = temp_db.get_session_history(session_hash)
    assert len(history) == 15

    # Archive to keep 5
    temp_db.archive_old_messages(session_hash, keep_recent=5)

    # Active history now returns only 5
    active_history = temp_db.get_session_history(session_hash)
    assert len(active_history) == 5

    # But database still retains all 15 rows!
    with sqlite3.connect(temp_db.db_path) as conn:
        cursor = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_hash = ?", (session_hash,))
        assert cursor.fetchone()[0] == 15

        cursor_arch = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_hash = ? AND archived = 1", (session_hash,))
        assert cursor_arch.fetchone()[0] == 10


def test_soft_regression_alarm(temp_db):
    """Verifies baseline token usage doesn't unexpectedly jump > 40% from baseline."""
    import os
    baseline_path = "docs/token_baseline.json"
    if not os.path.exists(baseline_path):
        pytest.skip("docs/token_baseline.json not present")

    with open(baseline_path, "r") as f:
        data = json.load(f)
    baseline_tokens = data.get("baseline_tokens", 1244)

    prompt = generate_dynamic_prompt(
        user_id=804,
        memory_manager=temp_db,
        session_hash="sess_reg_test",
        state_packet="[ACCOUNTABILITY STATE | 2026-08-25 Tue]\nTODAY 2/5 done"
    )

    current_tokens = count_tokens(prompt)
    max_allowed = baseline_tokens * 1.40

    assert current_tokens <= max_allowed, (
        f"Token regression detected: prompt is {current_tokens} tokens, exceeding baseline {baseline_tokens} by > 40%!\n"
        f"If this increase was intentional, update docs/token_baseline.json with the new baseline."
    )
