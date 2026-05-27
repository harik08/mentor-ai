import sqlite3
import os

db_path = "app/db/memories.db"
if not os.path.exists(db_path):
    print(f"Error: Database not found at {db_path}")
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# Define the user ID to seed (React Web Client ID only)
user_id = 12345

# Define the memories to insert
stable_memories = [
    "Male software engineer from Kerala, India, currently working in Kochi.",
    "Highly ambitious, growth-oriented, and focused on self-improvement and long-term career acceleration.",
    "Strongly desires to build a high-income, high-freedom lifestyle and eventually relocate to Bangalore, Hyderabad, Mumbai, Delhi, or Dubai.",
    "Dreams of international exposure, financial success, an attractive lifestyle, and independence.",
    "Has an entrepreneurial mindset with interest in startups, product building, and tech-driven businesses.",
    "Gym and physical appearance are key to his identity, confidence, and self-respect; wants to regain his stronger fitness version and maintain consistency.",
    "Values deep analysis, psychology, relationships, and meaningful life direction."
]

dynamic_memories = [
    "Building an app/project called 'Mentor AI'.",
    "Actively upskilling and exploring tech like Flutter, React, Node.js, Express.js, NestJS, and REST APIs.",
    "Focused on achieving significant salary growth and career acceleration in the next few years.",
    "Struggling to stay consistent across gym, personal projects, work, relationships, and future planning.",
    "Often mentally overloaded and experiences cycles of motivation, intense work, inconsistency, guilt, and restarting.",
    "Sometimes experiences anxiety about wasted potential or falling behind in life; seeks structure and clear direction.",
    "Currently conflicted in relationships between emotional connection/understanding and independence/casual exploration."
]

pattern_memories = [
    "Highly introspective and analytical; confidence is closely tied to gym consistency, appearance, and career progress.",
    "Sensitive to validation, attention, and emotional signals from people; prone to overthinking social/romantic interactions.",
    "Prefers realistic, honest, direct, and grounded advice over sugarcoating or fake/forced positivity.",
    "Values a human-like, conversational interaction style (lowercase, texting-style, no robotic filler).",
    "Oscillates between discipline/productivity and emotional distraction.",
    "Enjoys deep, introspective discussions about life, success, identity, psychology, and relationships."
]

meta_prompt = (
    "User is highly introspective, ambitious, and analytical. "
    "Prefers realistic, honest, direct, and grounded advice over sugarcoating. "
    "Responds well to conversational, human-like, and mentoring interactions. "
    "Likes deep, psychology-driven, and introspective conversations. "
    "Value-driven and avoids mediocrity."
)

print(f"Seeding memories for user ID: {user_id}...")

# 1. Update user profile meta-prompt in a backward-compatible way
cursor.execute("SELECT 1 FROM user_profiles WHERE user_id = ?", (user_id,))
exists = cursor.fetchone()
if exists:
    cursor.execute(
        "UPDATE user_profiles SET meta_prompt = ? WHERE user_id = ?",
        (meta_prompt, user_id)
    )
else:
    cursor.execute(
        "INSERT INTO user_profiles (user_id, interaction_count, meta_prompt) VALUES (?, 0, ?)",
        (user_id, meta_prompt)
    )

# 2. Delete old memories to avoid duplicates/conflicts
cursor.execute("DELETE FROM user_memories WHERE user_id = ?", (user_id,))

# 3. Insert Stable Memories
for content in stable_memories:
    cursor.execute(
        "INSERT INTO user_memories (user_id, memory_type, content, confidence) VALUES (?, 'stable', ?, 1.0)",
        (user_id, content)
    )
    
# 4. Insert Dynamic Memories
for content in dynamic_memories:
    cursor.execute(
        "INSERT INTO user_memories (user_id, memory_type, content, confidence) VALUES (?, 'dynamic', ?, 1.0)",
        (user_id, content)
    )
    
# 5. Insert Pattern Memories
for content in pattern_memories:
    cursor.execute(
        "INSERT INTO user_memories (user_id, memory_type, content, confidence) VALUES (?, 'pattern', ?, 1.0)",
        (user_id, content)
    )

conn.commit()
conn.close()
print("Database successfully seeded with new user profile details!")
