import os
import sqlite3
from typing import Dict, List, Any, Optional
from datetime import datetime
from app.config.paths import DB_PATH
from app.utils.logger import get_logger

logger = get_logger(__name__)

class MemoryManager:
    """
    Lightweight SQLite-based memory storage.
    Handles stable, dynamic, and pattern memories for users.
    Supports cooldown-based conversation summarization.
    """
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or DB_PATH
        if os.path.dirname(self.db_path):
            os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        self._init_db()

    def _get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=15000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _safe_add_column(self, conn, table: str, column: str, ddl: str):
        try:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        except sqlite3.OperationalError:
            pass  # column already exists

    def _init_db(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS schema_meta (
                    key TEXT PRIMARY KEY,
                    applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    memory_type TEXT NOT NULL, -- 'stable', 'dynamic', 'pattern'
                    content TEXT NOT NULL,
                    confidence REAL DEFAULT 1.0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_profiles (
                    user_id INTEGER PRIMARY KEY,
                    interaction_count INTEGER DEFAULT 0,
                    meta_prompt TEXT DEFAULT '',
                    current_session_id TEXT DEFAULT 'default'
                )
            ''')
            
            # Migrations for user_profiles
            self._safe_add_column(conn, "user_profiles", "current_session_id", "TEXT DEFAULT 'default'")
            self._safe_add_column(conn, "user_profiles", "autonomous_protocol", "TEXT DEFAULT 'standard'")
            self._safe_add_column(conn, "user_profiles", "compliance_score", "REAL DEFAULT 100.0")
                
            conn.execute('''
                CREATE TABLE IF NOT EXISTS mentor_directives (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    directive TEXT NOT NULL,
                    status TEXT DEFAULT 'assigned',
                    assigned_date TEXT DEFAULT CURRENT_DATE,
                    verification_notes TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS compliance_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    log_date TEXT DEFAULT CURRENT_DATE,
                    compliance_score REAL DEFAULT 100.0,
                    completed_count INTEGER DEFAULT 0,
                    assigned_count INTEGER DEFAULT 0,
                    protocol_used TEXT DEFAULT 'standard',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_life_audit (
                    user_id INTEGER PRIMARY KEY,
                    sleep_bedtime TEXT DEFAULT '00:00',
                    sleep_waketime TEXT DEFAULT '08:00',
                    primary_distractions TEXT DEFAULT '[]',
                    hours_lost_daily REAL DEFAULT 0.0,
                    core_goals TEXT DEFAULT '[]',
                    friction_pattern TEXT DEFAULT '',
                    authority_accepted INTEGER DEFAULT 1,
                    completed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS proactive_interventions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    intervention_type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    triggered_date TEXT DEFAULT CURRENT_DATE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_hash TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    title TEXT DEFAULT 'New Chat',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    summarized INTEGER DEFAULT 0,
                    last_message_at TIMESTAMP DEFAULT NULL,
                    manually_named INTEGER DEFAULT 0,
                    auto_named INTEGER DEFAULT 0
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_hash TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    task_proposal TEXT DEFAULT NULL,
                    task_status TEXT DEFAULT NULL,
                    action_bridge TEXT DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            self._safe_add_column(conn, "chat_messages", "task_proposal", "TEXT DEFAULT NULL")
            self._safe_add_column(conn, "chat_messages", "task_status", "TEXT DEFAULT NULL")
            self._safe_add_column(conn, "chat_messages", "action_bridge", "TEXT DEFAULT NULL")
            self._safe_add_column(conn, "chat_messages", "archived", "INTEGER DEFAULT 0")

            conn.execute('''
                CREATE TABLE IF NOT EXISTS conversation_summaries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_hash TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    message_count INTEGER DEFAULT 0,
                    period_start TIMESTAMP,
                    period_end TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS response_feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_hash TEXT NOT NULL,
                    user_message TEXT NOT NULL,
                    ai_response TEXT NOT NULL,
                    rating TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_cognitive_profile (
                    user_id INTEGER PRIMARY KEY,
                    mindset TEXT DEFAULT '',
                    capabilities TEXT DEFAULT '{"strengths": [], "emerging_skills": [], "friction_points": []}',
                    cognitive_style TEXT DEFAULT '{"abstraction_level": 0.5, "problem_solving_style": "unclassified", "motivation_profile": "unclassified"}',
                    coaching_strategy TEXT DEFAULT '',
                    probing_questions TEXT DEFAULT '[]',
                    life_balance TEXT DEFAULT '{"Career": 70, "Health": 65, "Mindset": 75, "Habits": 60, "Relationships": 70}',
                    last_updated TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            self._safe_add_column(conn, "user_cognitive_profile", "life_balance", "TEXT DEFAULT '{\"Career\": 70, \"Health\": 65, \"Mindset\": 75, \"Habits\": 60, \"Relationships\": 70}'")

            conn.execute('''
                CREATE TABLE IF NOT EXISTS mentor_reflections (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    session_hash TEXT NOT NULL,
                    key_insights TEXT NOT NULL,
                    mindset_analysis TEXT NOT NULL,
                    coaching_playbook TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    category TEXT DEFAULT 'Personal',
                    status TEXT DEFAULT 'active',
                    due_date TEXT,
                    progress REAL DEFAULT 0.0,
                    checklist TEXT DEFAULT '[]',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS scheduled_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT DEFAULT '',
                    schedule_time TIMESTAMP NOT NULL,
                    cron_expression TEXT DEFAULT '',
                    is_completed INTEGER DEFAULT 0,
                    context TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS push_subscriptions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    subscription_info TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            # Migration: add endpoint column + unique index for push dedupe
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(push_subscriptions)").fetchall()]
                if "endpoint" not in cols:
                    conn.execute("ALTER TABLE push_subscriptions ADD COLUMN endpoint TEXT")
                    conn.execute("""
                        UPDATE push_subscriptions
                        SET endpoint = json_extract(subscription_info, '$.endpoint')
                        WHERE endpoint IS NULL
                    """)
                # Collapse pre-existing duplicates before the unique index is created
                conn.execute("""
                    DELETE FROM push_subscriptions
                    WHERE id NOT IN (
                        SELECT MAX(id) FROM push_subscriptions
                        WHERE endpoint IS NOT NULL
                        GROUP BY user_id, endpoint
                    )
                    AND endpoint IS NOT NULL
                """)
                conn.execute("""
                    CREATE UNIQUE INDEX IF NOT EXISTS idx_push_sub_user_endpoint
                    ON push_subscriptions(user_id, endpoint)
                """)
            except Exception as mig_err:
                logger.error(f"push_subscriptions migration failed: {mig_err}")
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_routines (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    description TEXT,
                    system_instruction TEXT NOT NULL,
                    trigger_type TEXT DEFAULT 'manual',
                    schedule_time TEXT,
                    session_behavior TEXT DEFAULT 'new_session',
                    is_enabled INTEGER DEFAULT 1,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_life_plan (
                    user_id INTEGER PRIMARY KEY,
                    long_term_vision TEXT DEFAULT '',
                    medium_term_milestones TEXT DEFAULT '[]',
                    active_habits TEXT DEFAULT '[]',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS daily_briefings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    briefing_date TEXT NOT NULL,
                    progress_summary TEXT DEFAULT '',
                    direction_note TEXT DEFAULT '',
                    suggested_actions TEXT DEFAULT '[]',
                    message TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, briefing_date)
                )
            ''')

            # ─────────────────────────────────────────────────────────────
            # Accountability Architecture Tables (P1)
            # ─────────────────────────────────────────────────────────────
            conn.execute('''
                CREATE TABLE IF NOT EXISTS commitments (
                    id                INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id           INTEGER NOT NULL,
                    goal_id           INTEGER,               -- FK -> user_goals.id, nullable
                    title             TEXT    NOT NULL,
                    description       TEXT    DEFAULT '',
                    kind              TEXT    NOT NULL DEFAULT 'habit',   -- habit | task | directive
                    source            TEXT    NOT NULL DEFAULT 'user',    -- user | mentor | system
                    schedule_json     TEXT    NOT NULL DEFAULT '{"freq":"daily"}',
                    time_of_day       TEXT    DEFAULT '',    -- "HH:MM" IST, '' = anytime
                    grace_minutes     INTEGER DEFAULT 0,
                    start_date        TEXT    NOT NULL,      -- YYYY-MM-DD
                    end_date          TEXT    DEFAULT '',    -- '' = open ended
                    deadline_date     TEXT    DEFAULT '',    -- hard deadline for kind='task'
                    is_active         INTEGER DEFAULT 1,
                    priority          INTEGER DEFAULT 2,     -- 1 high, 2 normal, 3 low
                    current_streak    INTEGER DEFAULT 0,
                    longest_streak    INTEGER DEFAULT 0,
                    last_completed_on TEXT    DEFAULT '',
                    created_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_commitments_user_active ON commitments(user_id, is_active)')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS commitment_instances (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    commitment_id   INTEGER NOT NULL,
                    user_id         INTEGER NOT NULL,
                    due_date        TEXT    NOT NULL,        -- YYYY-MM-DD (IST)
                    due_time        TEXT    DEFAULT '',      -- HH:MM
                    status          TEXT    NOT NULL DEFAULT 'pending',
                    completed_at    TIMESTAMP,
                    recorded_by     TEXT    DEFAULT '',      -- user | system | mentor
                    note            TEXT    DEFAULT '',      -- user's reason for skip/miss
                    notified_at     TIMESTAMP,
                    reminder_count  INTEGER DEFAULT 0,
                    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(commitment_id, due_date)
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_ci_user_date ON commitment_instances(user_id, due_date)')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_ci_status ON commitment_instances(user_id, status, due_date)')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS accountability_events (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id       INTEGER NOT NULL,
                    event_type    TEXT    NOT NULL,
                    severity      INTEGER DEFAULT 2,        -- 1 critical, 2 normal, 3 info
                    subject_type  TEXT    DEFAULT '',       -- commitment | goal | session
                    subject_id    INTEGER,
                    payload_json  TEXT    DEFAULT '{}',
                    dedupe_key    TEXT    NOT NULL,         -- e.g. "repeated_miss:14:2026-08-25"
                    status        TEXT    DEFAULT 'new',    -- new | handled | suppressed
                    handled_at    TIMESTAMP,
                    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, dedupe_key)
                )
            ''')

            # ─────────────────────────────────────────────────────────────
            # Daily Accountability & Life Ticker Tables (Workstream E)
            # ─────────────────────────────────────────────────────────────
            conn.execute('''
                CREATE TABLE IF NOT EXISTS daily_checkins (
                    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id                 INTEGER NOT NULL,
                    date                    TEXT NOT NULL,
                    checkin_type            TEXT NOT NULL,
                    completed_at            TEXT NOT NULL,
                    day_score               INTEGER DEFAULT 5,
                    primary_win             TEXT DEFAULT '',
                    primary_blocker         TEXT DEFAULT '',
                    tomorrow_top_priority   TEXT DEFAULT '',
                    hours_slept             REAL DEFAULT 0.0,
                    energy_level            INTEGER DEFAULT 3,
                    notes                   TEXT DEFAULT '',
                    UNIQUE(user_id, date, checkin_type)
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_daily_checkins_user_date ON daily_checkins(user_id, date)')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS checkin_nudges (
                    id              INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id         INTEGER NOT NULL,
                    date            TEXT NOT NULL,
                    nudge_type      TEXT NOT NULL,
                    scheduled_time  TEXT NOT NULL,
                    delivered_at    TEXT DEFAULT NULL,
                    responded_at    TEXT DEFAULT NULL,
                    status          TEXT DEFAULT 'pending'
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_nudges_user_date ON checkin_nudges(user_id, date)')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS accountability_streaks (
                    user_id                 INTEGER PRIMARY KEY,
                    current_streak          INTEGER DEFAULT 0,
                    longest_streak          INTEGER DEFAULT 0,
                    last_checkin_date       TEXT DEFAULT '',
                    total_checkins          INTEGER DEFAULT 0,
                    perfect_days_count      INTEGER DEFAULT 0,
                    updated_at              TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            conn.execute('''
                CREATE TABLE IF NOT EXISTS user_notification_prefs (
                    user_id           INTEGER PRIMARY KEY,
                    quiet_start       TEXT DEFAULT '22:00',
                    quiet_end         TEXT DEFAULT '08:00',
                    max_per_day       INTEGER DEFAULT 3,
                    checkin_deadline  TEXT DEFAULT '23:59',
                    push_enabled      INTEGER DEFAULT 1,
                    updated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Safe additive columns
            self._safe_add_column(conn, "user_goals", "postpone_count", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "user_goals", "blockers", "TEXT DEFAULT ''")
            self._safe_add_column(conn, "user_goals", "progress_pct", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "user_goals", "last_activity_at", "TIMESTAMP")
            self._safe_add_column(conn, "user_goals", "archived", "INTEGER DEFAULT 0")

            self._safe_add_column(conn, "scheduled_tasks", "postpone_count", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "scheduled_tasks", "blockers", "TEXT DEFAULT ''")
            self._safe_add_column(conn, "scheduled_tasks", "status", "TEXT DEFAULT 'pending'")
            self._safe_add_column(conn, "scheduled_tasks", "notified_at", "TIMESTAMP")
            self._safe_add_column(conn, "scheduled_tasks", "migrated_commitment_id", "INTEGER DEFAULT NULL")

            self._safe_add_column(conn, "commitment_instances", "skip_reason", "TEXT DEFAULT ''")

            self._safe_add_column(conn, "chat_sessions", "summarized", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "chat_sessions", "last_message_at", "TIMESTAMP DEFAULT NULL")
            self._safe_add_column(conn, "chat_sessions", "manually_named", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "chat_sessions", "auto_named", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "chat_sessions", "routine_id", "INTEGER DEFAULT NULL")
            self._safe_add_column(conn, "chat_messages", "message_kind", "TEXT DEFAULT 'chat'")
            self._safe_add_column(conn, "chat_messages", "proactive_type", "TEXT DEFAULT ''")
            
            try:
                conn.execute("UPDATE chat_messages SET role = 'ai' WHERE role = 'assistant'")
            except Exception as e:
                logger.error(f"role normalisation failed: {e}")

            # Guarded one-time backfill
            cursor = conn.execute("SELECT key FROM schema_meta WHERE key = 'p1_backfill'")
            if not cursor.fetchone():
                conn.execute('''
                    UPDATE user_goals 
                    SET progress_pct = CASE 
                        WHEN progress <= 1.0 THEN CAST(ROUND(progress * 100) AS INTEGER) 
                        ELSE CAST(progress AS INTEGER) 
                    END
                    WHERE progress_pct = 0 OR progress_pct IS NULL
                ''')
                conn.execute('''
                    UPDATE user_goals 
                    SET last_activity_at = COALESCE(updated_at, created_at)
                    WHERE last_activity_at IS NULL
                ''')
                conn.execute('''
                    UPDATE scheduled_tasks 
                    SET status = CASE WHEN is_completed = 1 THEN 'done' ELSE 'pending' END
                ''')
                conn.execute("INSERT INTO schema_meta (key) VALUES ('p1_backfill')")
                conn.commit()

            # Guarded one-time cron migration
            cursor = conn.execute("SELECT key FROM schema_meta WHERE key = 'p1_cron_migration'")
            if not cursor.fetchone():
                try:
                    from app.accountability.cron_migration import migrate_cron_tasks
                    migrate_cron_tasks(db_path=self.db_path)
                    conn.execute("INSERT INTO schema_meta (key) VALUES ('p1_cron_migration')")
                    conn.commit()
                except Exception as cron_err:
                    logger.error(f"Failed to run cron migration on startup: {cron_err}")
            
            conn.commit()

    def get_user_memories(self, user_id: int) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieves all memories for a user grouped by type."""
        memories = {"stable": [], "dynamic": [], "pattern": []}
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM user_memories WHERE user_id = ?", (user_id,)
                )
                for row in cursor:
                    m_type = row["memory_type"]
                    if m_type in memories:
                        memories[m_type].append({
                            "id": row["id"],
                            "content": row["content"],
                            "confidence": row["confidence"],
                            "created_at": row["created_at"],
                            "updated_at": row["updated_at"]
                        })
        except Exception as e:
            logger.error(f"Error retrieving memories for user {user_id}: {e}")
        return memories

    def save_memories(self, user_id: int, parsed_memories: Dict[str, List[Dict[str, Any]]]):
        """
        Replaces user memories with the newly extracted ones.
        Preserves original created_at timestamps if the content remains exactly the same,
        otherwise updates timestamps, allowing dynamic evolution.
        """
        current_memories = self.get_user_memories(user_id)
        
        with sqlite3.connect(self.db_path) as conn:
            # Clear existing memories to write the new evolved state
            conn.execute("DELETE FROM user_memories WHERE user_id = ?", (user_id,))
            
            for m_type, items in parsed_memories.items():
                if m_type not in ["stable", "dynamic", "pattern"]:
                    continue
                    
                for item in items:
                    content = item.get("content", "").strip()
                    if not content:
                        continue
                        
                    confidence = item.get("confidence", 1.0)
                    
                    # Check if this exact memory existed before to preserve created_at
                    existing = next(
                        (m for m in current_memories.get(m_type, []) if m["content"] == content), 
                        None
                    )
                    
                    if existing:
                        conn.execute('''
                            INSERT INTO user_memories (user_id, memory_type, content, confidence, created_at, updated_at)
                            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                        ''', (user_id, m_type, content, confidence, existing["created_at"]))
                    else:
                        conn.execute('''
                            INSERT INTO user_memories (user_id, memory_type, content, confidence, created_at, updated_at)
                            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                        ''', (user_id, m_type, content, confidence))
            conn.commit()

    def get_user_profile(self, user_id: int) -> Dict[str, Any]:
        """Retrieves or creates the user's profile."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM user_profiles WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            else:
                conn.execute(
                    "INSERT INTO user_profiles (user_id, interaction_count, meta_prompt, current_session_id) VALUES (?, ?, ?, ?)",
                    (user_id, 0, '', 'default')
                )
                conn.commit()
                return {'user_id': user_id, 'interaction_count': 0, 'meta_prompt': '', 'current_session_id': 'default'}

    def update_user_profile(self, user_id: int, meta_prompt: str):
        """Updates the self-learned adaptive style notes."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE user_profiles SET meta_prompt = ? WHERE user_id = ?",
                (meta_prompt, user_id)
            )
            conn.commit()

    def get_user_notification_prefs(self, user_id: int) -> Dict[str, Any]:
        """Retrieves user notification preferences or defaults."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT user_id, quiet_start, quiet_end, max_per_day, checkin_deadline, push_enabled FROM user_notification_prefs WHERE user_id = ?",
                    (user_id,)
                )
                row = cursor.fetchone()
                if row:
                    return {
                        "user_id": row["user_id"],
                        "quiet_start": row["quiet_start"] or "22:00",
                        "quiet_end": row["quiet_end"] or "08:00",
                        "max_per_day": row["max_per_day"] if row["max_per_day"] is not None else 3,
                        "checkin_deadline": row["checkin_deadline"] or "23:59",
                        "push_enabled": bool(row["push_enabled"]),
                    }
        except Exception as e:
            logger.error(f"Error fetching notification prefs for user {user_id}: {e}")

        return {
            "user_id": user_id,
            "quiet_start": "22:00",
            "quiet_end": "08:00",
            "max_per_day": 3,
            "checkin_deadline": "23:59",
            "push_enabled": True,
        }

    def set_user_notification_prefs(self, user_id: int, prefs: Dict[str, Any]) -> None:
        """Upserts user notification preferences."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("""
                    INSERT INTO user_notification_prefs (user_id, quiet_start, quiet_end, max_per_day, checkin_deadline, push_enabled, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        quiet_start = excluded.quiet_start,
                        quiet_end = excluded.quiet_end,
                        max_per_day = excluded.max_per_day,
                        checkin_deadline = excluded.checkin_deadline,
                        push_enabled = excluded.push_enabled,
                        updated_at = CURRENT_TIMESTAMP
                """, (
                    user_id,
                    prefs.get("quiet_start", "22:00"),
                    prefs.get("quiet_end", "08:00"),
                    int(prefs.get("max_per_day", 3)),
                    prefs.get("checkin_deadline", "23:59"),
                    1 if prefs.get("push_enabled", True) else 0,
                ))
                conn.commit()
        except Exception as e:
            logger.error(f"Error updating notification prefs for user {user_id}: {e}")
            
    def increment_interaction(self, user_id: int):
        """Increments the total interaction count for the user."""
        with sqlite3.connect(self.db_path) as conn:
            # Ensure profile exists first
            self.get_user_profile(user_id)
            conn.execute("UPDATE user_profiles SET interaction_count = interaction_count + 1 WHERE user_id = ?", (user_id,))
            conn.commit()

    # --- Session Management Methods ---
    
    def get_current_session(self, user_id: int) -> dict:
        import uuid
        profile = self.get_user_profile(user_id)
        session_hash = profile.get("current_session_id", "default")
        
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM chat_sessions WHERE session_hash = ?", (session_hash,))
            row = cursor.fetchone()
            if not row:
                session_hash = f"main_chat_{user_id}"
                self.set_current_session(user_id, session_hash, "Daily Sync (Home)")
                cursor = conn.execute("SELECT * FROM chat_sessions WHERE session_hash = ?", (session_hash,))
                row = cursor.fetchone()
        return dict(row)

    def set_current_session(self, user_id: int, session_hash: str, title: str = "New Chat"):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO chat_sessions (session_hash, user_id, title) VALUES (?, ?, ?)",
                (session_hash, user_id, title)
            )
            conn.execute(
                "UPDATE user_profiles SET current_session_id = ? WHERE user_id = ?",
                (session_hash, user_id)
            )
            conn.commit()

    def update_session_title(self, session_hash: str, title: str):
        """Updates the title of an existing chat session and marks it as auto named."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE chat_sessions SET title = ?, auto_named = 1, updated_at = CURRENT_TIMESTAMP WHERE session_hash = ?",
                (title, session_hash)
            )
            conn.commit()

    def rename_session(self, session_hash: str, title: str):
        """Renames a session and marks it as manually named to bypass auto-cooldown renaming."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE chat_sessions SET title = ?, manually_named = 1, updated_at = CURRENT_TIMESTAMP WHERE session_hash = ?",
                (title, session_hash)
            )
            conn.commit()

    def delete_session(self, session_hash: str):
        """Deletes all messages, summaries, and the session record itself for a given session hash."""
        if session_hash.startswith("main_chat_"):
            return # Block deletion of main chat

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM chat_messages WHERE session_hash = ?", (session_hash,))
            conn.execute("DELETE FROM conversation_summaries WHERE session_hash = ?", (session_hash,))
            conn.execute("DELETE FROM chat_sessions WHERE session_hash = ?", (session_hash,))
            conn.commit()

    def clean_empty_sessions(self, user_id: int, exclude_session_hash: Optional[str] = None):
        """Deletes sessions belonging to user_id that have 0 messages in chat_messages."""
        main_chat_hash = f"main_chat_{user_id}"
        with sqlite3.connect(self.db_path) as conn:
            if exclude_session_hash:
                conn.execute(
                    """
                    DELETE FROM chat_sessions 
                    WHERE user_id = ? 
                      AND session_hash != ? 
                      AND session_hash != ?
                      AND session_hash NOT IN (SELECT DISTINCT session_hash FROM chat_messages)
                    """,
                    (user_id, exclude_session_hash, main_chat_hash)
                )
            else:
                conn.execute(
                    """
                    DELETE FROM chat_sessions 
                    WHERE user_id = ? 
                      AND session_hash != ?
                      AND session_hash NOT IN (SELECT DISTINCT session_hash FROM chat_messages)
                    """,
                    (user_id, main_chat_hash)
                )
            conn.commit()

    def get_user_sessions(self, user_id: int) -> list:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM chat_sessions WHERE user_id = ? ORDER BY updated_at DESC", (user_id,))
            sessions = [dict(row) for row in cursor.fetchall()]
            
            # Hybrid Architecture: Ensure main chat exists
            main_hash = f"main_chat_{user_id}"
            has_main = any(s["session_hash"] == main_hash for s in sessions)
            if not has_main:
                conn.execute(
                    "INSERT OR IGNORE INTO chat_sessions (session_hash, user_id, title, manually_named) VALUES (?, ?, ?, 1)",
                    (main_hash, user_id, "Daily Sync (Home)")
                )
                conn.commit()
                cursor = conn.execute("SELECT * FROM chat_sessions WHERE session_hash = ?", (main_hash,))
                main_row = cursor.fetchone()
                if main_row:
                    sessions.insert(0, dict(main_row))
            
            return sessions

    def get_all_user_session_hashes(self, user_id: int) -> list:
        """Returns all session hashes for a user, used for batch cognitive profile seeding."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT session_hash FROM chat_sessions WHERE user_id = ? ORDER BY created_at ASC", (user_id,))
            return [row[0] for row in cursor.fetchall()]

    def get_session_by_id(self, user_id: int, local_id: int) -> dict:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM chat_sessions WHERE user_id = ? AND id = ?", (user_id, local_id))
            row = cursor.fetchone()
            return dict(row) if row else None

    # --- Chat History Methods ---
    
    def add_chat_message(self, session_hash: str, role: str, content: str, 
                         task_proposal: Optional[str] = None, 
                         task_status: Optional[str] = None, 
                         action_bridge: Optional[str] = None,
                         message_kind: str = "chat",
                         proactive_type: str = "") -> int:
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "INSERT INTO chat_messages (session_hash, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (session_hash, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type)
            )
            conn.execute(
                "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP, last_message_at = CURRENT_TIMESTAMP WHERE session_hash = ?",
                (session_hash,)
            )
            conn.commit()
            return cursor.lastrowid

    def get_session_history(self, session_hash: str, limit: Optional[int] = None) -> list:
        """Returns the most recent non-archived messages in chronological order as a list of dicts with parsed metadata and stable ID."""
        import json
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if limit:
                cursor = conn.execute(
                    "SELECT id, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type FROM chat_messages WHERE session_hash = ? AND COALESCE(archived, 0) = 0 ORDER BY id DESC LIMIT ?",
                    (session_hash, limit)
                )
            else:
                cursor = conn.execute(
                    "SELECT id, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type FROM chat_messages WHERE session_hash = ? AND COALESCE(archived, 0) = 0 ORDER BY id DESC",
                    (session_hash,)
                )
            rows = cursor.fetchall()
            
            result = []
            for row in reversed(rows):
                row_keys = row.keys()
                item = {
                    "id": row["id"],
                    "role": row["role"],
                    "content": row["content"],
                    "message_kind": row["message_kind"] if "message_kind" in row_keys and row["message_kind"] else "chat",
                    "proactive_type": row["proactive_type"] if "proactive_type" in row_keys and row["proactive_type"] else "",
                }
                if row["task_proposal"]:
                    try:
                        item["task_proposal"] = json.loads(row["task_proposal"])
                    except Exception:
                        item["task_proposal"] = row["task_proposal"]
                if row["task_status"]:
                    item["task_status"] = row["task_status"]
                if row["action_bridge"]:
                    try:
                        item["action_bridge"] = json.loads(row["action_bridge"])
                    except Exception:
                        item["action_bridge"] = row["action_bridge"]
                result.append(item)
            return result

    def select_history(self, session_hash: str, token_budget: int = 6000, min_turns: int = 0) -> list:
        """
        Token-aware history selection: walks newest to oldest messages, accumulating
        tokens until token_budget is reached, ensuring a minimum floor of min_turns (min_turns * 2 messages).
        Returns messages in chronological order.
        """
        from app.utils.tokens import count_tokens
        # Fetch up to 100 recent non-archived messages
        all_recent = self.get_session_history(session_hash, limit=100)
        if not all_recent:
            return []
            
        selected = []
        accumulated_tokens = 0
        min_messages = min_turns * 2
        
        # Walk backwards (newest to oldest)
        for msg in reversed(all_recent):
            msg_tokens = count_tokens(msg.get("content", ""))
            if accumulated_tokens + msg_tokens > token_budget and len(selected) >= min_messages:
                break
            selected.append(msg)
            accumulated_tokens += msg_tokens
            
        # Return in chronological order
        return list(reversed(selected))

    def get_message_by_id(self, message_id: int) -> Optional[dict]:
        """Retrieves a single chat message by ID with parsed metadata."""
        import json
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT id, session_hash, role, content, task_proposal, task_status, action_bridge, created_at FROM chat_messages WHERE id = ?",
                    (message_id,)
                )
                row = cursor.fetchone()
                if not row:
                    return None
                item = {
                    "id": row["id"],
                    "session_hash": row["session_hash"],
                    "role": row["role"],
                    "content": row["content"],
                    "created_at": row["created_at"]
                }
                if row["task_proposal"]:
                    try:
                        item["task_proposal"] = json.loads(row["task_proposal"])
                    except Exception:
                        item["task_proposal"] = row["task_proposal"]
                if row["task_status"]:
                    item["task_status"] = row["task_status"]
                if row["action_bridge"]:
                    try:
                        item["action_bridge"] = json.loads(row["action_bridge"])
                    except Exception:
                        item["action_bridge"] = row["action_bridge"]
                return item
        except Exception as e:
            logger.error(f"Error getting message {message_id}: {e}")
            return None

    def update_message_status(self, message_id: int, task_status: Optional[str] = None, action_bridge_status: Optional[str] = None) -> bool:
        """Updates task_status or action_bridge status for a specific message by its stable primary key ID. Returns True only if a row was updated."""
        import json
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute("SELECT id, task_proposal, action_bridge FROM chat_messages WHERE id = ?", (message_id,))
                row = cursor.fetchone()
                if not row:
                    return False
                
                if task_status is not None:
                    conn.execute("UPDATE chat_messages SET task_status = ? WHERE id = ?", (task_status, message_id))
                
                if action_bridge_status is not None:
                    raw_bridge = row["action_bridge"]
                    if raw_bridge:
                        try:
                            bridge_data = json.loads(raw_bridge) if isinstance(raw_bridge, str) else raw_bridge
                            if isinstance(bridge_data, dict):
                                bridge_data["status"] = action_bridge_status
                            else:
                                bridge_data = {"status": action_bridge_status}
                        except Exception:
                            bridge_data = {"status": action_bridge_status}
                    else:
                        bridge_data = {"status": action_bridge_status}
                    conn.execute("UPDATE chat_messages SET action_bridge = ? WHERE id = ?", (json.dumps(bridge_data), message_id))
                
                conn.commit()
                return True
        except Exception as e:
            logger.error(f"Error updating message status for message {message_id}: {e}")
            return False

    def update_message_status_by_index(self, session_hash: str, message_index: int, task_status: Optional[str] = None, action_bridge_status: Optional[str] = None) -> bool:
        """Fallback: resolves message_index against the same 100-row window get_session_history serves."""
        try:
            history = self.get_session_history(session_hash, limit=100)
            if 0 <= message_index < len(history):
                target_msg_id = history[message_index].get("id")
                if target_msg_id is not None:
                    return self.update_message_status(target_msg_id, task_status, action_bridge_status)
            return False
        except Exception as e:
            logger.error(f"Error updating message status by index for session {session_hash}: {e}")
            return False

    def delete_last_interaction(self, session_hash: str):
        """Deletes the most recent user message and any subsequent messages in the session."""
        with sqlite3.connect(self.db_path) as conn:
            # Find the ID of the last user message
            cursor = conn.execute(
                "SELECT id FROM chat_messages WHERE session_hash = ? AND role = 'user' ORDER BY id DESC LIMIT 1",
                (session_hash,)
            )
            row = cursor.fetchone()
            if row:
                last_user_msg_id = row[0]
                # Delete the user message and any messages that came after it (e.g., partial AI messages)
                conn.execute(
                    "DELETE FROM chat_messages WHERE session_hash = ? AND id >= ?",
                    (session_hash, last_user_msg_id)
                )
                conn.commit()


    def get_unsummarized_messages(self, session_hash: str) -> list:
        """Returns all messages that haven't been summarized yet for a session."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            # Get the last summary's period_end to know where to start from
            cursor = conn.execute(
                "SELECT period_end FROM conversation_summaries WHERE session_hash = ? ORDER BY created_at DESC LIMIT 1",
                (session_hash,)
            )
            last_summary = cursor.fetchone()
            
            if last_summary and last_summary["period_end"]:
                cursor = conn.execute(
                    "SELECT role, content, created_at FROM chat_messages WHERE session_hash = ? AND created_at > ? ORDER BY id ASC",
                    (session_hash, last_summary["period_end"])
                )
            else:
                cursor = conn.execute(
                    "SELECT role, content, created_at FROM chat_messages WHERE session_hash = ? ORDER BY id ASC",
                    (session_hash,)
                )
            
            return [dict(row) for row in cursor.fetchall()]

    # --- Cooldown-Based Summarization Methods ---
    
    def get_stale_sessions(self, cooldown_minutes: int = 30) -> list:
        """
        Returns sessions that have been inactive for longer than the cooldown period
        and have unsummarized messages.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute('''
                SELECT cs.*, 
                    (SELECT COUNT(*) FROM chat_messages cm WHERE cm.session_hash = cs.session_hash) as total_messages
                FROM chat_sessions cs
                WHERE cs.last_message_at IS NOT NULL
                AND cs.last_message_at <= datetime('now', ? || ' minutes')
                AND (
                    cs.summarized = 0
                    OR cs.last_message_at > (
                        SELECT COALESCE(MAX(period_end), '1970-01-01') 
                        FROM conversation_summaries 
                        WHERE session_hash = cs.session_hash
                    )
                )
            ''', (f'-{cooldown_minutes}',))
            return [dict(row) for row in cursor.fetchall()]

    def save_conversation_summary(self, user_id: int, session_hash: str, summary: str, 
                                   message_count: int, period_start: str, period_end: str):
        """Saves or updates a conversation summary for a specific session, keeping exactly one row."""
        with sqlite3.connect(self.db_path) as conn:
            # Check if summary already exists for this session
            cursor = conn.execute(
                "SELECT id, message_count, period_start FROM conversation_summaries WHERE session_hash = ?",
                (session_hash,)
            )
            existing = cursor.fetchone()
            
            if existing:
                existing_id = existing[0]
                new_msg_count = existing[1] + message_count
                # Keep original period_start, update summary, message_count, and period_end
                conn.execute('''
                    UPDATE conversation_summaries 
                    SET summary = ?, message_count = ?, period_end = ?, created_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (summary, new_msg_count, period_end, existing_id))
            else:
                conn.execute('''
                    INSERT INTO conversation_summaries (user_id, session_hash, summary, message_count, period_start, period_end)
                    VALUES (?, ?, ?, ?, ?, ?)
                ''', (user_id, session_hash, summary, message_count, period_start, period_end))
                
            conn.execute(
                "UPDATE chat_sessions SET summarized = 1 WHERE session_hash = ?",
                (session_hash,)
            )
            conn.commit()


    def get_conversation_summaries(self, user_id: int, limit: int = 10) -> list:
        """Retrieves the most recent conversation summaries for a user."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM conversation_summaries WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_session_summaries(self, session_hash: str) -> list:
        """Retrieves all conversation summaries for a specific session ordered chronologically."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT summary, period_start, period_end FROM conversation_summaries WHERE session_hash = ? ORDER BY created_at ASC",
                (session_hash,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_chat_message_count(self, session_hash: str) -> int:
        """Returns the total number of chat messages in a specific session."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE session_hash = ?", (session_hash,))
            return cursor.fetchone()[0]

    def get_session_by_hash(self, session_hash: str) -> dict:
        """Retrieves a chat session record by session_hash."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM chat_sessions WHERE session_hash = ?", (session_hash,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def archive_old_messages(self, session_hash: str, keep_recent: int = 10):
        """
        Soft-archives older messages from a session (setting archived = 1), keeping only the most recent N active.
        Never permanently deletes rows, preserving context for analytics and history reconstruction.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                UPDATE chat_messages 
                SET archived = 1
                WHERE session_hash = ? 
                AND id NOT IN (
                    SELECT id FROM chat_messages 
                    WHERE session_hash = ? 
                    ORDER BY id DESC 
                    LIMIT ?
                )
            ''', (session_hash, session_hash, keep_recent))
            conn.commit()

    def delete_old_messages(self, session_hash: str, keep_recent: int = 10):
        """Backward compatible alias that calls archive_old_messages."""
        return self.archive_old_messages(session_hash, keep_recent)

    # --- Response Feedback Methods ---

    def save_feedback(self, user_id: int, session_hash: str, user_message: str, ai_response: str, rating: str):
        """Saves a thumbs up/down feedback rating for an AI response."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                INSERT INTO response_feedback (user_id, session_hash, user_message, ai_response, rating)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, session_hash, user_message, ai_response, rating))
            conn.commit()

    def get_recent_feedback(self, user_id: int, rating: str = None, limit: int = 10) -> list:
        """Retrieves recent feedback entries, optionally filtered by rating type."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            if rating:
                cursor = conn.execute(
                    "SELECT * FROM response_feedback WHERE user_id = ? AND rating = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, rating, limit)
                )
            else:
                cursor = conn.execute(
                    "SELECT * FROM response_feedback WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                    (user_id, limit)
                )
            return [dict(row) for row in cursor.fetchall()]

    def get_feedback_stats(self, user_id: int) -> dict:
        """Returns counts of thumbs up and thumbs down feedback for a user."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "SELECT rating, COUNT(*) as count FROM response_feedback WHERE user_id = ? GROUP BY rating",
                (user_id,)
            )
            stats = {"thumbs_up": 0, "thumbs_down": 0}
            for row in cursor.fetchall():
                if row[0] in stats:
                    stats[row[0]] = row[1]
            return stats

    # --- Individual Memory CRUD Methods ---

    def delete_memory(self, memory_id: int):
        """Deletes a single memory item by its ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM user_memories WHERE id = ?", (memory_id,))
            conn.commit()

    def update_memory(self, memory_id: int, content: str, confidence: float = None):
        """Updates the content (and optionally confidence) of a single memory item."""
        with sqlite3.connect(self.db_path) as conn:
            if confidence is not None:
                conn.execute(
                    "UPDATE user_memories SET content = ?, confidence = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (content, confidence, memory_id)
                )
            else:
                conn.execute(
                    "UPDATE user_memories SET content = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (content, memory_id)
                )
    def add_single_memory(self, user_id: int, memory_type: str, content: str, confidence: float = 1.0) -> int:
        """Adds a single memory item for a user and returns its ID."""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO user_memories (user_id, memory_type, content, confidence, created_at, updated_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                """,
                (user_id, memory_type, content, confidence)
            )
            conn.commit()
            return cursor.lastrowid

    # --- Cognitive Profiling, Reflections & Goals Methods ---

    def get_cognitive_profile(self, user_id: int) -> dict:
        """Retrieves or initializes the user's cognitive profile."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM user_cognitive_profile WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            else:
                # Initialize active profile
                conn.execute('''
                    INSERT OR IGNORE INTO user_cognitive_profile (user_id, mindset, capabilities, cognitive_style, coaching_strategy, probing_questions)
                    VALUES (?, '', '{"strengths": [], "emerging_skills": [], "friction_points": []}', '{"abstraction_level": 0.5, "problem_solving_style": "unclassified", "motivation_profile": "unclassified"}', '', '[]')
                ''', (user_id,))
                conn.commit()
                
                cursor = conn.execute("SELECT * FROM user_cognitive_profile WHERE user_id = ?", (user_id,))
                row = cursor.fetchone()
                return dict(row) if row else {}

    def update_cognitive_profile(
        self,
        user_id: int,
        mindset: Optional[str] = None,
        capabilities: Optional[str] = None,
        cognitive_style: Optional[str] = None,
        strategy: Optional[str] = None,
        probing_questions: Optional[str] = None,
        life_balance: Optional[str] = None
    ):
        """
        Updates the cognitive profile fields using a merge-first strategy (P12).
        Never clobbers existing rich data with empty/unclassified strings.
        Machine-derived fields always take precedence.
        """
        import json
        current = self.get_cognitive_profile(user_id) or {}
        
        # 1. Merge text fields
        final_mindset = mindset.strip() if mindset and mindset.strip() and mindset.strip() != "unclassified" else current.get("mindset", "")
        final_strategy = strategy.strip() if strategy and strategy.strip() and strategy.strip() != "unclassified" else current.get("coaching_strategy", "")
        
        # Probing questions
        final_probing = current.get("probing_questions", "[]")
        if probing_questions:
            try:
                pq_list = json.loads(probing_questions) if isinstance(probing_questions, str) else probing_questions
                if pq_list and isinstance(pq_list, list):
                    final_probing = json.dumps(pq_list)
            except Exception:
                pass
                
        # 2. Merge JSON fields
        # Capabilities
        current_caps = {}
        try:
            raw_c = current.get("capabilities", "{}")
            current_caps = json.loads(raw_c) if isinstance(raw_c, str) else raw_c or {}
        except Exception:
            pass
            
        new_caps = {}
        if capabilities:
            try:
                new_caps = json.loads(capabilities) if isinstance(capabilities, str) else capabilities or {}
            except Exception:
                pass
                
        merged_caps = {
            "strengths": new_caps.get("strengths") or current_caps.get("strengths") or [],
            "emerging_skills": new_caps.get("emerging_skills") or current_caps.get("emerging_skills") or [],
            "friction_points": current_caps.get("friction_points") or []
        }
        
        # Machine-derive friction points (P12)
        try:
            from app.accountability.profile_metrics import compute_friction_points
            derived_friction = compute_friction_points(user_id, db_path=self.db_path)
            if derived_friction:
                merged_caps["friction_points"] = derived_friction
        except Exception:
            pass

        # Cognitive Style
        current_style = {}
        try:
            raw_s = current.get("cognitive_style", "{}")
            current_style = json.loads(raw_s) if isinstance(raw_s, str) else raw_s or {}
        except Exception:
            pass
            
        new_style = {}
        if cognitive_style:
            try:
                new_style = json.loads(cognitive_style) if isinstance(cognitive_style, str) else cognitive_style or {}
            except Exception:
                pass
                
        merged_style = {
            "problem_solving_style": new_style.get("problem_solving_style") or current_style.get("problem_solving_style") or "practical",
            "motivation_profile": new_style.get("motivation_profile") or current_style.get("motivation_profile") or "goal-oriented"
        }
        
        # Life balance (derived if not provided or to overlay)
        final_life_balance = current.get("life_balance")
        try:
            from app.accountability.profile_metrics import compute_life_balance
            derived_balance = compute_life_balance(user_id, db_path=self.db_path)
            if derived_balance:
                final_life_balance = json.dumps(derived_balance)
            elif life_balance:
                final_life_balance = life_balance
        except Exception:
            if life_balance:
                final_life_balance = life_balance

        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                UPDATE user_cognitive_profile
                SET mindset = ?, capabilities = ?, cognitive_style = ?, coaching_strategy = ?,
                    probing_questions = ?, life_balance = ?, last_updated = CURRENT_TIMESTAMP
                WHERE user_id = ?
            ''', (
                final_mindset,
                json.dumps(merged_caps),
                json.dumps(merged_style),
                final_strategy,
                final_probing,
                final_life_balance,
                user_id
            ))
            conn.commit()

    def get_focus_profile(self, user_id: int) -> dict:
        """
        Retrieves the focus & cognitive profile merged with machine-derived metrics and sufficiency flags.
        """
        import json
        from app.accountability.profile_metrics import compute_life_balance, compute_friction_points, compute_consistency
        
        raw = self.get_cognitive_profile(user_id) or {}
        
        # Derive live metrics
        balance = compute_life_balance(user_id, db_path=self.db_path)
        friction = compute_friction_points(user_id, db_path=self.db_path)
        consistency = compute_consistency(user_id, db_path=self.db_path)
        
        caps = {}
        try:
            caps = json.loads(raw.get("capabilities", "{}")) if isinstance(raw.get("capabilities"), str) else raw.get("capabilities", {})
        except Exception:
            pass
        if friction:
            caps["friction_points"] = friction
            
        style = {}
        try:
            style = json.loads(raw.get("cognitive_style", "{}")) if isinstance(raw.get("cognitive_style"), str) else raw.get("cognitive_style", {})
        except Exception:
            pass

        probing = []
        try:
            probing = json.loads(raw.get("probing_questions", "[]")) if isinstance(raw.get("probing_questions"), str) else raw.get("probing_questions", [])
        except Exception:
            pass

        data_sufficiency = {
            "life_balance": "sufficient" if balance else "insufficient",
            "friction_points": "sufficient" if friction else "insufficient",
            "mindset": "sufficient" if raw.get("mindset") else "insufficient",
            "consistency": "sufficient" if consistency.get("compliance_30d_pct") is not None else "insufficient"
        }

        return {
            "user_id": user_id,
            "mindset": raw.get("mindset") or None,
            "coaching_strategy": raw.get("coaching_strategy") or None,
            "probing_questions": probing,
            "capabilities": caps,
            "cognitive_style": style,
            "life_balance": balance,
            "consistency": consistency,
            "data_sufficiency": data_sufficiency,
            "last_updated": raw.get("last_updated")
        }

    def add_mentor_reflection(self, user_id: int, session_hash: str, key_insights: str, mindset_analysis: str, coaching_playbook: str):
        """Saves a new background session reflection log."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute('''
                INSERT INTO mentor_reflections (user_id, session_hash, key_insights, mindset_analysis, coaching_playbook)
                VALUES (?, ?, ?, ?, ?)
            ''', (user_id, session_hash, key_insights, mindset_analysis, coaching_playbook))
            conn.commit()

    def get_mentor_reflections(self, user_id: int, limit: int = 20) -> list:
        """Retrieves past background session reflection logs in reverse chronological order."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM mentor_reflections WHERE user_id = ? ORDER BY created_at DESC LIMIT ?",
                (user_id, limit)
            )
            return [dict(row) for row in cursor.fetchall()]

    def get_user_goals(self, user_id: int) -> list:
        """Retrieves all goals for the user, ordered by creation time."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM user_goals WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_user_goal(self, user_id: int, title: str, category: str, due_date: str = "", progress: float = 0.0, checklist_json: str = "[]", timeline: str = "short-term") -> int:
        """Adds a new goal and returns its auto-incremented ID, checking for duplicates first."""
        with sqlite3.connect(self.db_path) as conn:
            # Check for existing goal with similar title
            cursor = conn.execute(
                "SELECT id FROM user_goals WHERE user_id = ? AND LOWER(TRIM(title)) = LOWER(TRIM(?))",
                (user_id, title)
            )
            existing = cursor.fetchone()
            if existing:
                return existing[0]
            
            if timeline == "long-term" and category == "General":
                category = "Long-Term Aspiration"

            cursor = conn.execute('''
                INSERT INTO user_goals (user_id, title, category, status, due_date, progress, checklist)
                VALUES (?, ?, ?, 'active', ?, ?, ?)
            ''', (user_id, title, category, due_date, progress, checklist_json))
            conn.commit()
            return cursor.lastrowid

    def update_user_goal(self, goal_id: int, title: str = None, status: str = None, progress: float = None, checklist_json: str = None, postpone_count: int = None, blockers: str = None):
        """Updates fields of a specific goal."""
        with sqlite3.connect(self.db_path) as conn:
            # Build dynamic update statement based on parameters passed
            updates = []
            params = []
            if title is not None:
                updates.append("title = ?")
                params.append(title)
            if status is not None:
                updates.append("status = ?")
                params.append(status)
            if progress is not None:
                updates.append("progress = ?")
                params.append(progress)
            if checklist_json is not None:
                updates.append("checklist = ?")
                params.append(checklist_json)
            if postpone_count is not None:
                updates.append("postpone_count = ?")
                params.append(postpone_count)
            if blockers is not None:
                updates.append("blockers = ?")
                params.append(blockers)
            
            if not updates:
                return
                
            updates.append("updated_at = CURRENT_TIMESTAMP")
            params.append(goal_id)
            
            query = f"UPDATE user_goals SET {', '.join(updates)} WHERE id = ?"
            conn.execute(query, tuple(params))
            conn.commit()

    def delete_user_goal(self, goal_id: int):
        """Deletes a goal from the user's list."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM user_goals WHERE id = ?", (goal_id,))
            conn.commit()

    # --- Life Plan CRUD ---
    def get_user_life_plan(self, user_id: int) -> dict:
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM user_life_plan WHERE user_id = ?", (user_id,))
            row = cursor.fetchone()
            if row:
                return dict(row)
            else:
                return {
                    "user_id": user_id,
                    "long_term_vision": "",
                    "medium_term_milestones": "[]",
                    "active_habits": "[]"
                }

    def update_user_life_plan(self, user_id: int, long_term_vision: str = None, medium_term_milestones: str = None, active_habits: str = None):
        with sqlite3.connect(self.db_path) as conn:
            # Upsert logic
            cursor = conn.execute("SELECT user_id FROM user_life_plan WHERE user_id = ?", (user_id,))
            if not cursor.fetchone():
                conn.execute(
                    "INSERT INTO user_life_plan (user_id, long_term_vision, medium_term_milestones, active_habits) VALUES (?, ?, ?, ?)",
                    (user_id, long_term_vision or "", medium_term_milestones or "[]", active_habits or "[]")
                )
            else:
                updates = []
                params = []
                if long_term_vision is not None:
                    updates.append("long_term_vision = ?")
                    params.append(long_term_vision)
                if medium_term_milestones is not None:
                    updates.append("medium_term_milestones = ?")
                    params.append(medium_term_milestones)
                if active_habits is not None:
                    updates.append("active_habits = ?")
                    params.append(active_habits)
                
                if updates:
                    updates.append("updated_at = CURRENT_TIMESTAMP")
                    params.append(user_id)
                    query = f"UPDATE user_life_plan SET {', '.join(updates)} WHERE user_id = ?"
                    conn.execute(query, tuple(params))
            conn.commit()

    # --- Custom User Routines / Features CRUD ---
    def get_user_routines(self, user_id: int) -> List[Dict[str, Any]]:
        """Retrieves all custom routines defined by the user."""
        routines = []
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM user_routines WHERE user_id = ? ORDER BY name ASC",
                    (user_id,)
                )
                for row in cursor:
                    routines.append(dict(row))
        except Exception as e:
            logger.error(f"Error retrieving routines for user {user_id}: {e}")
        return routines

    def get_user_routine(self, routine_id: int) -> Optional[Dict[str, Any]]:
        """Retrieves a single custom routine by ID."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute("SELECT * FROM user_routines WHERE id = ?", (routine_id,))
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Error retrieving routine {routine_id}: {e}")
            return None

    def add_user_routine(self, user_id: int, name: str, description: str, system_instruction: str, trigger_type: str = 'manual', schedule_time: str = None, session_behavior: str = 'new_session') -> int:
        """Creates a new custom user routine."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute('''
                    INSERT INTO user_routines (user_id, name, description, system_instruction, trigger_type, schedule_time, session_behavior, is_enabled)
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                ''', (user_id, name, description, system_instruction, trigger_type, schedule_time, session_behavior))
                conn.commit()
                return cursor.lastrowid
        except Exception as e:
            logger.error(f"Error adding routine for user {user_id}: {e}")
            return -1

    def update_user_routine(self, routine_id: int, name: str = None, description: str = None, system_instruction: str = None, trigger_type: str = None, schedule_time: str = None, session_behavior: str = None, is_enabled: int = None):
        """Updates fields of a custom routine."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                updates = []
                params = []
                if name is not None:
                    updates.append("name = ?")
                    params.append(name)
                if description is not None:
                    updates.append("description = ?")
                    params.append(description)
                if system_instruction is not None:
                    updates.append("system_instruction = ?")
                    params.append(system_instruction)
                if trigger_type is not None:
                    updates.append("trigger_type = ?")
                    params.append(trigger_type)
                if schedule_time is not None:
                    updates.append("schedule_time = ?")
                    params.append(schedule_time)
                if session_behavior is not None:
                    updates.append("session_behavior = ?")
                    params.append(session_behavior)
                if is_enabled is not None:
                    updates.append("is_enabled = ?")
                    params.append(is_enabled)
                
                if not updates:
                    return
                    
                updates.append("updated_at = CURRENT_TIMESTAMP")
                params.append(routine_id)
                
                query = f"UPDATE user_routines SET {', '.join(updates)} WHERE id = ?"
                conn.execute(query, tuple(params))
                conn.commit()
        except Exception as e:
            logger.error(f"Error updating routine {routine_id}: {e}")

    def delete_user_routine(self, routine_id: int):
        """Deletes a custom routine."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM user_routines WHERE id = ?", (routine_id,))
                conn.commit()
        except Exception as e:
            logger.error(f"Error deleting routine {routine_id}: {e}")

    def get_session_routine_id(self, session_hash: str) -> Optional[int]:
        """Gets the routine_id associated with a chat session."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute("SELECT routine_id FROM chat_sessions WHERE session_hash = ?", (session_hash,))
                row = cursor.fetchone()
                return row[0] if row else None
        except Exception as e:
            logger.error(f"Error fetching routine_id for session {session_hash}: {e}")
            return None

    def set_session_routine_id(self, session_hash: str, routine_id: Optional[int]):
        """Binds a session to a custom routine."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("UPDATE chat_sessions SET routine_id = ? WHERE session_hash = ?", (routine_id, session_hash))
                conn.commit()
        except Exception as e:
            logger.error(f"Error setting routine_id for session {session_hash}: {e}")

    def get_routine_session(self, user_id: int, routine_id: int) -> Optional[dict]:
        """Finds the most recent chat session linked to a routine."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM chat_sessions WHERE user_id = ? AND routine_id = ? ORDER BY updated_at DESC LIMIT 1",
                    (user_id, routine_id)
                )
                row = cursor.fetchone()
                return dict(row) if row else None
        except Exception as e:
            logger.error(f"Error fetching session for routine {routine_id}: {e}")
            return None

    # --- MENTOR AUTHORITY & DIRECTIVES METHODS ---

    def get_mentor_status(self, user_id: int) -> dict:
        """Returns the autonomous protocol, compliance score, and active directives for the user."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT autonomous_protocol, compliance_score FROM user_profiles WHERE user_id = ?",
                    (user_id,)
                )
                profile = cursor.fetchone()
                protocol = profile["autonomous_protocol"] if profile and profile["autonomous_protocol"] else "standard"
                score = profile["compliance_score"] if profile and profile["compliance_score"] is not None else 100.0

                directives_cursor = conn.execute(
                    "SELECT * FROM mentor_directives WHERE user_id = ? AND assigned_date = CURRENT_DATE ORDER BY created_at DESC",
                    (user_id,)
                )
                directives = [dict(r) for r in directives_cursor.fetchall()]

                return {
                    "user_id": user_id,
                    "protocol": protocol,
                    "compliance_score": round(score, 1),
                    "directives": directives
                }
        except Exception as e:
            logger.error(f"Error fetching mentor status for user {user_id}: {e}")
            return {"user_id": user_id, "protocol": "standard", "compliance_score": 100.0, "directives": []}

    def set_mentor_protocol(self, user_id: int, protocol: str):
        """Sets the autonomous protocol (enforcement, standard, recovery) for a user."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "UPDATE user_profiles SET autonomous_protocol = ? WHERE user_id = ?",
                    (protocol, user_id)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error updating mentor protocol for user {user_id}: {e}")

    def create_mentor_directive(self, user_id: int, directive: str, assigned_date: str = None) -> Optional[dict]:
        """Creates a new directive assigned by the Mentor."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                if assigned_date:
                    cursor.execute(
                        "INSERT INTO mentor_directives (user_id, directive, status, assigned_date) VALUES (?, ?, 'assigned', ?)",
                        (user_id, directive, assigned_date)
                    )
                else:
                    cursor.execute(
                        "INSERT INTO mentor_directives (user_id, directive, status) VALUES (?, ?, 'assigned')",
                        (user_id, directive)
                    )
                conn.commit()
                directive_id = cursor.lastrowid
                return {
                    "id": directive_id,
                    "user_id": user_id,
                    "directive": directive,
                    "status": "assigned",
                    "assigned_date": assigned_date or datetime.now().strftime("%Y-%m-%d")
                }
        except Exception as e:
            logger.error(f"Error creating mentor directive for user {user_id}: {e}")
            return None

    def update_directive_status(self, directive_id: int, status: str, verification_notes: str = ""):
        """Updates status of a directive (assigned, verified, failed) and recalculates compliance."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "UPDATE mentor_directives SET status = ?, verification_notes = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (status, verification_notes, directive_id)
                )
                conn.commit()
                
                # Fetch user_id to update compliance score
                cursor = conn.execute("SELECT user_id FROM mentor_directives WHERE id = ?", (directive_id,))
                row = cursor.fetchone()
                if row:
                    self.recalculate_user_compliance(row[0])
        except Exception as e:
            logger.error(f"Error updating directive {directive_id}: {e}")

    def recalculate_user_compliance(self, user_id: int):
        """Calculates current compliance score based on recent directives and updates user profile."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "SELECT status FROM mentor_directives WHERE user_id = ? ORDER BY id DESC LIMIT 20",
                    (user_id,)
                )
                rows = cursor.fetchall()
                if not rows:
                    return
                
                total = len(rows)
                verified = sum(1 for r in rows if r[0] == 'verified')
                failed = sum(1 for r in rows if r[0] == 'failed')
                
                # Score formula: verified / (total - pending/assigned if recent)
                evaluated = verified + failed
                if evaluated == 0:
                    score = 100.0
                else:
                    score = (verified / evaluated) * 100.0

                conn.execute(
                    "UPDATE user_profiles SET compliance_score = ? WHERE user_id = ?",
                    (score, user_id)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error recalculating compliance for user {user_id}: {e}")

    # --- LIFE AUDIT METHODS ---

    def get_life_audit(self, user_id: int) -> Optional[dict]:
        """Returns completed life audit record or None."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute("SELECT * FROM user_life_audit WHERE user_id = ?", (user_id,))
                row = cursor.fetchone()
                if not row:
                    return None
                data = dict(row)
                import json
                try:
                    data["primary_distractions"] = json.loads(data["primary_distractions"])
                except Exception:
                    pass
                try:
                    data["core_goals"] = json.loads(data["core_goals"])
                except Exception:
                    pass
                return data
        except Exception as e:
            logger.error(f"Error fetching life audit for user {user_id}: {e}")
            return None

    def save_life_audit(self, user_id: int, audit_data: dict) -> dict:
        """Saves life audit record and seeds memories, cognitive profile, and goals."""
        try:
            import json
            bedtime = audit_data.get("sleep_bedtime", "00:00")
            waketime = audit_data.get("sleep_waketime", "08:00")
            distractions = audit_data.get("primary_distractions", [])
            hours_lost = float(audit_data.get("hours_lost_daily", 0.0))
            core_goals = audit_data.get("core_goals", [])
            friction_pattern = audit_data.get("friction_pattern", "")
            authority_accepted = 1 if audit_data.get("authority_accepted", True) else 0

            distractions_json = json.dumps(distractions) if isinstance(distractions, list) else str(distractions)
            goals_json = json.dumps(core_goals) if isinstance(core_goals, list) else str(core_goals)

            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO user_life_audit 
                    (user_id, sleep_bedtime, sleep_waketime, primary_distractions, hours_lost_daily, core_goals, friction_pattern, authority_accepted, completed_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                    sleep_bedtime=excluded.sleep_bedtime,
                    sleep_waketime=excluded.sleep_waketime,
                    primary_distractions=excluded.primary_distractions,
                    hours_lost_daily=excluded.hours_lost_daily,
                    core_goals=excluded.core_goals,
                    friction_pattern=excluded.friction_pattern,
                    authority_accepted=excluded.authority_accepted,
                    completed_at=CURRENT_TIMESTAMP
                    """,
                    (user_id, bedtime, waketime, distractions_json, hours_lost, goals_json, friction_pattern, authority_accepted)
                )
                
                # Seed Stable Memories directly
                distractions_str = ", ".join(distractions) if isinstance(distractions, list) else str(distractions)
                memories_to_add = [
                    f"Life Audit Sleep Rhythm: Bedtime ~{bedtime}, Wake time ~{waketime}.",
                    f"Life Audit Distractions: {distractions_str} (~{hours_lost}h/day lost).",
                    f"Life Audit Primary Barrier: {friction_pattern}."
                ]
                for mem in memories_to_add:
                    conn.execute(
                        "INSERT INTO user_memories (user_id, memory_type, content, confidence, created_at, updated_at) VALUES (?, 'stable', ?, 1.0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                        (user_id, mem)
                    )

                # Seed Goals directly
                if isinstance(core_goals, list):
                    for g_title in core_goals:
                        if g_title.strip():
                            conn.execute(
                                "INSERT INTO user_goals (user_id, title, category, status) VALUES (?, ?, 'Personal', 'active')",
                                (user_id, g_title.strip())
                            )
                
                conn.commit()

            # Seed Cognitive Profile
            cog_profile = self.get_cognitive_profile(user_id) or {}
            mindset = f"Working to break {friction_pattern} and reclaim daily focus."
            caps_raw = cog_profile.get("capabilities", "{}")
            style_raw = cog_profile.get("cognitive_style", "{}")
            strategy_raw = cog_profile.get("coaching_strategy", "")
            probing_raw = cog_profile.get("probing_questions", "[]")

            try:
                caps_dict = json.loads(caps_raw) if isinstance(caps_raw, str) else caps_raw
            except Exception:
                caps_dict = {"strengths": [], "emerging_skills": [], "friction_points": []}

            frictions = caps_dict.get("friction_points", [])
            if friction_pattern and friction_pattern not in frictions:
                frictions.append(friction_pattern)
            caps_dict["friction_points"] = frictions

            self.update_cognitive_profile(
                user_id,
                mindset=mindset,
                capabilities=json.dumps(caps_dict),
                cognitive_style=style_raw if isinstance(style_raw, str) else json.dumps(style_raw),
                strategy=strategy_raw,
                probing_questions=probing_raw if isinstance(probing_raw, str) else json.dumps(probing_raw)
            )

            # Seed First Mentor Directive
            first_directive = f"Execute first non-negotiable step toward core goal: {core_goals[0]}" if isinstance(core_goals, list) and len(core_goals) > 0 else "Set bedtime alarm for baseline sleep schedule"
            self.create_mentor_directive(user_id, first_directive)

            return self.get_life_audit(user_id)
        except Exception as e:
            logger.error(f"Error saving life audit for user {user_id}: {e}")
            raise e

    def reset_life_audit(self, user_id: int):
        """Resets life audit data for user."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM user_life_audit WHERE user_id = ?", (user_id,))
                conn.commit()
        except Exception as e:
            logger.error(f"Error resetting life audit for user {user_id}: {e}")

    # --- PROACTIVE INTERVENTION METHODS ---

    def has_intervention_fired_today(self, user_id: int, intervention_type: str) -> bool:
        """Checks if a proactive intervention of a specific type has fired today for a user (IST date)."""
        try:
            from app.utils.tz import today_ist
            today_str = today_ist().isoformat()
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.execute(
                    "SELECT COUNT(*) FROM proactive_interventions WHERE user_id = ? AND intervention_type = ? AND (triggered_date = ? OR triggered_date = CURRENT_DATE)",
                    (user_id, intervention_type, today_str)
                )
                return cursor.fetchone()[0] > 0
        except Exception as e:
            logger.error(f"Error checking proactive intervention status: {e}")
            return False

    def log_proactive_intervention(self, user_id: int, intervention_type: str, message: str):
        """Logs a proactive intervention event with IST date."""
        try:
            from app.utils.tz import today_ist
            today_str = today_ist().isoformat()
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "INSERT INTO proactive_interventions (user_id, intervention_type, message, triggered_date, created_at) VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)",
                    (user_id, intervention_type, message, today_str)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error logging proactive intervention: {e}")

    # --- DAILY BRIEFING METHODS ---

    def save_daily_briefing(self, user_id: int, briefing_date: str, progress_summary: str,
                            direction_note: str, suggested_actions_json: str, message: str):
        """Saves (or replaces) the daily progress briefing for a given date."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT INTO daily_briefings
                    (user_id, briefing_date, progress_summary, direction_note, suggested_actions, message, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id, briefing_date) DO UPDATE SET
                    progress_summary=excluded.progress_summary,
                    direction_note=excluded.direction_note,
                    suggested_actions=excluded.suggested_actions,
                    message=excluded.message,
                    created_at=CURRENT_TIMESTAMP
                    """,
                    (user_id, briefing_date, progress_summary, direction_note, suggested_actions_json, message)
                )
                conn.commit()
        except Exception as e:
            logger.error(f"Error saving daily briefing for user {user_id}: {e}")

    def get_daily_briefing_for_date(self, user_id: int, briefing_date: str) -> Optional[dict]:
        """Returns the daily briefing for a specific date, with suggested_actions parsed."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM daily_briefings WHERE user_id = ? AND briefing_date = ?",
                    (user_id, briefing_date)
                )
                row = cursor.fetchone()
                if not row:
                    return None
                data = dict(row)
                import json
                try:
                    data["suggested_actions"] = json.loads(data.get("suggested_actions") or "[]")
                except Exception:
                    data["suggested_actions"] = []
                return data
        except Exception as e:
            logger.error(f"Error fetching daily briefing for user {user_id}: {e}")
            return None




