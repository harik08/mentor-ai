import asyncio
import sqlite3
import os
import shutil
import json
from unittest.mock import AsyncMock, patch

# Ensure test DB operates in scratch directory
TEST_DB_PATH = "scratch/test_memories.db"

# Setup scratch directory and clean previous DB
os.makedirs("scratch", exist_ok=True)
if os.path.exists(TEST_DB_PATH):
    os.remove(TEST_DB_PATH)

from app.memory.memory_manager import MemoryManager
from app.prompts.dynamic_prompt import generate_dynamic_prompt
from app.scheduler.summarization_scheduler import check_and_summarize_active_session, process_stale_session
from app.config.settings import settings

# Define mock LLM responses
mock_responses = {
    "extract": json.dumps({
        "meta_prompt": "User prefers direct technical communication and Python testing.",
        "memories": {
            "stable": [{"content": "User is a software developer named Hari.", "confidence": 0.95}],
            "dynamic": [{"content": "Currently optimizing database scaling.", "confidence": 0.85}],
            "pattern": [{"content": "Always verifies changes with unit tests.", "confidence": 0.90}]
        }
    }),
    # Mock summaries for different cycles
    "sum_1_20": json.dumps({
        "title": "Thread Introduction",
        "summary": "Hari started the session, introduced his project setup, and discussed plans to implement proactive database cleanup."
    }),
    "sum_21_30": json.dumps({
        "title": "Database Optimization",
        "summary": "[CONSOLIDATED]: Hari's initial setup plans evolved to database optimizations, adding test cases, and debugging transaction isolation levels."
    }),
    "sum_31_40": json.dumps({
        "title": "Verification Phase",
        "summary": "[CONSOLIDATED V3]: Hari's database setup and optimization evolved to full validation of rolling summaries, completing unit tests, and verifying results."
    })
}

async def mock_llm_response(user_message, system_prompt, chat_history=None, override_models=None):
    # Determine what prompt we are responding to
    if "Return the updated state in JSON format" in user_message or "EXTRACTOR_PROMPT" in system_prompt:
        return mock_responses["extract"]
    elif "Provide the JSON summary and title" in user_message or "SUMMARY_AND_TITLE_PROMPT" in system_prompt or "CONSOLIDATED_SUMMARY_PROMPT" in system_prompt:
        # Inspect system prompt to check if there is a previous summary
        if "PREVIOUS CONVERSATION SUMMARY" in system_prompt:
            if "Thread Introduction" in system_prompt or "Hari started the session" in system_prompt:
                return mock_responses["sum_21_30"]
            elif "Database Optimization" in system_prompt or "database optimizations" in system_prompt:
                return mock_responses["sum_31_40"]
        
        # Standard first summary if no previous summary is found
        if "Message 1" in system_prompt and "Message 20" in system_prompt:
            return mock_responses["sum_1_20"]
            
        return json.dumps({
            "title": "Ongoing Topic",
            "summary": "[CONSOLIDATED V3]: Ongoing discussion about system optimizations and cooldown testing."
        })
    return "Generic mock reply"

def add_chat_message_with_time(db_path, session_hash, role, content, minutes_offset):
    # Inserts a chat message with a precise timestamp offset (in minutes from 'now') to ensure strict progression
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO chat_messages (session_hash, role, content, created_at) "
            "VALUES (?, ?, ?, datetime('now', ? || ' minutes'))",
            (session_hash, role, content, f"{minutes_offset}")
        )
        conn.execute(
            "UPDATE chat_sessions SET updated_at = datetime('now', ? || ' minutes'), last_message_at = datetime('now', ? || ' minutes') "
            "WHERE session_hash = ?",
            (f"{minutes_offset}", f"{minutes_offset}", session_hash)
        )
        conn.commit()

