import asyncio
import sqlite3
import json
from app.memory.memory_manager import MemoryManager
from app.services.reflection_agent import analyze_mentee_progress

async def main():
    print("Initializing test_cognitive_engine...")
    mm = MemoryManager()
    
    mock_user_id = 99999
    mock_session = "test-session-hash-123"
    
    # Clean up mock user database data
    with sqlite3.connect(mm.db_path) as conn:
        conn.execute("DELETE FROM user_cognitive_profile WHERE user_id = ?", (mock_user_id,))
        conn.execute("DELETE FROM mentor_reflections WHERE user_id = ?", (mock_user_id,))
        conn.execute("DELETE FROM user_goals WHERE user_id = ?", (mock_user_id,))
        conn.commit()
        
    print("Database cleaned for test user.")
    
    # Mock conversation block representing a mentee who wants to build system design skills
    # but suffers from detail-overwhelm and perfectionism
    mock_messages = [
        {"role": "user", "content": "I want to design a scalable message queue for my app, but I keep getting stuck trying to write the perfect database setup for it. I feel overwhelmed by options and haven't written a single line of code today."},
        {"role": "ai", "content": "It sounds like you're getting stuck in detail overwhelm. Let's start small: instead of worrying about the database, let's write a simple in-memory list first, then build the abstraction layer. What's the main function you need to implement first?"}
    ]
    
    print("Running background reflection agent...")
    await analyze_mentee_progress(mock_user_id, mock_session, mock_messages, mm)
    
    print("\nVerifying SQLite persistent state...")
    
    profile = mm.get_cognitive_profile(mock_user_id)
    print(f"Mindset Inferred: {profile.get('mindset')}")
    print(f"Capabilities Matrix: {profile.get('capabilities')}")
    print(f"Cognitive Style: {profile.get('cognitive_style')}")
    print(f"Coaching Strategy: {profile.get('coaching_strategy')}")
    print(f"Socratic Probing Questions: {profile.get('probing_questions')}")
    
    reflections = mm.get_mentor_reflections(mock_user_id)
    print(f"Total reflections logged: {len(reflections)}")
    if reflections:
        print(f"Key Insights from reflection: {reflections[0]['key_insights']}")
        
    goals = mm.get_user_goals(mock_user_id)
    print(f"Total deduced goals logged: {len(goals)}")
    for g in goals:
        print(f"- Goal: {g['title']} (Category: {g['category']}), Checklist: {g['checklist']}")
        
    print("\nCognitive engine test finished successfully!")

if __name__ == "__main__":
    asyncio.run(main())
