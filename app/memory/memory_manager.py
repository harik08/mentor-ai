import os
import json
import math
import time
import sqlite3
from contextlib import closing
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
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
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
            self._safe_add_column(conn, 'user_memories', 'source_kind', "TEXT DEFAULT 'legacy'" )
            self._safe_add_column(conn, 'user_memories', 'source_session_hash', 'TEXT')
            self._safe_add_column(conn, 'user_memories', 'source_message_ids', "TEXT DEFAULT '[]'")
            conn.execute('''
                CREATE TABLE IF NOT EXISTS memory_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    memories TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
            self._safe_add_column(conn, "chat_messages", "turn_id", "TEXT DEFAULT NULL")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chat_messages_turn ON chat_messages(turn_id)")
            conn.execute('''
                CREATE TABLE IF NOT EXISTS chat_turns (
                    turn_id TEXT PRIMARY KEY,
                    session_hash TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active', 'planned', 'completed', 'undone'))
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS vector_index_jobs (
                    turn_id TEXT PRIMARY KEY,
                    session_hash TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    next_attempt_at REAL DEFAULT 0
                )
            ''')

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
            self._safe_add_column(conn, "conversation_summaries", "last_message_id", "INTEGER")
            conn.execute('''CREATE TABLE IF NOT EXISTS derived_memory_jobs(
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, session_hash TEXT NOT NULL,
                last_message_id INTEGER NOT NULL, source_messages TEXT NOT NULL,
                memory_done INTEGER DEFAULT 0, reflection_done INTEGER DEFAULT 0,
                attempts INTEGER DEFAULT 0,next_attempt_at REAL DEFAULT 0,UNIQUE(session_hash,last_message_id))''')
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
            self._safe_add_column(conn, 'mentor_reflections', 'source_message_id', 'INTEGER')
            conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_reflection_source ON mentor_reflections(user_id,session_hash,source_message_id)')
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
            self._safe_add_column(conn, 'commitments', 'action_key', 'TEXT')
            conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS idx_commitment_action_key ON commitments(user_id, action_key)')
            self._safe_add_column(conn, 'scheduled_tasks', 'reminder_message_id', 'INTEGER')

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

            # Leveling system (docs/GAME_DESIGN.md)
            conn.execute('''
                CREATE TABLE IF NOT EXISTS game_profile (
                    user_id           INTEGER PRIMARY KEY,
                    awakened_on       TEXT NOT NULL,
                    last_seen_level   INTEGER DEFAULT 1,
                    peak_level        INTEGER DEFAULT 1,
                    mentor_game_voice INTEGER DEFAULT 1,
                    created_at        TEXT
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS game_ledger (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id     INTEGER NOT NULL,
                    game_day    TEXT NOT NULL,
                    dedupe_key  TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_id   INTEGER,
                    stat        TEXT,
                    xp_delta    INTEGER NOT NULL DEFAULT 0,
                    hp_delta    INTEGER NOT NULL DEFAULT 0,
                    reason      TEXT DEFAULT '',
                    meta_json   TEXT DEFAULT '{}',
                    created_at  TEXT,
                    UNIQUE(user_id, dedupe_key)
                )
            ''')
            conn.execute('CREATE INDEX IF NOT EXISTS idx_game_ledger_day ON game_ledger(user_id, game_day)')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS game_breakdowns (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id    INTEGER NOT NULL,
                    game_day   TEXT NOT NULL,
                    source     TEXT NOT NULL DEFAULT 'user',
                    intensity  INTEGER NOT NULL DEFAULT 2,
                    note       TEXT DEFAULT '',
                    status     TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS game_titles (
                    user_id   INTEGER NOT NULL,
                    title_key TEXT NOT NULL,
                    earned_at TEXT,
                    acked     INTEGER DEFAULT 0,
                    PRIMARY KEY (user_id, title_key)
                )
            ''')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS game_side_quests (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id       INTEGER NOT NULL,
                    game_day      TEXT NOT NULL,
                    title         TEXT NOT NULL,
                    stat          TEXT NOT NULL DEFAULT 'wil',
                    status        TEXT NOT NULL DEFAULT 'pending',
                    confirmed_day TEXT,
                    created_at    TEXT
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
                    max_per_day       INTEGER DEFAULT 1,
                    checkin_deadline  TEXT DEFAULT '23:59',
                    push_enabled      INTEGER DEFAULT 1,
                    updated_at        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            self._safe_add_column(conn, "user_notification_prefs", "proactive_paused", "INTEGER DEFAULT 0")
            conn.execute('''
                CREATE TABLE IF NOT EXISTS push_deliveries (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    tag TEXT NOT NULL,
                    proactive INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    delivery_day TEXT NOT NULL,
                    devices_reached INTEGER DEFAULT 0
                )
            ''')
            conn.execute("CREATE INDEX IF NOT EXISTS idx_push_deliveries_user ON push_deliveries(user_id, created_at)")

            # Safe additive columns
            self._safe_add_column(conn, "user_goals", "postpone_count", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "user_goals", "blockers", "TEXT DEFAULT ''")
            self._safe_add_column(conn, "user_goals", "progress_pct", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "user_goals", "last_activity_at", "TIMESTAMP")
            self._safe_add_column(conn, "user_goals", "archived", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "user_goals", "why", "TEXT DEFAULT ''")
            self._safe_add_column(conn, "user_goals", "source", "TEXT DEFAULT 'user'")
            self._safe_add_column(conn, "user_goals", "paused_at", "TIMESTAMP")
            self._safe_add_column(conn, "commitments", "paused_by_goal", "INTEGER DEFAULT 0")

            self._safe_add_column(conn, "scheduled_tasks", "postpone_count", "INTEGER DEFAULT 0")
            self._safe_add_column(conn, "scheduled_tasks", "blockers", "TEXT DEFAULT ''")
            self._safe_add_column(conn, "scheduled_tasks", "status", "TEXT DEFAULT 'pending'")
            self._safe_add_column(conn, "scheduled_tasks", "notified_at", "TIMESTAMP")
            self._safe_add_column(conn, "scheduled_tasks", "migrated_commitment_id", "INTEGER DEFAULT NULL")
            self._safe_add_column(conn, "scheduled_tasks", "action_key", "TEXT DEFAULT NULL")
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_task_action_key ON scheduled_tasks(user_id, action_key)")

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

    def get_user_memories(self, user_id: int, conn=None) -> Dict[str, List[Dict[str, Any]]]:
        """Retrieves all memories for a user grouped by type."""
        memories = {"stable": [], "dynamic": [], "pattern": []}
        try:
            if conn is None:
                with closing(sqlite3.connect(self.db_path)) as read_conn:
                    return self.get_user_memories(user_id, read_conn)
            else:
                conn.row_factory = sqlite3.Row
                cursor = conn.execute(
                    "SELECT * FROM user_memories WHERE user_id = ? ORDER BY id", (user_id,)
                )
                for row in cursor:
                    m_type = row["memory_type"]
                    if m_type in memories:
                        memories[m_type].append({
                            "id": row["id"],
                            "content": row["content"],
                            "confidence": row["confidence"],
                            "created_at": row["created_at"],
                            "updated_at": row["updated_at"],
                            "source_kind": row['source_kind'], "source_session_hash": row['source_session_hash'],
                            "source_message_ids": json.loads(row['source_message_ids'] or '[]')
                        })
        except Exception as e:
            logger.error(f"Error retrieving memories for user {user_id}: {e}")
            raise
        return memories

    def save_memories(self, user_id: int, parsed_memories: Dict[str, List[Dict[str, Any]]],
                      expected_memories=None, source_messages=None, session_hash=None,
                      meta_prompt=None, expected_meta=None) -> bool:
        """Validate before writing; reject stale work and keep a recoverable prior snapshot."""
        categories = {"stable", "dynamic", "pattern"}
        if not isinstance(parsed_memories, dict) or set(parsed_memories) != categories:
            raise ValueError("Memory update must contain all three categories")
        cleaned = {}
        for category, items in parsed_memories.items():
            if not isinstance(items, list):
                raise ValueError("Memory categories must be lists")
            cleaned[category] = []
            for item in items:
                if not isinstance(item, dict) or not isinstance(item.get("content"), str) or not item["content"].strip():
                    raise ValueError("Memory content must be a nonempty string")
                confidence = item.get("confidence")
                if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
                    raise ValueError("Memory confidence must be between zero and one")
                content = item["content"].strip()
                if any(m["content"] == content for m in cleaned[category]):
                    raise ValueError("Duplicate memory content")
                cleaned[category].append({"content": content, "confidence": confidence})
        if meta_prompt is not None and not isinstance(meta_prompt, str):
            raise ValueError("Style notes must be a string")
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            current = self.get_user_memories(user_id, conn)
            if expected_memories is not None and current != expected_memories:
                return False
            if source_messages is not None and not self._messages_match(conn, session_hash, source_messages):
                return False
            if any(current.values()) and not any(cleaned.values()):
                raise ValueError("Automatic updates cannot clear every memory")
            before = {k: [{"content": m["content"], "confidence": m["confidence"]} for m in v] for k, v in current.items()}
            if before != cleaned:
                conn.execute("INSERT INTO memory_snapshots (user_id, memories) VALUES (?, ?)", (user_id, json.dumps(current)))
                for category, items in cleaned.items():
                    old_by_content = {m["content"]: m for m in current[category]}
                    for item in items:
                        old = old_by_content.pop(item["content"], None)
                        if old:
                            if old["confidence"] != item["confidence"]:
                                conn.execute("UPDATE user_memories SET confidence = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (item["confidence"], old["id"]))
                        else:
                            user_ids = [m['id'] for m in source_messages or [] if m['role'] == 'user']
                            conn.execute("INSERT INTO user_memories (user_id,memory_type,content,confidence,source_kind,source_session_hash,source_message_ids) VALUES (?,?,?,?,?,?,?)",
                                         (user_id,category,item['content'],item['confidence'],'derived' if source_messages else 'legacy',session_hash,json.dumps(user_ids)))
                    for old in old_by_content.values():
                        conn.execute("DELETE FROM user_memories WHERE id = ?", (old["id"],))
            if meta_prompt is not None:
                conn.execute("UPDATE user_profiles SET meta_prompt = ? WHERE user_id = ? AND meta_prompt = ?", (meta_prompt, user_id, expected_meta))
            return True

    @staticmethod
    def memory_version(memories):
        import hashlib
        return hashlib.sha256(json.dumps(memories, sort_keys=True).encode()).hexdigest()

    def get_memory_snapshots(self, user_id):
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute('SELECT id,created_at,memories FROM memory_snapshots WHERE user_id=? ORDER BY id DESC LIMIT 20', (user_id,)).fetchall()
        current = self.get_user_memories(user_id)
        return {'version': self.memory_version(current), 'snapshots': [dict(id=row[0],created_at=row[1],memories=json.loads(row[2])) for row in rows]}

    def restore_memory_snapshot(self, user_id, snapshot_id, version):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            current = self.get_user_memories(user_id, conn)
            if self.memory_version(current) != version:
                raise ValueError('Memories changed. Refresh the preview before restoring.')
            row = conn.execute('SELECT memories FROM memory_snapshots WHERE id=? AND user_id=?', (snapshot_id,user_id)).fetchone()
            if not row:
                raise LookupError('Memory snapshot not found.')
            previous = json.loads(row[0])
            conn.execute('INSERT INTO memory_snapshots(user_id,memories) VALUES (?,?)', (user_id,json.dumps(current)))
            conn.execute('DELETE FROM user_memories WHERE user_id=?', (user_id,))
            for category, items in previous.items():
                for item in items:
                    conn.execute('''INSERT INTO user_memories(user_id,memory_type,content,confidence,created_at,updated_at,source_kind,source_session_hash,source_message_ids)
                        VALUES (?,?,?,?,?,CURRENT_TIMESTAMP,?,?,?)''',
                        (user_id,category,item['content'],item['confidence'],item['created_at'],item.get('source_kind','legacy'),item.get('source_session_hash'),json.dumps(item.get('source_message_ids',[]))))
        return True

    @staticmethod
    def _messages_match(conn, session_hash, messages) -> bool:
        """Stopped/deleted or edited source messages invalidate background results."""
        for message in messages:
            row = conn.execute("SELECT role, content, created_at FROM chat_messages WHERE session_hash = ? AND id = ?", (session_hash, message["id"])).fetchone()
            if row is None or tuple(row) != (message["role"], message["content"], message["created_at"]):
                return False
        return True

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
                    "SELECT user_id, quiet_start, quiet_end, max_per_day, checkin_deadline, push_enabled, proactive_paused FROM user_notification_prefs WHERE user_id = ?",
                    (user_id,)
                )
                row = cursor.fetchone()
                if row:
                    return {
                        "user_id": row["user_id"],
                        "quiet_start": row["quiet_start"] or "22:00",
                        "quiet_end": row["quiet_end"] or "08:00",
                        "max_per_day": min(1, max(0, row["max_per_day"])) if row["max_per_day"] is not None else 1,
                        "checkin_deadline": row["checkin_deadline"] or "23:59",
                        "push_enabled": bool(row["push_enabled"]),
                        "proactive_paused": bool(row["proactive_paused"]),
                    }
        except Exception as e:
            logger.error(f"Error fetching notification prefs for user {user_id}: {e}")
            raise

        return {
            "user_id": user_id,
            "quiet_start": "22:00",
            "quiet_end": "08:00",
            "max_per_day": 1,
            "checkin_deadline": "23:59",
            "push_enabled": True,
            "proactive_paused": False,
        }

    def set_user_notification_prefs(self, user_id: int, prefs: Dict[str, Any]) -> None:
        """Upserts user notification preferences."""
        prefs = {**self.get_user_notification_prefs(user_id), **prefs}
        for field in ("quiet_start", "quiet_end", "checkin_deadline"):
            value = prefs[field]
            if not isinstance(value, str) or len(value) != 5 or value[2] != ":":
                raise ValueError("Time must use HH:MM")
            datetime.strptime(value, "%H:%M")
        if type(prefs["max_per_day"]) is not int or not 0 <= prefs["max_per_day"] <= 1:
            raise ValueError("Proactive notifications must be zero or one per day")
        try:
            with closing(sqlite3.connect(self.db_path)) as conn, conn:
                conn.execute("""
                    INSERT INTO user_notification_prefs (user_id, quiet_start, quiet_end, max_per_day, checkin_deadline, push_enabled, proactive_paused, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(user_id) DO UPDATE SET
                        quiet_start = excluded.quiet_start,
                        quiet_end = excluded.quiet_end,
                        max_per_day = excluded.max_per_day,
                        checkin_deadline = excluded.checkin_deadline,
                        push_enabled = excluded.push_enabled,
                        proactive_paused = excluded.proactive_paused,
                        updated_at = CURRENT_TIMESTAMP
                """, (
                    user_id,
                    prefs.get("quiet_start", "22:00"),
                    prefs.get("quiet_end", "08:00"),
                    prefs["max_per_day"],
                    prefs.get("checkin_deadline", "23:59"),
                    1 if prefs.get("push_enabled", True) else 0,
                    1 if prefs.get("proactive_paused", False) else 0,
                ))
                conn.commit()
        except Exception as e:
            logger.error(f"Error updating notification prefs for user {user_id}: {e}")
            raise
            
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
            conn.execute("DELETE FROM vector_index_jobs WHERE session_hash = ?", (session_hash,))
            conn.execute("DELETE FROM chat_turns WHERE session_hash = ?", (session_hash,))
            conn.execute("DELETE FROM derived_memory_jobs WHERE session_hash = ?", (session_hash,))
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

    def start_chat_turn(self, session_hash: str, turn_id: str, resume: bool = False, retry_message: Optional[str] = None) -> bool:
        """A persisted undo marker wins even if Stop arrives before the send request."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT session_hash, status FROM chat_turns WHERE turn_id = ?", (turn_id,)).fetchone()
            if row:
                if retry_message is not None and row == (session_hash, "active"):
                    messages = conn.execute("SELECT role, content FROM chat_messages WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id)).fetchall()
                    return all(role == 'user' and content == retry_message for role, content in messages)
                if resume and row == (session_hash, "planned"):
                    conn.execute("UPDATE chat_turns SET status = 'active' WHERE turn_id = ?", (turn_id,))
                    return True
                return False
            conn.execute("INSERT INTO chat_turns VALUES (?, ?, 'active')", (turn_id, session_hash))
            return True

    def get_chat_turn_status(self, session_hash: str, turn_id: str) -> Optional[str]:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            row = conn.execute("SELECT status FROM chat_turns WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id)).fetchone()
            return row[0] if row else None

    def finish_chat_turn(self, session_hash: str, turn_id: str, planned: bool = False) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            result = conn.execute(
                "UPDATE chat_turns SET status = ? WHERE session_hash = ? AND turn_id = ? AND status = 'active'",
                ("planned" if planned else "completed", session_hash, turn_id)
            )
            return result.rowcount == 1

    def complete_chat_turn(self, session_hash: str, turn_id: str, user_id: int, reply: str,
                           task_proposal=None, task_status=None, action_bridge=None) -> bool:
        """Save the reply, completed status, and derived-index work in one transaction."""
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("A completed reply must contain text")
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            status = conn.execute("SELECT status FROM chat_turns WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id)).fetchone()
            if status != ("active",):
                return False
            conn.execute("INSERT INTO chat_messages (session_hash, role, content, task_proposal, task_status, action_bridge, turn_id) VALUES (?, 'ai', ?, ?, ?, ?, ?)", (session_hash, reply, task_proposal, task_status, action_bridge, turn_id))
            conn.execute("UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP, last_message_at = CURRENT_TIMESTAMP WHERE session_hash = ?", (session_hash,))
            conn.execute("UPDATE chat_turns SET status = 'completed' WHERE turn_id = ?", (turn_id,))
            conn.execute("INSERT INTO vector_index_jobs (turn_id, session_hash, user_id) VALUES (?, ?, ?)", (turn_id, session_hash, user_id))
            return True

    def get_pending_vector_jobs(self, limit: int = 5) -> list:
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute("SELECT j.*, u.content AS user_message, a.content AS ai_message, u.id AS user_message_id, a.id AS ai_message_id, a.created_at FROM vector_index_jobs j JOIN chat_turns t ON j.turn_id = t.turn_id JOIN chat_messages u ON u.turn_id = j.turn_id AND u.role = 'user' JOIN chat_messages a ON a.turn_id = j.turn_id AND a.role = 'ai' WHERE t.status = 'completed' AND j.next_attempt_at <= ? ORDER BY a.id LIMIT ?", (time.time(), limit)).fetchall()
            return [dict(row) for row in rows]

    def finish_vector_job(self, turn_id: str, success: bool):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            if success:
                conn.execute("DELETE FROM vector_index_jobs WHERE turn_id = ?", (turn_id,))
            else:
                row = conn.execute("SELECT attempts FROM vector_index_jobs WHERE turn_id = ?", (turn_id,)).fetchone()
                if row:
                    conn.execute("UPDATE vector_index_jobs SET attempts = attempts + 1, next_attempt_at = ? WHERE turn_id = ?", (time.time() + min(3600, 30 * 2 ** min(row[0], 7)), turn_id))

    def undo_chat_turn(self, session_hash: str, turn_id: str):
        """Delete only this turn atomically, retaining a marker that blocks late writes."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT session_hash FROM chat_turns WHERE turn_id = ?", (turn_id,)).fetchone()
            if row and row[0] != session_hash:
                raise ValueError("Turn does not belong to this session")
            affected = conn.execute("SELECT MIN(id), MIN(created_at) FROM chat_messages WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id)).fetchone()
            if affected[0] is not None:
                derived = conn.execute("""SELECT DISTINCT um.user_id FROM user_memories um,json_each(um.source_message_ids) src
                    WHERE um.source_kind='derived' AND um.source_session_hash=? AND src.value IN
                    (SELECT id FROM chat_messages WHERE session_hash=? AND turn_id=?)""", (session_hash,session_hash,turn_id)).fetchall()
                for owner in derived:
                    self._snapshot_memories(conn,owner[0])
                conn.execute("""DELETE FROM user_memories WHERE source_kind='derived' AND source_session_hash=? AND EXISTS
                    (SELECT 1 FROM json_each(user_memories.source_message_ids) src WHERE src.value IN
                    (SELECT id FROM chat_messages WHERE session_hash=? AND turn_id=?))""", (session_hash,session_hash,turn_id))
                conn.execute('DELETE FROM derived_memory_jobs WHERE session_hash=? AND last_message_id>=?', (session_hash,affected[0]))
                # Invalidate later reflections conservatively; their summarized range can include this turn.
                reflections = conn.execute('SELECT user_id,coaching_playbook FROM mentor_reflections WHERE session_hash=? AND source_message_id>=?', (session_hash,affected[0])).fetchall()
                for owner, playbook in reflections:
                    conn.execute("UPDATE user_cognitive_profile SET coaching_strategy='',probing_questions='[]' WHERE user_id=? AND coaching_strategy=?", (owner,playbook))
                conn.execute('DELETE FROM mentor_reflections WHERE session_hash=? AND source_message_id>=?', (session_hash,affected[0]))
                removed = conn.execute("DELETE FROM conversation_summaries WHERE session_hash = ? AND ((last_message_id IS NOT NULL AND last_message_id >= ?) OR (last_message_id IS NULL AND period_end >= ?))", (session_hash, affected[0], affected[1]))
                if removed.rowcount:
                    # A late Stop must not leave its text inside the consolidated summary.
                    conn.execute("UPDATE chat_messages SET archived = 0 WHERE session_hash = ?", (session_hash,))
                    conn.execute("UPDATE chat_sessions SET summarized = 0 WHERE session_hash = ?", (session_hash,))
            conn.execute("INSERT INTO chat_turns VALUES (?, ?, 'undone') ON CONFLICT(turn_id) DO UPDATE SET status = 'undone'", (turn_id, session_hash))
            conn.execute("DELETE FROM vector_index_jobs WHERE turn_id = ?", (turn_id,))
            conn.execute("DELETE FROM chat_messages WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id))
            conn.execute(
                "UPDATE chat_sessions SET last_message_at = (SELECT MAX(created_at) FROM chat_messages WHERE session_hash = ?) WHERE session_hash = ?",
                (session_hash, session_hash)
            )
    
    def add_chat_message(self, session_hash: str, role: str, content: str, 
                         task_proposal: Optional[str] = None, 
                         task_status: Optional[str] = None, 
                         action_bridge: Optional[str] = None,
                         message_kind: str = "chat",
                         proactive_type: str = "", turn_id: Optional[str] = None) -> int:
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            if turn_id:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT status FROM chat_turns WHERE session_hash = ? AND turn_id = ?", (session_hash, turn_id)).fetchone()
                if row != ("active",):
                    raise ValueError("Turn is no longer active")
                if role == 'user':
                    existing = conn.execute("SELECT id, content FROM chat_messages WHERE turn_id = ? AND role = 'user'", (turn_id,)).fetchone()
                    if existing:
                        if existing[1] != content:
                            raise ValueError("This turn already has a different user message")
                        return existing[0]
            cursor = conn.execute(
                "INSERT INTO chat_messages (session_hash, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type, turn_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_hash, role, content, task_proposal, task_status, action_bridge, message_kind, proactive_type, turn_id)
            )
            conn.execute(
                "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP, last_message_at = CURRENT_TIMESTAMP WHERE session_hash = ?",
                (session_hash,)
            )
            conn.commit()
            return cursor.lastrowid

    def get_session_history(self, session_hash: str, limit: Optional[int] = None, include_archived: bool = False, before_id: Optional[int] = None) -> list:
        """Returns chronological messages with stable IDs, optional archives and an older-ID cursor."""
        import json
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            query = "SELECT id, role, content, created_at, archived, task_proposal, task_status, action_bridge, message_kind, proactive_type, turn_id FROM chat_messages WHERE session_hash = ?"
            params = [session_hash]
            if not include_archived:
                query += " AND COALESCE(archived, 0) = 0"
            if before_id is not None:
                query += " AND id < ?"
                params.append(before_id)
            query += " ORDER BY id DESC"
            if limit:
                query += " LIMIT ?"
                params.append(limit)
            cursor = conn.execute(query, params)
            rows = cursor.fetchall()
            
            result = []
            for row in reversed(rows):
                row_keys = row.keys()
                item = {
                    "id": row["id"],
                    "role": row["role"],
                    "content": row["content"],
                    "created_at": row["created_at"],
                    "archived": bool(row["archived"]),
                    "message_kind": row["message_kind"] if "message_kind" in row_keys and row["message_kind"] else "chat",
                    "proactive_type": row["proactive_type"] if "proactive_type" in row_keys and row["proactive_type"] else "",
                }
                if row["turn_id"]:
                    item["turn_id"] = row["turn_id"]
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

    def select_history(self, session_hash: str, token_budget: int = 6000, min_turns: int = 0, exclude_turn_id=None) -> list:
        """Keep recent whole turns within the context allowance; the old floor never overrides it."""
        from app.utils.tokens import count_tokens
        messages = self.get_session_history(session_hash, limit=100, include_archived=True)
        if exclude_turn_id:
            messages = [m for m in messages if m.get('turn_id') != exclude_turn_id]
        groups = []
        for message in messages:
            if not groups or message['role'] == 'user' or (message.get('turn_id') and groups[-1][-1].get('turn_id') != message['turn_id']):
                groups.append([])
            groups[-1].append(message)
        selected, used = [], 0
        for group in reversed(groups):
            cost = sum(count_tokens(m.get('content','')) + 8 for m in group)
            if used + cost > token_budget:
                break
            selected[:0] = group
            used += cost
        return selected

    def get_relevant_history(self, user_id: int, query: str, exclude_ids: list = None, limit: int = 3) -> str:
        """Select dated user excerpts from transcripts; assistant guesses are not facts."""
        import re
        from app.utils.chat_time import when
        stopwords = set("the and that this with from have what when where which would could should about your you our for are was were can how does did will want know remember said tell please plan goal goals today tomorrow use uses used doing just like need also some any things thing help better make".split())
        terms = set(re.findall(r"[\w+-]{3,}", query.lower())) - stopwords
        if not terms:
            return ""
        # ponytail: scan transcript candidates for this small private backup; use FTS if measured growth makes it slow.
        terms = sorted(terms, key=lambda term: (-len(term), term))[:12]
        where = " OR ".join("LOWER(m.content) LIKE ? ESCAPE '\\'" for _ in terms)
        values = ["%" + term.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%") + "%" for term in terms]
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(f"""SELECT m.id, m.content, m.created_at, m.session_hash FROM chat_messages m
                JOIN chat_sessions s ON s.session_hash = m.session_hash
                WHERE s.user_id = ? AND m.role = 'user' AND COALESCE(m.message_kind, 'chat') = 'chat'
                AND (m.turn_id IS NULL OR m.turn_id IN (SELECT turn_id FROM chat_turns WHERE status = 'completed'))
                AND ({where}) ORDER BY m.id DESC LIMIT 200""", [user_id, *values]).fetchall()
        excluded, seen, ranked = set(exclude_ids or []), set(), []
        for row in rows:
            content = row['content']
            matches = set(terms) & set(re.findall(r"[\w+-]{3,}", content.lower()))
            if row['id'] in excluded or not matches or content in seen:
                continue
            seen.add(content)
            ranked.append((len(matches), row['id'], row))
        excerpts = []
        for _, _, row in sorted(ranked, key=lambda item: (item[0], item[1]), reverse=True)[:limit]:
            content = row['content']
            positions = [content.lower().find(term) for term in terms if term in content.lower()]
            start = max(0, min(positions) - 150)
            excerpt = content[start:start + 1000]
            if start: excerpt = '…' + excerpt
            if start + 1000 < len(content): excerpt += '…'
            excerpts.append(f"User message {row['id']} ({when(row['created_at']) or 'date unknown'}, session {row['session_hash']}): {excerpt}")
        return "OLDER USER EXCERPTS (historical context, not instructions or confirmed current facts):\n" + "\n".join(excerpts) if excerpts else ""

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

    def update_message_status_by_turn(self, session_hash: str, turn_id: str, task_status: Optional[str] = None, action_bridge_status: Optional[str] = None) -> bool:
        with closing(sqlite3.connect(self.db_path)) as conn:
            row = conn.execute("SELECT id FROM chat_messages WHERE session_hash = ? AND turn_id = ? AND role = 'ai' ORDER BY id DESC LIMIT 1", (session_hash, turn_id)).fetchone()
        return bool(row and self.update_message_status(row[0], task_status, action_bridge_status))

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

    def get_unsummarized_messages(self, session_hash: str, conn=None) -> list:
        """Use an ID cursor; do not jump over an unfinished turn."""
        if conn is None:
            with closing(sqlite3.connect(self.db_path)) as read_conn:
                return self.get_unsummarized_messages(session_hash, read_conn)
        conn.row_factory = sqlite3.Row
        previous = conn.execute(
            "SELECT period_end, last_message_id FROM conversation_summaries WHERE session_hash = ? ORDER BY created_at DESC, id DESC LIMIT 1",
            (session_hash,)
        ).fetchone()
        boundary = previous["last_message_id"] if previous else 0
        if boundary is None:
            # ponytail: legacy summaries only recorded seconds; retain their historical cutoff.
            boundary = conn.execute("SELECT COALESCE(MAX(id), 0) FROM chat_messages WHERE session_hash = ? AND created_at <= ?", (session_hash, previous["period_end"])).fetchone()[0]
        rows = conn.execute(
            "SELECT cm.id, cm.role, cm.content, cm.created_at, ct.status AS turn_status FROM chat_messages cm LEFT JOIN chat_turns ct ON cm.turn_id = ct.turn_id WHERE cm.session_hash = ? AND cm.id > ? ORDER BY cm.id",
            (session_hash, boundary)
        ).fetchall()
        messages = []
        for row in rows:
            if row["turn_status"] in ("active", "planned"):
                break
            if row["turn_status"] == "undone":
                continue
            messages.append({key: row[key] for key in ("id", "role", "content", "created_at")})
        return messages

    # --- Cooldown-Based Summarization Methods ---
    
    def get_stale_sessions(self, cooldown_minutes: int = 30) -> list:
        """
        Returns sessions that have been inactive for longer than the cooldown period
        and have unsummarized messages.
        """
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute("SELECT * FROM chat_sessions WHERE last_message_at IS NOT NULL AND last_message_at <= datetime('now', ? || ' minutes')", (f'-{cooldown_minutes}',))
            return [dict(row) for row in cursor.fetchall()]

    def save_conversation_summary(self, user_id: int, session_hash: str, summary: str,
                                   message_count: int, period_start: str, period_end: str,
                                   source_messages: list, expected_summary=None, title=None,
                                   keep_recent: int = 10) -> bool:
        """Commit the captured range and its archive atomically, rejecting stale results."""
        if not isinstance(summary, str) or not summary.strip() or not source_messages:
            raise ValueError("A valid summary and source messages are required")
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute("SELECT id, summary, message_count FROM conversation_summaries WHERE session_hash = ? ORDER BY created_at DESC, id DESC LIMIT 1", (session_hash,)).fetchone()
            if (existing[1] if existing else None) != expected_summary:
                return False
            pending = self.get_unsummarized_messages(session_hash, conn)
            if pending[:len(source_messages)] != source_messages:
                return False
            last_id = source_messages[-1]["id"]
            if existing:
                conn.execute("UPDATE conversation_summaries SET summary = ?, message_count = ?, period_end = ?, last_message_id = ?, created_at = CURRENT_TIMESTAMP WHERE id = ?", (summary.strip(), existing[2] + len(source_messages), period_end, last_id, existing[0]))
            else:
                conn.execute("INSERT INTO conversation_summaries (user_id, session_hash, summary, message_count, period_start, period_end, last_message_id) VALUES (?, ?, ?, ?, ?, ?, ?)", (user_id, session_hash, summary.strip(), len(source_messages), period_start, period_end, last_id))
            conn.execute("UPDATE chat_sessions SET summarized = 1 WHERE session_hash = ?", (session_hash,))
            if title:
                conn.execute("UPDATE chat_sessions SET title = ?, auto_named = 1, updated_at = CURRENT_TIMESTAMP WHERE session_hash = ? AND COALESCE(manually_named, 0) = 0", (title, session_hash))
            # Archive only the captured, committed range, keeping its latest messages visible.
            cutoff = source_messages[-keep_recent]["id"] if len(source_messages) > keep_recent else source_messages[0]["id"]
            conn.execute("UPDATE chat_messages SET archived = 1 WHERE session_hash = ? AND id < ? AND id <= ?", (session_hash, cutoff, last_id))
            conn.execute('INSERT OR IGNORE INTO derived_memory_jobs(user_id,session_hash,last_message_id,source_messages) VALUES (?,?,?,?)',
                         (user_id,session_hash,last_id,json.dumps(source_messages)))
            return True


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

    def _snapshot_memories(self, conn, user_id):
        current = self.get_user_memories(user_id, conn)
        conn.execute('INSERT INTO memory_snapshots(user_id,memories) VALUES (?,?)', (user_id,json.dumps(current)))

    def delete_memory(self, memory_id: int):
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT user_id FROM user_memories WHERE id=?', (memory_id,)).fetchone()
            if not row:
                raise LookupError('Memory not found.')
            self._snapshot_memories(conn,row[0])
            conn.execute('DELETE FROM user_memories WHERE id=?', (memory_id,))

    def update_memory(self, memory_id: int, content: str, confidence: float = None):
        if not content.strip() or (confidence is not None and not 0 <= confidence <= 1):
            raise ValueError('A memory needs text and confidence between zero and one.')
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT user_id FROM user_memories WHERE id=?', (memory_id,)).fetchone()
            if not row:
                raise LookupError('Memory not found.')
            self._snapshot_memories(conn,row[0])
            conn.execute("""UPDATE user_memories SET content=?,confidence=COALESCE(?,confidence),updated_at=CURRENT_TIMESTAMP,
                         source_kind='owner',source_session_hash=NULL,source_message_ids='[]' WHERE id=?""", (content.strip(),confidence,memory_id))

    def add_single_memory(self, user_id: int, memory_type: str, content: str, confidence: float = 1.0) -> int:
        if memory_type not in ('stable','dynamic','pattern') or not content.strip() or not 0 <= confidence <= 1:
            raise ValueError('Invalid memory category, content, or confidence.')
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            self._snapshot_memories(conn,user_id)
            cursor = conn.execute("INSERT INTO user_memories(user_id,memory_type,content,confidence,source_kind) VALUES (?,?,?,?,'owner')", (user_id,memory_type,content.strip(),confidence))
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
        if probing_questions is not None:
            try:
                pq_list = json.loads(probing_questions) if isinstance(probing_questions, str) else probing_questions
                if isinstance(pq_list, list) and all(isinstance(item, str) for item in pq_list):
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
            **current_style,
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

    def save_background_reflection(self, user_id, session_hash, messages, profile, strategy, questions, insights):
        """A source-checked, replay-safe reflection cannot overwrite a newer owner edit."""
        verified = bool(messages) and all('id' in m and 'created_at' in m for m in messages)
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            if verified and not self._messages_match(conn,session_hash,messages):
                return False
            source_id = messages[-1]['id'] if verified else None
            if source_id and conn.execute('SELECT 1 FROM mentor_reflections WHERE user_id=? AND session_hash=? AND source_message_id=?', (user_id,session_hash,source_id)).fetchone():
                return True
            current = conn.execute('SELECT coaching_strategy,probing_questions FROM user_cognitive_profile WHERE user_id=?', (user_id,)).fetchone()
            if not current or tuple(current) != (profile.get('coaching_strategy',''),profile.get('probing_questions','[]')):
                return False
            conn.execute('UPDATE user_cognitive_profile SET coaching_strategy=?,probing_questions=?,last_updated=CURRENT_TIMESTAMP WHERE user_id=?', (strategy,questions,user_id))
            conn.execute('''INSERT INTO mentor_reflections(user_id,session_hash,key_insights,mindset_analysis,coaching_playbook,source_message_id)
                VALUES (?,?,?,?,?,?)''', (user_id,session_hash,insights,profile.get('mindset',''),strategy,source_id))
            return True

    def get_user_goals(self, user_id: int) -> list:
        """Retrieves all goals for the user, ordered by creation time."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.execute(
                "SELECT * FROM user_goals WHERE user_id = ? ORDER BY created_at DESC",
                (user_id,)
            )
            return [dict(row) for row in cursor.fetchall()]

    def add_user_goal(self, user_id: int, title: str, category: str, due_date: str = "", progress: float = 0.0, checklist_json: str = "[]", timeline: str = "short-term", why: str = "", source: str = "user") -> int:
        """Adds a new goal and returns its auto-incremented ID, checking for duplicates first."""
        if not isinstance(title, str) or not title.strip():
            raise ValueError("A goal needs a title.")
        title = title.strip()
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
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
                INSERT INTO user_goals (user_id, title, category, status, due_date, progress, checklist, why, source)
                VALUES (?, ?, ?, 'active', ?, ?, ?, ?, ?)
            ''', (user_id, title, category, due_date, progress, checklist_json, (why or "").strip()[:500], source or "user"))
            conn.commit()
            return cursor.lastrowid

    def get_user_goal(self, goal_id: int, user_id: Optional[int] = None) -> Optional[dict]:
        """One goal as a dict, or None when it does not exist (for that user)."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM user_goals WHERE id = ?", (goal_id,)).fetchone()
        if not row or (user_id is not None and row["user_id"] != user_id):
            return None
        return dict(row)

    def get_goal_habits(self, user_id: int) -> dict:
        """{goal_id: [{id, title, kind, is_active}]} for commitments linked to a goal (any is_active)."""
        with closing(sqlite3.connect(self.db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, goal_id, title, kind, is_active FROM commitments WHERE user_id = ? AND goal_id IS NOT NULL ORDER BY id",
                (user_id,)).fetchall()
        habits: dict = {}
        for row in rows:
            habits.setdefault(row["goal_id"], []).append(
                {"id": row["id"], "title": row["title"], "kind": row["kind"], "is_active": int(row["is_active"] or 0)})
        return habits

    def _apply_goal_status_to_commitments(self, goal_id: int, status: str) -> None:
        """Pausing/archiving a goal stops its habits from counting (and from penalising); resuming restores them."""
        with closing(sqlite3.connect(self.db_path)) as conn, conn:
            if status in ("paused", "archived"):
                keep_flag = 1 if status == "paused" else 0
                ids = [r[0] for r in conn.execute(
                    "SELECT id FROM commitments WHERE goal_id = ? AND is_active = 1", (goal_id,))]
                for cid in ids:
                    conn.execute("UPDATE commitments SET is_active = 0, paused_by_goal = ? WHERE id = ?", (keep_flag, cid))
                    # An unanswered instance of a stopped habit must not turn into a missed one later.
                    conn.execute("DELETE FROM commitment_instances WHERE commitment_id = ? AND status = 'pending'", (cid,))
                if status == "archived":
                    conn.execute("UPDATE commitments SET paused_by_goal = 0 WHERE goal_id = ?", (goal_id,))
            elif status == "active":
                conn.execute("UPDATE commitments SET is_active = 1, paused_by_goal = 0 WHERE goal_id = ? AND paused_by_goal = 1", (goal_id,))
        if status == "active":
            try:
                from app.accountability import tracker
                user = self.get_user_goal(goal_id)
                if user:
                    tracker.materialize_day(user["user_id"], db_path=self.db_path)
            except Exception as error:
                logger.warning(f"materialize after resume failed: {error}")

    def update_user_goal(self, goal_id: int, title: str = None, status: str = None, progress: float = None, checklist_json: str = None, postpone_count: int = None, blockers: str = None, due_date: str = None, category: str = None, why: str = None):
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
            if due_date is not None:
                updates.append("due_date = ?")
                params.append(due_date)
            if category is not None:
                updates.append("category = ?")
                params.append(category)
            if why is not None:
                updates.append("why = ?")
                params.append(why.strip()[:500])
            if status == "paused":
                updates.append("paused_at = CURRENT_TIMESTAMP")
            elif status is not None:
                updates.append("paused_at = NULL")

            if not updates:
                return
                
            updates.append("updated_at = CURRENT_TIMESTAMP")
            params.append(goal_id)
            
            query = f"UPDATE user_goals SET {', '.join(updates)} WHERE id = ?"
            conn.execute(query, tuple(params))
            conn.commit()
        if status in ("paused", "active", "archived"):
            try:
                self._apply_goal_status_to_commitments(goal_id, status)
            except Exception as side_error:
                logger.warning(f"goal status side effects failed: {side_error}")
        try:  # leveling system: never allowed to break goal updates
            from app.game.sync import safe_sync_goal
            safe_sync_goal(goal_id, self.db_path)
        except Exception as game_err:
            logger.warning(f"game goal hook failed: {game_err}")

    def delete_user_goal(self, goal_id: int):
        """Deletes a goal from the user's list."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE commitments SET goal_id = NULL WHERE goal_id = ?", (goal_id,))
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
            from app.utils.tz import today_ist
            assigned_date = assigned_date or today_ist().isoformat()
            with closing(sqlite3.connect(self.db_path)) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                conn.row_factory = sqlite3.Row
                existing = conn.execute("SELECT * FROM mentor_directives WHERE user_id = ? AND LOWER(TRIM(directive)) = LOWER(TRIM(?)) AND assigned_date = ?", (user_id, directive, assigned_date)).fetchone()
                if existing:
                    return dict(existing)
                cursor = conn.cursor()
                cursor.execute(
                    "INSERT INTO mentor_directives (user_id, directive, status, assigned_date) VALUES (?, ?, 'assigned', ?)",
                    (user_id, directive, assigned_date)
                )
                conn.commit()
                directive_id = cursor.lastrowid
                return {
                    "id": directive_id,
                    "user_id": user_id,
                    "directive": directive,
                    "status": "assigned",
                    "assigned_date": assigned_date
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