async def run_simulation():
    print("==================================================")
    print("STARTING SUMMARIZATION FLOW SIMULATION (35+ MESSAGES)")
    print("==================================================")
    
    # Initialize MemoryManager on test DB
    memory_manager = MemoryManager(db_path=TEST_DB_PATH)
    user_id = 12345
    session_hash = "simulated_session_hash"
    
    # Override settings for simulation
    settings.ACTIVE_SESSION_SUMMARIZATION_THRESHOLD = 20
    settings.MIN_COOLDOWN_MESSAGES = 5
    
    # Create the session
    memory_manager.set_current_session(user_id, session_hash, "Initial Thread Name")
    
    # Helper to print database status and assert expectations
    def print_db_status(step_name, expected_summaries_count=None):
        print(f"\n--- Database Status: {step_name} ---")
        with sqlite3.connect(TEST_DB_PATH) as conn:
            # Check message count
            msg_count = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_hash = ?", (session_hash,)).fetchone()[0]
            print(f"Total messages in chat_messages table: {msg_count}")
            if msg_count > 0:
                rows = conn.execute("SELECT id, role, content, created_at FROM chat_messages WHERE session_hash = ? ORDER BY id ASC", (session_hash,)).fetchall()
                print(f"First message: ID={rows[0][0]}, {rows[0][1].upper()}: '{rows[0][2][:40]}...' (Created: {rows[0][3]})")
                print(f"Last message:  ID={rows[-1][0]}, {rows[-1][1].upper()}: '{rows[-1][2][:40]}...' (Created: {rows[-1][3]})")
            
            # Check summaries
            sum_count = conn.execute("SELECT COUNT(*) FROM conversation_summaries WHERE session_hash = ?", (session_hash,)).fetchone()[0]
            print(f"Total summaries in conversation_summaries table: {sum_count}")
            if sum_count > 0:
                rows = conn.execute("SELECT id, summary, period_start, period_end, message_count FROM conversation_summaries WHERE session_hash = ? ORDER BY id ASC", (session_hash,)).fetchall()
                for r in rows:
                    print(f"  * [Summary ID={r[0]}]: '{r[1]}' (messages covered: {r[4]}, period: {r[2]} to {r[3]})")
            
            # Check session title
            title = conn.execute("SELECT title FROM chat_sessions WHERE session_hash = ?", (session_hash,)).fetchone()[0]
            print(f"Active Session Title: '{title}'")
            
            # Assertions
            if expected_summaries_count is not None:
                assert sum_count == expected_summaries_count, f"Expected {expected_summaries_count} summaries, got {sum_count}"
                    
    # Simulate adding first 20 messages (10 turns) with offsets -40 to -21 minutes
    print("\n[Step 1] Adding first 20 messages...")
    for i in range(1, 21):
        role = "user" if i % 2 != 0 else "ai"
        content = f"This is Message {i}. " + ("Hari talking about setup." if role == "user" else "AI responding to setup.")
        add_chat_message_with_time(TEST_DB_PATH, session_hash, role, content, -60 + (i - 1))
        
    print_db_status("Added 20 messages (Before active trigger)", expected_summaries_count=0)
    
    # Run active check (threshold 20 reached)
    print("\n[Step 2] Triggering active session check/summarizer...")
    await check_and_summarize_active_session(user_id, session_hash, memory_manager)
    print_db_status("After 1st Summarization (Pruned down to 10 messages)", expected_summaries_count=1)
    
    # Let's inspect the generated dynamic prompt at this stage
    prompt = generate_dynamic_prompt(
        user_id=user_id,
        memory_manager=memory_manager,
        memory_context="Mock memory context",
        per_chat_history=memory_manager.get_session_history(session_hash),
        session_hash=session_hash
    )
    print("\n--- INJECTED SYSTEM PROMPT CONTEXT (After 1st summarize) ---")
    lines = prompt.split("\n")
    for line in lines[-20:]:
        if line.strip():
            print("  ", line)
            
    # Add 10 more messages (offsets -20 to -11 minutes, bringing total in DB to 20)
    print("\n[Step 3] Adding 10 more messages (total reaches threshold 20 again in DB)...")
    for i in range(21, 31):
        role = "user" if i % 2 != 0 else "ai"
        content = f"This is Message {i}. " + ("Hari debugging database." if role == "user" else "AI assisting with database.")
        add_chat_message_with_time(TEST_DB_PATH, session_hash, role, content, -40 + (i - 21))
        
    print_db_status("Added 10 more (DB reaches 20 messages)", expected_summaries_count=1)
    
    # Trigger summarizer again
    print("\n[Step 4] Triggering active session check/summarizer again...")
    await check_and_summarize_active_session(user_id, session_hash, memory_manager)
    print_db_status("After 2nd Summarization (Pruned down to 10 messages)", expected_summaries_count=1)
    
    # Verify the summary content updated
    summaries = memory_manager.get_session_summaries(session_hash)
    assert "[CONSOLIDATED]" in summaries[0]["summary"], f"Expected consolidated summary V2, got: {summaries[0]['summary']}"
    
    # Add 3 messages (offsets -30 to -28 minutes, total 13 in DB)
    print("\n[Step 5] Adding 3 messages (current total in DB: 13)...")
    for i in range(31, 34):
        role = "user" if i % 2 != 0 else "ai"
        content = f"This is Message {i}. " + ("Hari verifying dynamic summaries." if role == "user" else "AI explaining context.")
        add_chat_message_with_time(TEST_DB_PATH, session_hash, role, content, -30 + (i - 31))
        
    print_db_status("Final state (13 messages in DB, no trigger since < 20)", expected_summaries_count=1)
    
    # [Step 6] Test Cooldown Check: Add 1 message (unsummarized count is 3 + 1 = 4, which is < 5 threshold)
    print("\n[Step 6] Adding 1 message for cooldown test (< 5 threshold)...")
    for i in range(34, 35):
        role = "user" if i % 2 != 0 else "ai"
        content = f"This is Message {i}. " + ("Hari testing cooldown limits." if role == "user" else "AI explaining cooldown limits.")
        add_chat_message_with_time(TEST_DB_PATH, session_hash, role, content, -20 + (i - 34))
    
    # Trigger cooldown summarizer (should skip because unsummarized count = 4 < 5 settings.MIN_COOLDOWN_MESSAGES)
    print("  -> Running process_stale_session with is_cooldown=True...")
    session = memory_manager.get_session_by_hash(session_hash)
    await process_stale_session(session, memory_manager, is_cooldown=True)
    print_db_status("After stale session check with 4 unsummarized messages", expected_summaries_count=1)
    
    # Assert that message count remains 10 (from Step 4's prune) + 4 = 14
    msg_count_3 = memory_manager.get_chat_message_count(session_hash)
    assert msg_count_3 == 14, f"Expected 14 messages, got {msg_count_3}"
    
    # [Step 7] Test Cooldown Check: Add 2 more messages (total unsummarized count since last summary is 4 + 2 = 6, which is >= 5 threshold)
    print("\n[Step 7] Adding 2 more messages for cooldown test (bringing total unsummarized messages to 6, which is >= 5)...")
    for i in range(35, 37):
        role = "user" if i % 2 != 0 else "ai"
        content = f"This is Message {i}. " + ("Hari completing cooldown test." if role == "user" else "AI wrapping up cooldown test.")
        add_chat_message_with_time(TEST_DB_PATH, session_hash, role, content, -10 + (i - 35))
        
    # Trigger cooldown summarizer (should run successfully because unsummarized count is 6 >= 5)
    print("  -> Running process_stale_session with is_cooldown=True...")
    session = memory_manager.get_session_by_hash(session_hash)
    await process_stale_session(session, memory_manager, is_cooldown=True)
    print_db_status("After stale session check with 6 unsummarized messages", expected_summaries_count=1)
    
    # Assert that DB is pruned back to 10 messages
    msg_count_4 = memory_manager.get_chat_message_count(session_hash)
    assert msg_count_4 == 10, f"Expected 10 messages after cooldown prune, got {msg_count_4}"
    
    # Final Dynamic Prompt verification
    final_prompt = generate_dynamic_prompt(
        user_id=user_id,
        memory_manager=memory_manager,
        memory_context="Mock memory context",
        per_chat_history=memory_manager.get_session_history(session_hash),
        session_hash=session_hash
    )
    print("\n--- FINAL INJECTED SYSTEM PROMPT CONTEXT ---")
    lines = final_prompt.split("\n")
    # Verify that there's only one summary injected in the final prompt
    summary_count_in_prompt = 0
    for line in lines:
        if line.startswith("- [CONSOLIDATED]") or line.startswith("- Hari started the session"):
            summary_count_in_prompt += 1
        print("  ", line)
        
    print(f"\nSummary count in system prompt: {summary_count_in_prompt}")
    
    print("\n==================================================")
    print("SIMULATION COMPLETED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    # Patch the LLM router completion call to return our mock responses
    with patch("app.services.router.llm_router.get_response", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = mock_llm_response
        asyncio.run(run_simulation())
