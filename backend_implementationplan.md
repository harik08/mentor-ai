# Accountability Architecture — Implementation Plan

> **Audience:** a small/fast execution agent (e.g. Gemini Flash class).
> **Rule for the executing agent:** do **one phase per run**. Never start phase N+1 before phase N's *Acceptance Criteria* pass. After each phase, update the **Progress Tracker** below (tick the box, repaint the bar, set the date) and commit.

---

## 0. Progress Tracker

**Overall:** `[████████████████████]` **13 / 13 phases — 100%**

| # | Phase | Status | Est. files touched | Depends on | Done on |
|---|---|---|---|---|---|
| P0 | Baseline, DB backup & test harness | ☑ Done | 3 | — | 2026-08-25 |
| P1 | Schema + safe migrations (incl. cron → commitments) | ☑ Done | 2 | P0 | 2026-08-25 |
| P2 | Accountability store (repository layer) | ☑ Done | 2 | P1 | 2026-08-25 |
| P3 | Daily tracker (materialize + day view) | ☑ Done | 2 | P2 | 2026-08-25 |
| P4 | Tracker API + status recording | ☑ Done | 3 | P3 | 2026-08-25 |
| P5 | Accountability engine (deterministic, no LLM) | ☑ Done | 2 | P3 | 2026-08-25 |
| P6 | Event detection + dedup | ☑ Done | 2 | P5 | 2026-08-25 |
| P7 | Compact state packet + token accounting | ☑ Done | 2 | P5 | 2026-08-25 |
| P8 | Prompt/context refactor (fix token waste) | ☑ Done | 4 | P7 | 2026-08-25 |
| P9 | Proactive mentoring scheduler v2 | ☑ Done | 3 | P6 | 2026-08-25 |
| P10 | Reliability guardrails, flags & full test pass | ☑ Done | 4 | P9 | 2026-08-25 |
| **P11** | **Fix chat action Add/Dismiss persistence (stable message IDs)** | ☑ Done | 3 | P0 | 2026-08-25 |
| **P12** | **Focus profile upgrade (derive from real data)** | ☑ Done | 4 | P5 | 2026-08-25 |

**Status legend:** ☐ Not started · ◐ In progress · ☑ Done · ⚠ Blocked

> **Fast track:** **P11** is independent of the whole accountability rebuild. Do it immediately after **P0** — it fixes the Add/Dismiss buttons that currently do nothing, and it is ~3 files.

**Bar painting rule** (20 cells):

```
 0/13  [░░░░░░░░░░░░░░░░░░░░]   0%
 1/13  [██░░░░░░░░░░░░░░░░░░]   8%
 2/13  [███░░░░░░░░░░░░░░░░░]  15%
 3/13  [█████░░░░░░░░░░░░░░░]  23%
 4/13  [██████░░░░░░░░░░░░░░]  31%
 5/13  [████████░░░░░░░░░░░░]  38%
 6/13  [█████████░░░░░░░░░░░]  46%
 7/13  [███████████░░░░░░░░░]  54%
 8/13  [████████████░░░░░░░░]  62%
 9/13  [██████████████░░░░░░]  69%
10/13  [███████████████░░░░░]  77%
11/13  [█████████████████░░░]  85%
12/13  [██████████████████░░]  92%
13/13  [████████████████████] 100%
```

---

## 1. Current Architecture (verified by inspection)

**Stack:** FastAPI + raw `sqlite3` (no ORM, no Alembic) at `app/db/memories.db`, ChromaDB for vectors, LiteLLM for model routing, five hand-rolled `asyncio` `while True` scheduler loops.

**Wiring** — [app/main.py](app/main.py) mounts `task_router`, `routine_router`, `mentor_authority_router`, `life_audit_router`, and defines session/chat/goal endpoints inline. Schedulers are launched in the `lifespan` handler.

**Persistence** — one god-class, [app/memory/memory_manager.py](app/memory/memory_manager.py), owns ~19 tables. Schema is created in `_init_db()` with `try/except` `ALTER TABLE` calls as ad-hoc migrations.

Tables relevant to accountability today:

| Table | Purpose | Gap |
|---|---|---|
| `user_goals` | id, title, category, status(`active`/`completed`), due_date, progress, checklist JSON, postpone_count, blockers | No habit/recurrence, no per-day record, binary status only |
| `scheduled_tasks` | id, title, schedule_time, `cron_expression`, `is_completed` 0/1, postpone_count, blockers | `cron_expression` is **stored but never parsed**; `is_completed` is binary |
| `mentor_directives` | directive, status(`assigned`/`verified`/`failed`) | LLM-assigned, LLM-verified |
| `compliance_history` | daily compliance_score snapshot | Derived from directives only |
| `daily_briefings` | one row per user per day | Text blob, not structured state |
| `user_routines` | scheduled LLM personas | Unrelated to accountability |

**Context assembly** — [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py) `generate_dynamic_prompt()` concatenates: base prompt → life audit style → life plan → cognitive profile → mentor reflections → adaptive meta-prompt → `format_memories_for_prompt()` blob → protocol → directives → routine → semantic memory → web search → session summaries → cognitive state → **full recent conversation**.

**Schedulers** — summarization (120 s), memory consolidation (6 h), task reminders (60 s), routines (30 s), proactive intervention (300 s).

---

## 2. Diagnosis — why the mentor got worse and costs more

These are the concrete defects found. **Each one is fixed by a specific phase.**

| # | Defect | Evidence | Fixed in |
|---|---|---|---|
| **D1** | **Conversation history is sent twice per turn.** `chat_history` is embedded into the system prompt as `[RECENT CONVERSATION]` *and* passed separately as real messages to the provider. | [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py#L158-L163) builds the block; [app/main.py](app/main.py#L385-L390) also passes `chat_history=chat_history` to `get_response_stream`. | P8 |
| **D2** | **History is hard-capped at 10 messages *and* the older ones are permanently `DELETE`d.** The mentor's mid-range memory is destroyed, leaving only a lossy summary. **This is the most likely cause of the quality regression.** | [app/main.py](app/main.py#L315) `limit=10`; [app/scheduler/summarization_scheduler.py](app/scheduler/summarization_scheduler.py#L92) `delete_old_messages(..., keep_recent=10)` → `DELETE FROM chat_messages` at [app/memory/memory_manager.py](app/memory/memory_manager.py#L743). | P8 |
| **D3** | **Prefix-cache optimisation is a no-op.** The "static prefix" contains `memory_context`, which embeds the **exact current timestamp** and the live pending-task list. The prefix changes every single turn, so the provider cache never hits — you pay full price for the "cached" section. | `format_memories_for_prompt` appends `get_temporal_summary` ([app/memory/memory_retriever.py](app/memory/memory_retriever.py#L112-L121)) into the block placed at [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py#L89). | P8 |
| **D4** | **A task is marked complete when the *reminder is sent*, not when the user does it.** | [app/scheduler/task_scheduler.py](app/scheduler/task_scheduler.py) sets `is_completed=1` right after `webpush`. | P10 |
| **D5** | **No recurrence, no streaks, no daily instances.** `cron_expression` is dead code. There is no `skipped` vs `missed` vs `unknown`. | `scheduled_tasks` schema; no consumer of `cron_expression` anywhere. | P1–P3 |
| **D6** | **Broken temporal lookup.** `get_session_history("current", limit=2)` queries a session hash that does not exist, so "time since last chat" is always unknown. | [app/memory/memory_retriever.py](app/memory/memory_retriever.py#L116) | P8 |
| **D7** | **Goal progress unit mismatch.** Written as `0.0–1.0` (`add_user_goal(progress: float = 0.0)`) but rendered as `f"{round(float(progress))}% complete"` — a half-done goal prints as `0% complete`. | [app/memory/memory_manager.py](app/memory/memory_manager.py#L894) vs [app/memory/memory_retriever.py](app/memory/memory_retriever.py#L74-L79) | P1 + P8 |
| **D8** | **No deterministic accountability query exists.** "What's due today", "what was missed", "is this a repeated failure" are all left to the LLM to infer from prose. | No such function in the repo. | P5 |
| **D9** | **Every message pays for a second LLM call** (`CognitiveAnalyzer.analyze_state`) whose main job could be partly deterministic. | [app/services/cognitive_analyzer.py](app/services/cognitive_analyzer.py) | P7 (packet feeds it), P10 (flag) |
| **D10** | **Add / Dismiss on chat action cards silently does nothing.** The frontend sends a React **array index**; the backend indexes into **all DB rows** for the session. The two are almost never aligned — and when the index is out of range the backend takes the `if 0 <= i < len(rows)` branch **falsely, does nothing, and still returns `{"status":"ok"}`**. The card reappears on reload. Made permanent by D2: `delete_old_messages` prunes the DB to 10 rows while the React array still holds 20–40, so *every* index is out of range. | frontend sends `message_index: index` ([frontend/src/App.tsx](frontend/src/App.tsx#L1196)); backend `SELECT ... ORDER BY id ASC` with no window then `rows[message_index]` ([app/memory/memory_manager.py](app/memory/memory_manager.py#L586-L595)); `/session/{hash}` loads with `limit=100` ([app/main.py](app/main.py#L216)). | **P11** |
| **D11** | **The focus/cognitive profile is mostly empty by construction.** `capabilities`, `cognitive_style` and `life_balance` are **never written** — the reflection prompt doesn't ask for them — so the UI shows default `"unclassified"` / stale seed numbers forever. Of the 6 fields, only 3 reach the prompt. | `REFLECTION_PROMPT` output schema in [app/services/reflection_agent.py](app/services/reflection_agent.py); table defaults at [app/memory/memory_manager.py](app/memory/memory_manager.py#L165-L175); only `mindset` + `coaching_strategy` + `probing_questions[0]` are read at [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py#L58-L65). | **P12** |

**Verdict on token optimisation:** the problem is **not** that context was reduced too aggressively in general — it is that the *wrong* context was cut (mid-range conversation, permanently deleted) while the *expensive* context was kept and duplicated (fat prose memory blob + double history + zero cache hits). The fix is redistribution, not inflation. **There is no hard token ceiling in this plan** (see §9) — a big turn is allowed when it earns its keep. What is banned is *waste*: duplication, dead prose, and cache-busting.

---

## 3. What to reuse vs. what to change

### Reuse as-is
- `MemoryManager` connection pattern (`sqlite3.connect(self.db_path)`, `row_factory = sqlite3.Row`) — new modules must match it.
- `user_goals` table — becomes the **outcome/objective** layer. Do **not** create a second goals table.
- `push_subscriptions` + `pywebpush` delivery path.
- `user_life_audit`, `user_life_plan`, `user_cognitive_profile`, `mentor_reflections` — identity/coaching context, unchanged.
- ChromaDB semantic recall (`vector_store.py`) — keep, but demote to a smaller slice.
- `llm_router` / LiteLLM fallback chains.
- The five scheduler loops' *shape* (`asyncio.create_task` + `while True`). Do not introduce APScheduler.

### Change
- `scheduled_tasks` → keep the table for **one-off reminders only**. Recurrence moves to the new `commitments` table. **Existing rows with a non-empty `cron_expression` are migrated into `commitments` in P1** (decision Q6).
- `mentor_directives` → keep, but a directive becomes a *commitment* with `source='mentor'` so it flows through the same tracker.
- `compliance_score` → recomputed by the deterministic engine, not by directive verification alone.
- `format_memories_for_prompt` → replaced by the compact state packet for the accountability portion; keeps identity memories only.
- `delete_old_messages` → becomes soft-archive, never hard delete.
- Message action status (`task_status`, `action_bridge.status`) → addressed by **stable row id**, never by array index.
- `user_cognitive_profile` → fields that the LLM cannot reliably produce are **computed from tracker data** instead (P12).

### Do not build
- No new auth. `user_id=12345` stays for now.
- No Alembic. Continue the `_init_db()` + guarded `ALTER` pattern.
- No new Python dependencies. Schedule recurrence uses a small JSON DSL, not `croniter`/`dateutil`.

---

## 4. Target Architecture

```mermaid
flowchart LR
    A["User marks<br/>Done / Skipped / Missed"] --> B[("Structured state<br/>commitments +<br/>commitment_instances")]
    S["Schedulers"] --> C
    B --> C["Accountability Engine<br/>(pure Python, no LLM)"]
    C --> D["Events<br/>accountability_events"]
    C --> E["State Packet<br/>~400 tokens JSON"]
    D --> F["Proactive Scheduler v2<br/>notify or escalate"]
    E --> G["LLM Mentor<br/>reasoning only"]
    F --> G
    G --> H["Push / Chat message"]
```

**Principle:** `structured state → deterministic logic → compact AI context → AI only for judgment`.

---

## 5. Proposed Data Models

Three new tables. All created inside `MemoryManager._init_db()`.

### 5.1 `commitments` — the recurring/one-off thing the user owes

```sql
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
);
CREATE INDEX IF NOT EXISTS idx_commitments_user_active ON commitments(user_id, is_active);
```

**`schedule_json` DSL** (deliberately tiny — no cron parser needed):

| Value | Meaning |
|---|---|
| `{"freq":"once"}` | single occurrence on `start_date` |
| `{"freq":"daily"}` | every day |
| `{"freq":"weekly","days":[0,2,4]}` | Mon/Wed/Fri (`0`=Monday … `6`=Sunday) |
| `{"freq":"weekdays"}` | Mon–Fri |
| `{"freq":"n_per_week","count":3}` | 3× per week, day chosen by user (instances materialised lazily on completion) |
| `{"freq":"monthly","day_of_month":1}` | 1st of each month |

### 5.2 `commitment_instances` — one row per (commitment, date). The source of truth.

```sql
CREATE TABLE IF NOT EXISTS commitment_instances (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    commitment_id   INTEGER NOT NULL,
    user_id         INTEGER NOT NULL,
    due_date        TEXT    NOT NULL,        -- YYYY-MM-DD (IST)
    due_time        TEXT    DEFAULT '',      -- HH:MM
    status          TEXT    NOT NULL DEFAULT 'pending',
    -- pending | done | skipped | missed | unknown
    completed_at    TIMESTAMP,
    recorded_by     TEXT    DEFAULT '',      -- user | system | mentor
    note            TEXT    DEFAULT '',      -- user's reason for skip/miss
    notified_at     TIMESTAMP,
    reminder_count  INTEGER DEFAULT 0,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(commitment_id, due_date)
);
CREATE INDEX IF NOT EXISTS idx_ci_user_date ON commitment_instances(user_id, due_date);
CREATE INDEX IF NOT EXISTS idx_ci_status ON commitment_instances(user_id, status, due_date);
```

**Status semantics — this is the reliability contract (requirement #7):**

| Status | Set by | Meaning |
|---|---|---|
| `pending` | system, at materialisation | Due, window still open. |
| `done` | **user only** — never the system, never the LLM | Verified complete. |
| `skipped` | **user only, and only via an explicit confirm step** | A deliberate decision not to do it today. Requires passing through the skip confirmation (§6.1). Freezes the streak; never counted as a failure. |
| `missed` | system, at the **02:00 IST day rollover**, if the user was notified and never recorded anything | The window closed with no record. Breaks the streak. |
| `unknown` | system, at the same rollover, if the user was **never notified** | Window closed but the user was never reachable. **The mentor must never treat this as done or as missed.** Freezes the streak. |

**Day boundary (decision Q2):** the accountability day for date `D` runs from `D 00:00` to `D+1 02:00` IST. Something logged at 01:30 AM still counts for the previous day. `ACC_DAY_ROLLOVER_HOUR = 2`.

### 5.3 `accountability_events` — deterministic signals for the proactive layer

```sql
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
);
```

**Event types:** `due_today`, `overdue_instance`, `repeated_miss`, `repeated_skip`, `streak_broken`, `streak_milestone`, `deadline_approaching`, `deadline_passed`, `no_checkin`, `goal_stalled`, `goal_completed`, `unresolved_commitment`.

### 5.4 Additive columns on existing tables

| Table | Column | Reason |
|---|---|---|
| `user_goals` | `progress_pct INTEGER DEFAULT 0` | Fixes **D7** unambiguously (0–100). Backfill from `progress` (`<=1.0 → ×100`). Keep the old column; stop reading it. |
| `user_goals` | `last_activity_at TIMESTAMP` | Enables `goal_stalled` without an LLM. |
| `user_goals` | `archived INTEGER DEFAULT 0` | Retire goals without deleting. |
| `scheduled_tasks` | `status TEXT DEFAULT 'pending'` | Replaces the misused `is_completed` (**D4**). Keep `is_completed` in sync for the existing frontend. |
| `scheduled_tasks` | `notified_at TIMESTAMP` | Records "reminder sent", which is what the scheduler actually knows. |
| `scheduled_tasks` | `migrated_commitment_id INTEGER` | Set by the P1 cron migration so it is never migrated twice. |
| `chat_messages` | `archived INTEGER DEFAULT 0` | Soft-archive instead of `DELETE` (**D2**). |
| `commitment_instances` | `skip_reason TEXT DEFAULT ''` | Captured by the skip confirmation flow (§6.1). |

---

## 6. Daily Tracker Design

`app/accountability/tracker.py`

```python
def materialize_day(user_id: int, day: str) -> int:
    """Insert-or-ignore a commitment_instance for every active commitment
    whose schedule fires on `day`. Idempotent (UNIQUE constraint).
    Returns number of rows created."""

def get_day_view(user_id: int, day: str) -> dict:
    """{
        'date': '2026-08-25',
        'items': [
            {'instance_id': 1, 'commitment_id': 4, 'title': 'Gym',
             'due_time': '07:00', 'status': 'pending', 'kind': 'habit',
             'streak': 12, 'goal_title': 'Get fit', 'note': ''}
        ],
        'counts': {'total': 5, 'done': 2, 'pending': 2, 'skipped': 1,
                   'missed': 0, 'unknown': 0},
        'completion_rate': 0.4
    }"""

def record_status(instance_id: int, status: str, note: str = "",
                  recorded_by: str = "user", skip_confirmed: bool = False) -> dict:
    """Validates status ∈ {done,skipped,missed,pending}. Sets completed_at.
    status='skipped' requires skip_confirmed=True (see 6.1).
    Recomputes the parent commitment's streak. Returns the updated instance."""

def close_expired_instances(user_id: int, now_ist: datetime) -> int:
    """Runs at the 02:00 IST rollover for the *previous* accountability day.
       pending -> missed  if notified_at IS NOT NULL
       pending -> unknown if notified_at IS NULL"""

def accountability_day(now_ist: datetime) -> str:
    """The active accountability date. Before ACC_DAY_ROLLOVER_HOUR (02:00),
       returns yesterday. This is the ONLY place the day boundary is decided —
       every other module must call this, never date.today()."""
```

### 6.1 Skip is a deliberate choice (decision Q1)

Skipping must never be a one-tap escape hatch. `record_status(status='skipped')` raises unless `skip_confirmed=True`, and the API enforces a two-step flow:

1. `POST /api/tracker/instances/{id}/skip-intent` → returns a **friction payload**, no write:
   ```json
   {
     "instance_id": 42, "title": "Gym", "current_streak": 12,
     "skips_last_30d": 4,
     "prompt": "You're on a 12-day streak. Skipping freezes it, it won't reset.",
     "warning": "You've skipped this 4 times in the last 30 days.",
     "reason_required": true,
     "options": ["not_today", "rest_day", "blocked", "changed_plan", "other"]
   }
   ```
2. `POST /api/tracker/instances/{id}/status` with `{"status":"skipped","skip_reason":"rest_day","note":"...","confirmed":true}` — the write. A non-empty `skip_reason` is mandatory.

`warning` is populated when `skips_last_30d >= ACC_SKIP_WARN_COUNT` (default 3). This is deterministic text — **no LLM call**. Repeated skipping raises its own `repeated_skip` event (§5.3) so the mentor can ask whether the commitment itself is wrong, rather than nagging.

**Materialisation trigger points** (all idempotent, so over-calling is safe):
1. Scheduler, at the `02:00` IST rollover — close out the previous day, then materialise the new one.
2. On `GET /api/tracker/day` — materialise the requested day before reading.
3. On commitment create/update — materialise today if the schedule fires today.

**Streak rule (deterministic, no LLM):**
- `done` → `current_streak += 1`; `longest_streak = max(longest, current)`; set `last_completed_on`.
- `missed` → `current_streak = 0`, emit `streak_broken` if the prior streak was ≥ 3.
- `skipped` → streak **frozen** (unchanged), and the freeze is surfaced to the user as such. Tracked separately as `skip_count_30d`.
- `unknown` → streak frozen. Never counted as success or failure.

---

## 7. Accountability / Event Logic

`app/accountability/engine.py` — **pure Python, zero LLM calls, zero network.**

```python
@dataclass
class AccountabilityState:
    date: str
    due_today: list          # pending instances for today
    completed_today: list
    missed_yesterday: list
    overdue: list            # pending instances with due_date < today
    repeated_failures: list  # [{'commitment_id','title','misses_14d','streak'}]
    streaks: list            # [{'title','current','longest'}] top 5
    upcoming_deadlines: list # goals/tasks due within 7 days
    stalled_goals: list      # no activity ≥ 10 days, status active
    completed_goals_recent: list
    last_checkin_hours: float | None
    compliance_7d: float     # done / (done + missed) over 7 days, 0..1
    unresolved: list         # instances with status 'unknown'

def compute_state(user_id: int, now_ist: datetime | None = None) -> AccountabilityState
```

**Deterministic thresholds** — put these in `app/config/settings.py` so they are tunable without code edits:

| Setting | Default | Used for |
|---|---|---|
| `ACC_DAY_ROLLOVER_HOUR` | `2` | the accountability day ends at 02:00 IST (Q2) |
| `ACC_REPEATED_MISS_WINDOW_DAYS` | `14` | window for `repeated_miss` |
| `ACC_REPEATED_MISS_COUNT` | `3` | ≥ N misses in window → event |
| `ACC_SKIP_WARN_COUNT` | `3` | ≥ N skips in 30 d → friction warning + `repeated_skip` |
| `ACC_DEADLINE_WARN_DAYS` | `3` | `deadline_approaching` |
| `ACC_GOAL_STALL_DAYS` | `10` | `goal_stalled` |
| `ACC_NO_CHECKIN_HOURS` | `36` | `no_checkin` (matches today's anti-ghosting) |
| `ACC_STREAK_MILESTONES` | `"3,7,14,30,60,100"` | `streak_milestone` |
| `ACC_MAX_PROACTIVE_PER_DAY` | `3` | rate limit (Q4) |
| `ACC_QUIET_HOURS` | `"22:30-07:00"` | no pushes in this window |

`app/accountability/events.py`:

```python
def detect_events(user_id: int, state: AccountabilityState) -> list[dict]
def persist_events(user_id: int, events: list[dict]) -> int   # INSERT OR IGNORE on dedupe_key
def get_new_events(user_id: int, limit: int = 20) -> list[dict]
def mark_handled(event_ids: list[int]) -> None
```

`dedupe_key` format: `f"{event_type}:{subject_id}:{scope}"` where `scope` is the day (`2026-08-25`) for daily events or the milestone value for streaks. The `UNIQUE(user_id, dedupe_key)` constraint makes re-running the detector free of duplicates.

---

## 8. AI Integration & Context Strategy

### 8.1 The State Packet

`app/accountability/context_packet.py`

```python
def build_state_packet(user_id: int, state: AccountabilityState,
                       max_tokens: int = 450) -> str
```

Renders `AccountabilityState` as a **compact, fixed-shape block**. Target ≤ 450 tokens; degrade by dropping lowest-priority sections in this order: `completed_goals_recent` → `streaks` (keep top 2) → `upcoming_deadlines` (keep 2) → `overdue` (keep 3).

Example output:

```
[ACCOUNTABILITY STATE | 2026-08-25 Mon]
TODAY 2/5 done | 7d compliance 68%
DUE NOW: Gym 07:00 (pending, streak 12) | Read 30m (pending) | Journal (pending)
DONE TODAY: Standup | Water 3L
SKIPPED TODAY: Yoga (rest_day, streak frozen at 6)
MISSED YESTERDAY: Gym
REPEATED MISS (14d): Gym x4
REPEATED SKIP (30d): Yoga x5 - the commitment may be wrong, ask
STREAKS: Water 21d | Standup 9d
DEADLINES: "Ship portfolio" in 3d (40%) | "Tax filing" in 6d
STALLED: "Learn Rust" no activity 12d
UNVERIFIED: Read 30m (2026-08-23) - never confirmed, do NOT assume
LAST CHECK-IN: 5h ago
```

### 8.2 Mandatory mentor rules (append to `BASE_PROMPT`)

```
ACCOUNTABILITY RULES:
- [ACCOUNTABILITY STATE] is ground truth. Never contradict it.
- Never infer completion from conversation. Only 'DONE TODAY' means done.
- Items marked UNVERIFIED are unknown. Ask; do not congratulate or accuse.
- 'skipped' is a deliberate choice, not a failure. The streak is frozen, not lost.
  Say so. Only push back if it shows under REPEATED SKIP.
- You may PROPOSE marking something done, never assert it. To propose, emit
  [CONFIRM_DONE]{"instance_id": N}[/CONFIRM_DONE] and the user gets a tap-to-confirm
  card. You have no other way to change a status.
- Do not restate the whole state back to the user. Reference at most 1-2 items.
```

**Propose-only enforcement (decision Q5)** is structural, not just prompt text: no LLM code path is wired to `record_status`, and P10 adds a source-scan test proving it. The `[CONFIRM_DONE]` marker is parsed by the stream handler into an action card; the write happens only when the user taps it, with `recorded_by='user'`.

### 8.3 Where it plugs in

- `/stream/chat` — packet replaces the tasks/goals prose in `format_memories_for_prompt`.
- Proactive scheduler — packet + the triggering event is the *only* context sent.
- `CognitiveAnalyzer` — receives `compliance_7d` and `repeated_failures` count so protocol selection (`enforcement`/`standard`/`recovery`) becomes largely deterministic.

**Protocol selection becomes rule-first, LLM-fallback:**

| Condition | Protocol |
|---|---|
| `compliance_7d < 0.4` **and** `len(repeated_failures) >= 1` | `enforcement` |
| Cognitive analyzer reports high emotional intensity / distress | `recovery` (always wins) |
| otherwise | `standard` |

---

## 9. Token Optimisation Plan

**Policy (decision Q9): there is no hard per-turn token ceiling.** A turn is allowed to be large when the context genuinely earns it. What this plan bans is **waste** — the same bytes sent twice, prose that says what a table could, and a "cache" that never hits. Every change below removes waste; none of them cap usefulness.

| Change | Mechanism | Expected effect |
|---|---|---|
| **Remove double history** (D1) | Delete the `[RECENT CONVERSATION]` block from `generate_dynamic_prompt`; keep only the real `chat_history` messages parameter. | **~40–50 % cut** on the per-turn variable cost, with **zero** information loss. Do this first. |
| **Stop deleting messages** (D2) | `delete_old_messages` → `UPDATE chat_messages SET archived = 1`. | Restores recoverable context. |
| **Token-aware history window** | New `select_history(session_hash, token_budget)`: walk backwards from newest, accumulate until budget. Use `litellm.token_counter` (already a dependency). Default budget `HISTORY_TOKEN_BUDGET = 2500` (≈ 30–40 turns, vs. today's blind 10). Raise it freely — it is a knob, not a limit. | Better recall **at similar or lower** total cost, because D1's savings pay for it. |
| **Make the prefix actually static** (D3) | Move `[TEMPORAL]`, `[ACCOUNTABILITY STATE]`, protocol, cognitive state, directives **below** a `=== VOLATILE ===` marker. Identity/profile/style stay above and never change within a day. | Real provider prefix-cache hits on the ~1 200-token identity block. |
| **Prose → structured** | Accountability facts move from paragraphs to the terse packet. | ~600–900 tokens → ~400, and more reliable parsing by the model. |
| **Cap semantic recall** | `retrieve_relevant_context(k=3)` → keep `k=3` but drop results below a similarity floor and truncate each to 240 chars. | Removes low-value noise. |
| **Skip the analyzer call more often** | Extend the `MAX_SIMPLE_WORDS = 6` fast path with a deterministic protocol decision (§8.3); only call the LLM analyzer when the message is ≥ 7 words *and* emotionally ambiguous. | Removes one LLM round-trip on many turns. |

**Guardrail — detect waste, not volume.** `tests/test_token_budget.py` asserts:
1. **No duplication** — no block of ≥ 40 characters appears twice in the assembled prompt. *(hard fail)*
2. **Cache stability** — everything above `=== VOLATILE` is byte-identical across two builds an hour apart. *(hard fail)*
3. **Budget attribution** — the composition is logged per section (`identity`, `packet`, `semantic`, `history`, `volatile`) so growth is always traceable to a section. *(informational)*
4. **Soft regression alarm** — the fixture's total is compared against `docs/token_baseline.json`; a **> 40 % jump** fails the test **with a message telling you to accept the new baseline if it was intentional**. This flags accidental bloat without ever blocking a deliberate increase.

---

## 10. Notifications & Background Jobs

**New scheduler:** `app/scheduler/accountability_scheduler.py` (same `asyncio` loop shape as the existing five). Interval **300 s**.

Per tick, per user:
1. `materialize_day(user_id, accountability_day(now))`
2. `close_expired_instances(user_id, now)` — only past the **02:00 rollover** → `missed` / `unknown`
3. `state = compute_state(user_id)`
4. `events = detect_events(user_id, state)` → `persist_events`
5. `dispatch(events)`
6. once per day, refresh the derived focus-profile metrics (P12)

**Dispatch policy** — this is where token spend is controlled:

| Severity | Action | LLM? |
|---|---|---|
| 3 (info) — `due_today`, `streak_milestone` | Templated push only | ❌ No |
| 2 (normal) — `deadline_approaching`, `overdue_instance`, `repeated_skip` | Templated push, escalate on 2nd occurrence | ❌ No |
| 1 (critical) — `repeated_miss`, `goal_stalled`, `no_checkin`, `streak_broken` | Generate a mentor message via LLM using *packet + event only*, write to `main_chat_{user_id}`, push | ✅ Yes |

**Rate limiting:** at most `ACC_MAX_PROACTIVE_PER_DAY` (default 3) dispatches/day/user; none during `ACC_QUIET_HOURS`; suppressed events are marked `status='suppressed'`, not dropped.

**Reuse existing delivery:** `task_service.get_push_subscriptions(user_id)` + `pywebpush.webpush`. Extend the payload with `{"tag": event_type}` so the service worker collapses duplicates — [frontend/public/sw.js](frontend/public/sw.js) already forwards `event.data.json()` to `showNotification`.

**Existing schedulers to adjust:**
- `task_scheduler.py` — **stop** setting `is_completed=1`; set `notified_at` + `status='awaiting_confirmation'` instead (**D4**).
- `proactive_intervention_scheduler.py` — hand `no_checkin` / anti-ghosting over to the new scheduler to avoid double-nudging; keep the daily briefing but feed it the packet.

---

## 11. Files Likely to Change

**New**

| File | Purpose |
|---|---|
| `app/accountability/__init__.py` | package |
| `app/accountability/models.py` | dataclasses + status enums |
| `app/accountability/store.py` | all SQL for the 3 new tables |
| `app/accountability/schedule.py` | `schedule_json` DSL → "does it fire on this date?" |
| `app/accountability/tracker.py` | materialise / day view / record / close |
| `app/accountability/engine.py` | `compute_state` |
| `app/accountability/events.py` | detect / persist / dispatch-queue |
| `app/accountability/context_packet.py` | `build_state_packet` |
| `app/accountability/profile_metrics.py` | deterministic focus-profile metrics (P12) |
| `app/accountability/cron_migration.py` | one-shot `cron_expression` → `schedule_json` (P1) |
| `app/routers/tracker_router.py` | `/api/tracker/*` |
| `app/scheduler/accountability_scheduler.py` | the 300 s loop |
| `app/utils/tokens.py` | `count_tokens` wrapper |
| `docs/token_baseline.json` | soft token-regression baseline |
| `tests/test_schedule.py`, `test_tracker.py`, `test_engine.py`, `test_events.py`, `test_context_packet.py`, `test_token_budget.py`, `test_message_actions.py`, `test_profile_metrics.py` | |

**Modified**

| File | Change |
|---|---|
| [app/memory/memory_manager.py](app/memory/memory_manager.py) | new tables in `_init_db()`, `_safe_add_column` helper, `delete_old_messages` → archive, `select_history`, **`get_session_history` returns `id`**, **`update_message_status` keyed by `message_id`** |
| [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py) | remove duplicate history, add `=== VOLATILE ===` split, inject packet, accountability rules |
| [app/memory/memory_retriever.py](app/memory/memory_retriever.py) | drop tasks/goals prose, fix `"current"` bug, fix `%` bug |
| [app/main.py](app/main.py) | mount `tracker_router`, start new scheduler, token-aware history, pass packet, `/api/messages/status` by id, parse `[CONFIRM_DONE]` |
| [app/config/settings.py](app/config/settings.py) | `ACC_*` + `HISTORY_TOKEN_BUDGET` + feature flags |
| [app/scheduler/task_scheduler.py](app/scheduler/task_scheduler.py) | stop false completion |
| [app/scheduler/summarization_scheduler.py](app/scheduler/summarization_scheduler.py) | archive instead of delete |
| [app/services/cognitive_analyzer.py](app/services/cognitive_analyzer.py) | rule-first protocol |
| [app/services/reflection_agent.py](app/services/reflection_agent.py) | reflection prompt emits the fields the profile actually stores (P12) |
| [app/routers/mentor_authority_router.py](app/routers/mentor_authority_router.py) | directives create a `commitment` |
| [frontend/src/types/index.ts](frontend/src/types/index.ts) | add `id` to `Message`, tracker types (**types only — no UI work**) |
| [frontend/src/App.tsx](frontend/src/App.tsx) | **P11 only:** send `message_id` instead of `message_index`, check the response |

---

# PHASES

> Each phase below is self-contained. Read *Do*, *Contract*, *Acceptance*, *Test*, then implement. Stop at the end of the phase and update §0.

---

## ☑ P0 — Baseline, DB backup & test harness

**Why:** every later phase mutates a live SQLite file with real user data. Get a safety net first.

**Do**
1. Add `scripts/backup_db.py` — copies `app/db/memories.db` to `app/db/backups/memories_<UTC timestamp>.db` using `sqlite3.Connection.backup()` (safe while the app runs). Print the path.
2. Run it once. Confirm the backup file exists and is non-zero.
3. In [tests/conftest.py](tests/conftest.py), add a `temp_db` fixture: `tmp_path / "test.db"`, instantiate `MemoryManager(db_path=str(...))` so `_init_db()` builds a fresh schema, yield it. Add a `frozen_now` fixture returning a fixed IST `datetime(2026, 8, 25, 9, 0)`.
4. Add `requirements-dev.txt` entry for `freezegun` **only if** it is not already present — otherwise pass `now_ist` explicitly everywhere and skip the dep.
5. **Record the token baseline.** Write `docs/token_baseline.json` containing the current assembled-prompt token count for a standard fixture user. This is the reference for the §9 soft regression alarm. Format: `{"standard_fixture_tokens": 3820, "recorded": "2026-08-25", "note": "pre-P8 baseline"}`.
6. Run `python -m pytest -q`.

**Acceptance**
- `python -m pytest -q` passes with the same or greater test count than before.
- A backup file exists under `app/db/backups/`.
- The `temp_db` fixture creates a DB with the existing tables and never touches `app/db/memories.db`.
- `docs/token_baseline.json` exists with a non-zero count.

**Test:** `tests/test_conftest_fixtures.py::test_temp_db_is_isolated` — asserts `memory_manager.db_path != "app/db/memories.db"` and that `chat_sessions` exists.

**Rollback:** delete the new files.

---

## ☑ P1 — Schema + safe migrations (incl. cron → commitments)

**Why:** everything else needs the tables.

**Do**
1. In [app/memory/memory_manager.py](app/memory/memory_manager.py), add a private helper next to `_init_db`:
   ```python
   def _safe_add_column(self, conn, table: str, column: str, ddl: str):
       try:
           conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
       except sqlite3.OperationalError:
           pass  # column already exists
   ```
   Replace the existing ad-hoc `try/except` ALTER blocks with calls to it (behaviour-preserving cleanup).
2. Add the three `CREATE TABLE IF NOT EXISTS` statements from §5.1–5.3 plus their indexes, inside `_init_db()`.
3. Add the additive columns from §5.4 via `_safe_add_column`.
4. Add a one-time backfill, guarded so it runs at most once (write a row into `user_profiles` or a tiny `schema_meta` table):
   - `user_goals.progress_pct = CAST(ROUND(progress * 100) AS INTEGER)` **where** `progress <= 1.0`, else `CAST(progress AS INTEGER)`.
   - `user_goals.last_activity_at = COALESCE(updated_at, created_at)`.
   - `scheduled_tasks.status = CASE WHEN is_completed = 1 THEN 'done' ELSE 'pending' END`.
5. **Cron migration (decision Q6).** Create `app/accountability/cron_migration.py`:
   ```python
   def cron_to_schedule(expr: str) -> tuple[dict, str] | None:
       """5-field cron 'm h dom mon dow' -> ({schedule_json}, 'HH:MM').
          Returns None if the expression cannot be represented."""

   def migrate_cron_tasks(user_id: int | None = None, dry_run: bool = False) -> dict:
       """For every scheduled_tasks row with a non-empty cron_expression and a
          NULL migrated_commitment_id: create a commitment, then stamp
          migrated_commitment_id so it is never migrated twice.
          Returns {'migrated': n, 'skipped': n, 'unparseable': [...]}"""
   ```
   Mapping rules (no `croniter` dependency — hand-parse the 5 fields):

   | cron pattern | → `schedule_json` |
   |---|---|
   | `m h * * *` | `{"freq":"daily"}` |
   | `m h * * 1-5` | `{"freq":"weekdays"}` |
   | `m h * * 1,3,5` | `{"freq":"weekly","days":[0,2,4]}` |
   | `m h D * *` | `{"freq":"monthly","day_of_month":D}` |
   | anything else | unparseable → leave the task untouched, log it, list it in the report |

   **Day-of-week conversion is the trap:** cron uses `0`=Sunday, our DSL uses `0`=Monday. Convert with `(cron_dow + 6) % 7`. Write a test for exactly this.
   `time_of_day = f"{int(h):02d}:{int(m):02d}"`. Ranges/steps (`*/2`, `1-5` outside the weekday case) count as unparseable — do not guess.
   The migrated commitment gets `kind='habit'`, `source='user'`, `start_date=today`, `title`/`description` copied from the task.
   Run it once from `_init_db()` behind the same one-time guard, and expose it as `python -m app.accountability.cron_migration --dry-run` for inspection first.

**Contract:** existing reads must be unaffected. Do **not** drop or rename any column. The original `scheduled_tasks` rows are **kept** — migration is additive, never destructive.

**Acceptance**
- Starting the app twice in a row produces no errors, no duplicate tables, and **no duplicate commitments** from the migration.
- `PRAGMA table_info(commitments)` returns all 20 columns.
- `progress_pct` is `0–100` for every existing goal.
- `--dry-run` prints a report and writes nothing.
- All P0 tests still pass.

**Test:** `tests/test_migrations.py` — build a `temp_db`, insert a legacy goal with `progress=0.5`, re-run `_init_db()`, assert `progress_pct == 50` and that a second `_init_db()` call is a no-op. Plus `tests/test_cron_migration.py` — one case per cron pattern in the table above, the Sunday→Monday index conversion, an unparseable expression, and double-run idempotency. ~10 tests.

**Rollback:** restore the P0 backup.

---

## ☑ P2 — Accountability store (repository layer)

**Why:** isolate SQL so later phases contain zero raw queries.

**Do**
1. Create `app/accountability/__init__.py`.
2. Create `app/accountability/models.py`:
   ```python
   class InstanceStatus(str, Enum):
       PENDING = "pending"; DONE = "done"; SKIPPED = "skipped"
       MISSED = "missed";  UNKNOWN = "unknown"

   class CommitmentKind(str, Enum):
       HABIT = "habit"; TASK = "task"; DIRECTIVE = "directive"

   @dataclass
   class Commitment: ...
   @dataclass
   class CommitmentInstance: ...
   @dataclass
   class AccountabilityState: ...   # fields exactly as in §7
   ```
3. Create `app/accountability/store.py` — mirror `MemoryManager`'s connection style (`DB_PATH = "app/db/memories.db"`, module-level default, every function takes an optional `db_path`). Functions:
   ```
   create_commitment(...) -> int
   update_commitment(commitment_id, **fields) -> None
   get_commitment(commitment_id) -> dict | None
   list_active_commitments(user_id) -> list[dict]
   deactivate_commitment(commitment_id) -> None

   upsert_instance(commitment_id, user_id, due_date, due_time) -> int   # INSERT OR IGNORE
   get_instance(instance_id) -> dict | None
   list_instances(user_id, start_date, end_date, statuses=None) -> list[dict]
   set_instance_status(instance_id, status, note, recorded_by, completed_at) -> None
   mark_instance_notified(instance_id) -> None

   insert_events(user_id, events) -> int     # INSERT OR IGNORE on dedupe_key
   list_events(user_id, status='new', limit=20) -> list[dict]
   set_events_status(event_ids, status) -> None
   count_dispatched_today(user_id) -> int
   ```

**Contract:** no LLM imports, no `app.main` import, no scheduler import. `store.py` depends only on `sqlite3`, `json`, `datetime`, `app.utils.logger`.

**Acceptance**
- `python -c "import app.accountability.store"` succeeds.
- Every function has a type hint and wraps SQL in `try/except` + `logger.error`, matching existing style.
- `upsert_instance` called twice with identical args creates exactly one row.

**Test:** `tests/test_store.py` — 8 tests covering create/read/update/list for each table, the `INSERT OR IGNORE` idempotency of `upsert_instance`, and `dedupe_key` uniqueness for events.

---

## ☑ P3 — Daily tracker

**Do**
1. Create `app/accountability/schedule.py`:
   ```python
   def fires_on(schedule_json: str, day: date, start_date: date,
                end_date: date | None) -> bool
   def next_occurrence(schedule_json: str, after: date, ...) -> date | None
   ```
   Implement the six `freq` values from §5.1. `n_per_week` → `fires_on` returns `False` (those instances are created on demand, not pre-materialised). Unknown `freq` → `False` + `logger.warning`.
2. Create `app/accountability/tracker.py` with the five functions from §6, including `accountability_day()`.
3. `record_status` must:
   - reject a status not in `{done, skipped, missed, pending}` with `ValueError`;
   - refuse `recorded_by='system'` for `done` (log + raise) — enforces requirement #7;
   - refuse `status='skipped'` unless `skip_confirmed=True` **and** `skip_reason` is non-empty (§6.1);
   - recompute streaks per the §6 rule;
   - be idempotent (recording `done` twice must not double-count the streak — compare against `last_completed_on`).
4. Add `get_skip_intent(instance_id) -> dict` returning the §6.1 friction payload. Pure DB reads, no LLM.
5. `close_expired_instances` decides `missed` vs `unknown` purely on `notified_at IS NULL`, and only acts on instances whose accountability day has passed the **02:00 rollover**.
6. `accountability_day()` is the single source of truth for "what day is it". Every other module calls it — never `date.today()`.

**Acceptance**
- `fires_on('{"freq":"weekly","days":[0,2,4]}', ...)` is `True` for a Monday/Wednesday/Friday and `False` otherwise (`0`=Monday).
- `accountability_day(datetime(2026,8,26,1,30))` returns `'2026-08-25'`; at `02:00` it returns `'2026-08-26'`.
- An instance completed at 01:30 AM counts for the previous day.
- `materialize_day` run twice for the same day creates rows only once.
- `record_status(status='skipped')` without confirmation raises; with `skip_confirmed=True` and a reason it succeeds and leaves `current_streak` unchanged.
- Marking `done` → `skipped` → `done` leaves `current_streak` correct, not inflated.

**Test:** `tests/test_schedule.py` (~10 cases, one per `freq` incl. boundaries at `start_date`/`end_date`) and `tests/test_tracker.py` (~14 cases: materialise idempotency, each status transition, the 02:00 rollover boundary in both directions, streak increment/break/freeze, `unknown` vs `missed`, the `system`-cannot-mark-done rule, the skip-confirmation requirement).

---

## ☑ P4 — Tracker API + status recording

**Do**
1. Create `app/routers/tracker_router.py`, `APIRouter(prefix="/api/tracker", tags=["tracker"])`:

   | Method | Path | Body / Query | Returns |
   |---|---|---|---|
   | GET | `/day` | `user_id`, `date?` (default `accountability_day()`) | `get_day_view(...)` |
   | GET | `/week` | `user_id`, `start?` | 7 × day counts, for a heatmap |
   | POST | `/instances/{instance_id}/skip-intent` | — | friction payload (§6.1), **writes nothing** |
   | POST | `/instances/{instance_id}/status` | `{status, note?, skip_reason?, confirmed?}` | updated instance |
   | GET | `/commitments` | `user_id`, `include_inactive?` | list |
   | POST | `/commitments` | `{user_id,title,kind,schedule_json,time_of_day?,goal_id?,deadline_date?,priority?}` | `{id}` |
   | PUT | `/commitments/{id}` | partial | `{status:"ok"}` |
   | DELETE | `/commitments/{id}` | — | soft-deactivate, **never** hard delete |
   | GET | `/state` | `user_id` | `AccountabilityState` as JSON (stub until P5) |

2. Pydantic request models mirroring the existing routers' style.
3. `POST /instances/{id}/status` forces `recorded_by="user"`. There is no API path that lets a client or the LLM mark something `done` on the user's behalf.
4. `status="skipped"` requires `confirmed=true` **and** a non-empty `skip_reason`; otherwise return **409** with the `skip-intent` payload in the body, so a caller that skipped the friction step gets told exactly what to show.
5. Mount in [app/main.py](app/main.py) next to the other `include_router` calls.
6. Add the request/response types to [frontend/src/types/index.ts](frontend/src/types/index.ts). **No UI work — backend only (decision Q7).**

**Acceptance**
- `uvicorn app.main:app` starts; `/docs` lists all 9 endpoints.
- `POST /api/tracker/instances/1/status {"status":"done"}` flips the row and bumps the streak.
- `{"status":"skipped"}` without `confirmed` → 409 + friction payload; with `confirmed` + reason → 200 and the streak is unchanged.
- Invalid status → HTTP 422 or 400 with a clear message, never a 500.

**Test:** `tests/test_tracker_router.py` using `fastapi.testclient.TestClient` against a `temp_db`-patched app — happy path per endpoint, the 409 skip-without-confirmation case, and 3 validation-failure cases.

---

## ☑ P5 — Accountability engine

**Do**
1. Create `app/accountability/engine.py` with `compute_state(user_id, now_ist=None) -> AccountabilityState`.
2. Add the `ACC_*` settings from §7 to [app/config/settings.py](app/config/settings.py).
3. Implement each field with a single indexed query; **no LLM, no network, no `import app.services`.**
4. `compliance_7d = done / (done + missed)` over the last 7 days; `skipped` and `unknown` are excluded from **both** numerator and denominator. If the denominator is 0, return `None` (not `1.0` — absence of data is not success).
5. `last_checkin_hours` — read the newest `chat_messages.created_at` where `role='user'` for the user's sessions. **This also fixes D6**: expose it as `store.get_last_user_message_at(user_id)` and have [app/memory/memory_retriever.py](app/memory/memory_retriever.py) call it instead of `get_session_history("current", limit=2)`.

**Acceptance**
- `compute_state` on an empty DB returns a fully-populated state with empty lists and `compliance_7d is None` — no exceptions.
- `grep -n "llm\|litellm\|router" app/accountability/engine.py` returns nothing.
- Runs in < 50 ms on a DB with 1 000 instances.

**Test:** `tests/test_engine.py` — seed a `temp_db` with a deterministic 14-day fixture, then assert exact values for `due_today`, `missed_yesterday`, `repeated_failures`, `compliance_7d`, `upcoming_deadlines`, `stalled_goals`, and the `compliance_7d is None` empty case. ~12 tests.

---

## ☑ P6 — Event detection + dedup

**Do**
1. Create `app/accountability/events.py` with the four functions from §7.
2. Implement one small pure function per event type: `_detect_repeated_miss(state) -> list[dict]`, etc. Each returns dicts of shape `{event_type, severity, subject_type, subject_id, payload, dedupe_key}`.
3. `persist_events` → `store.insert_events` (`INSERT OR IGNORE`). Log how many were new vs. deduped.
4. Do **not** send anything here. Detection and dispatch are separate (dispatch is P9).

**Acceptance**
- Running `detect_events` → `persist_events` three times in a row inserts rows only on the first call.
- Every event type from §5.3 has a detector and at least one test.
- `severity` matches the dispatch table in §10.

**Test:** `tests/test_events.py` — one test per event type asserting it fires exactly at the threshold and not one below it (e.g. 2 misses → no event, 3 misses → event), plus a dedup test. ~13 tests.

---

## ☑ P7 — Compact state packet + token accounting

**Do**
1. Create `app/accountability/context_packet.py` with `build_state_packet(user_id, state, max_tokens=450) -> str` producing exactly the §8.1 shape.
2. Add `app/utils/tokens.py`:
   ```python
   def count_tokens(text: str, model: str | None = None) -> int
   def section_report(sections: dict[str, str]) -> dict[str, int]
   ```
   `count_tokens` wraps `litellm.token_counter` (already installed) in `try/except` and falls back to `len(text) // 4`. `section_report` returns a per-section token map for the §9 attribution log.
3. Implement the degradation ladder from §8.1. Never truncate mid-line — drop whole sections.
4. Add `HISTORY_TOKEN_BUDGET: int = 2500` and `STATE_PACKET_TOKEN_BUDGET: int = 450` to settings. These are **knobs, not caps** — raising them is a supported action.
5. Omit empty sections entirely — never emit `MISSED YESTERDAY: none`.

**Acceptance**
- A packet built from a heavy fixture (20 commitments, 8 goals) is ≤ `STATE_PACKET_TOKEN_BUDGET`.
- An empty state yields a 2-line packet, not an empty string.
- `UNVERIFIED:` appears whenever any instance has status `unknown`; `SKIPPED TODAY:` shows the frozen streak value.
- `section_report` sums to the same total as `count_tokens` on the joined text (±2 %).

**Test:** `tests/test_context_packet.py` — packet budget under light/medium/heavy fixtures, degradation order, `unknown` surfacing, skip rendering, and empty-section omission. ~9 tests.

---

## ☑ P8 — Prompt/context refactor (the token-quality fix)

**Why:** this phase alone should recover the lost output quality **and** reduce cost. Do the sub-steps in order and measure after each.

**Do**
1. **Remove the duplicate history (D1).** Delete the `if per_chat_history:` `[RECENT CONVERSATION]` block from [app/prompts/dynamic_prompt.py](app/prompts/dynamic_prompt.py). The `chat_history` argument passed to `llm_router.get_response_stream` in [app/main.py](app/main.py) already delivers those turns as real messages. Keep the `per_chat_history` parameter in the signature (unused) so nothing breaks, or remove it from both call sites — but not one of them.
2. **Stop deleting messages (D2).** In [app/memory/memory_manager.py](app/memory/memory_manager.py), change `delete_old_messages` to `UPDATE chat_messages SET archived = 1 WHERE ...` and rename it `archive_old_messages` (keep a thin `delete_old_messages` alias calling it, so [app/scheduler/summarization_scheduler.py](app/scheduler/summarization_scheduler.py) keeps working). Add `archived = 0` to the `WHERE` clause of `get_session_history`.
3. **Token-aware history.** Add `MemoryManager.select_history(session_hash, token_budget)` that walks newest → oldest, accumulating with `count_tokens`, stopping at the budget, and returns chronological order. In [app/main.py](app/main.py) replace `get_session_history(req.session_hash, limit=10)` with `select_history(req.session_hash, settings.HISTORY_TOKEN_BUDGET)`.
4. **Fix the cache order (D3).** Restructure `generate_dynamic_prompt` into two explicit halves separated by a literal `\n=== VOLATILE CONTEXT (changes each turn) ===\n`:
   - **Above:** `BASE_PROMPT` + accountability rules (§8.2) + audit style + life plan + cognitive profile + reflections + adaptive style + **identity memories only** (stable + pattern).
   - **Below:** temporal context, `[ACCOUNTABILITY STATE]` packet, protocol, active directives, routine, semantic memory, web search, session summaries, cognitive state.
5. **Slim the retriever.** In [app/memory/memory_retriever.py](app/memory/memory_retriever.py): remove the tasks/goals/summaries prose (now in the packet), **fix D6** (use `store.get_last_user_message_at`), **fix D7** (read `progress_pct`), and move `get_temporal_summary` out of this function so it can be placed in the volatile half.
6. Wire `compute_state` + `build_state_packet` into `/stream/chat`, guarded by a new setting `ACC_ENABLED: bool = True`.
7. Log the per-section token report (§9 guardrail 3) at INFO on every turn: `prompt tokens: identity=1180 packet=390 semantic=210 history=2100 volatile=340 total=4220`.

**Acceptance**
- No block of ≥ 40 characters appears twice in the assembled prompt.
- **Waste is down, not volume:** the *identity + packet + semantic* portion drops ≥ 25 % vs. the P0 baseline. The total may go **up** if history recall increased — that is acceptable and expected.
- Effective conversation recall increases from 10 messages to ≥ 25 for typical turns.
- The per-section token line appears in the logs on every chat turn.
- Manual smoke: send 3 chat messages, confirm the mentor references a real accountability item and does not claim anything was done that wasn't.

**Test:** `tests/test_token_budget.py`
- `test_no_duplicate_history_block` — `"[RECENT CONVERSATION]" not in prompt`.
- `test_no_repeated_blocks` — no 40-char window occurs twice. *(hard fail)*
- `test_static_prefix_is_stable` — build the prompt twice, 1 hour apart (injected clock); everything above `=== VOLATILE` must be byte-identical. *(hard fail)*
- `test_history_respects_token_budget`.
- `test_section_report_sums_to_total`.
- `test_soft_regression_alarm` — compares against `docs/token_baseline.json`; fails only on a **> 40 %** jump, and the failure message says how to accept a new baseline. *(soft)*
- `test_archive_not_delete` — after `archive_old_messages`, `SELECT COUNT(*)` is unchanged but `get_session_history` returns fewer rows.

**Rollback:** `ACC_ENABLED=False` restores the old context path; keep the old assembly behind the flag until P10 signs off.

---

## ☑ P9 — Proactive mentoring scheduler v2

**Do**
1. Create `app/scheduler/accountability_scheduler.py` with `start_accountability_scheduler()` returning an `asyncio.Task`, matching the shape of [app/scheduler/routine_scheduler.py](app/scheduler/routine_scheduler.py). Interval 300 s. Wrap the whole tick body in `try/except` so one bad user never kills the loop.
2. Implement the 5-step tick from §10.
3. Implement `dispatch(user_id, events)` with the severity table, `ACC_MAX_PROACTIVE_PER_DAY` cap, and `ACC_QUIET_HOURS` suppression. Severity-1 events call the LLM with **only** `build_state_packet(...)` + the event payload — never the conversation history.
4. Reuse the existing push path: `task_service.get_push_subscriptions(user_id)` + `pywebpush.webpush`, adding `"tag": event_type` to the JSON payload.
5. **Fix D4:** in [app/scheduler/task_scheduler.py](app/scheduler/task_scheduler.py), replace `update_task_status(task_id, 1)` with `mark_notified(task_id)` → sets `notified_at = now`, `status = 'awaiting_confirmation'`, leaves `is_completed = 0`.
6. Move the anti-ghosting branch out of [app/scheduler/proactive_intervention_scheduler.py](app/scheduler/proactive_intervention_scheduler.py) — it is now the `no_checkin` event. Leave the daily briefing there but pass it the packet.
7. Register the new scheduler in the `lifespan` handler in [app/main.py](app/main.py), including cancellation on shutdown.

**Acceptance**
- App starts, logs `Background accountability scheduler started.`, and shuts down cleanly with no `Task was destroyed but it is pending` warnings.
- With `ACC_MAX_PROACTIVE_PER_DAY=1` and 5 critical events, exactly 1 push is sent and 4 events become `suppressed`.
- During quiet hours, 0 pushes are sent and no events are marked `handled`.
- A due task reminder no longer marks the task complete.

**Test:** `tests/test_accountability_scheduler.py` — monkeypatch `webpush` and `llm_router` with mocks (follow the `sys.modules` faking pattern already used in [tests/test_backend.py](tests/test_backend.py)), then assert dispatch counts, rate-limit behaviour, quiet-hours suppression, and that severity-3 events never invoke the LLM mock. ~8 tests.

---

## ☑ P10 — Reliability guardrails, flags & full test pass

**Do**
1. **Directives become commitments.** In [app/routers/mentor_authority_router.py](app/routers/mentor_authority_router.py), `create_directive` also creates a `commitment` with `kind='directive'`, `source='mentor'`, `schedule_json='{"freq":"once"}'`. `verify_directive` records the *instance* status. The mentor can propose; only the user can confirm `done`.
2. **Rule-first protocol.** In [app/services/cognitive_analyzer.py](app/services/cognitive_analyzer.py), apply §8.3 before the LLM call; keep the LLM only for emotional intensity / mode. Extend the `MAX_SIMPLE_WORDS` fast path.
3. **Feature flags** in [app/config/settings.py](app/config/settings.py): `ACC_ENABLED`, `ACC_PROACTIVE_ENABLED`, `ACC_PACKET_IN_PROMPT`, `ACC_LEGACY_CONTEXT_FALLBACK`. Default all `True` except the legacy fallback.
4. **`[CONFIRM_DONE]` propose-only flow (decision Q5).** In the `/stream/chat` `event_generator`, parse `[CONFIRM_DONE]{"instance_id":N}[/CONFIRM_DONE]` out of the model output, strip it from the visible text, and emit it as a `[CONFIRM_ACTION] {...}` stream event stored on the message. Confirming it calls the normal `POST /api/tracker/instances/{id}/status` with `recorded_by='user'`. **No server-side auto-write.** Reuse the `task_proposal` persistence pattern so P11's stable-id fix covers this card too.
5. **Assumption guard.** Add `tests/test_reliability.py` asserting that `build_state_packet` never labels an `unknown` or `pending` instance as done, and that no code path outside `tracker.record_status` writes `status='done'` — implement as a `grep`-style source scan test over `app/`, with `app/accountability/tracker.py` as the only allowed match.
6. Remove the legacy context assembly path once the flags have been on for a full manual soak.
7. Run the full suite + a manual end-to-end checklist:
   - create a daily habit → appears in `/api/tracker/day`
   - mark `done` → streak becomes 1
   - skip → friction prompt appears, reason required, streak freezes (does not reset)
   - ignore a day → status `missed` after the 02:00 rollover (or `unknown` if never notified)
   - 3 misses → `repeated_miss` event → one mentor push
   - mentor emits `[CONFIRM_DONE]` → card appears → tapping it is the only thing that writes `done`
   - chat → mentor references the real state and does not fabricate completion

**Acceptance**
- `python -m pytest -q` fully green.
- The identity + packet + semantic portion for the standard fixture is ≥ 25 % below the P0 baseline; no duplicated blocks remain.
- The source scan finds exactly one writer of `status='done'`.
- Manual checklist passes end to end.
- §0 tracker shows 13/13 and `[████████████████████] 100%`.

---

## ☑ P11 — Fix chat action Add/Dismiss persistence (D10)

**Why:** this is the bug you reported — clicking **Add** or **Dismiss** on an AI-proposed goal/task appears to do nothing, and the card comes back. Independent of everything else; safe to do right after P0.

**What is actually happening** (three stacked faults):
1. The frontend passes a **React array index** (`message_index: index`, [frontend/src/App.tsx](frontend/src/App.tsx#L1196)). The backend indexes into **every row** of the session with no matching window ([app/memory/memory_manager.py](app/memory/memory_manager.py#L586-L595)). `/session/{hash}` loads only the last 100 ([app/main.py](app/main.py#L216)), and `delete_old_messages` prunes the DB to 10 rows while the React array still holds far more — so the index is routinely out of range or points at the **wrong message**.
2. When it is out of range, `if 0 <= message_index < len(rows)` is simply false: the backend writes nothing and **still returns `{"status":"ok"}`**. Total silent failure.
3. `handleApproveActionBridge` only clears the card inside `if (response.ok)` for the *goal-creation* call ([frontend/src/App.tsx](frontend/src/App.tsx#L1242)) — and `add_user_goal` de-duplicates by title, so re-proposing an existing goal can fail the card open.

**Do (backend — the real fix)**
1. In [app/memory/memory_manager.py](app/memory/memory_manager.py), add `id` to the `SELECT` in `get_session_history` and include `"id": row["id"]` in each returned dict. Do the same for any other history read used by `/session/{hash}`.
2. Make `add_chat_message` return `cursor.lastrowid` so streamed messages carry their real id.
3. Replace `update_message_status(session_hash, message_index, ...)` with:
   ```python
   def update_message_status(self, message_id: int, task_status=None,
                             action_bridge_status=None) -> bool:
       """Returns True only if a row was actually updated."""
   ```
   Use `WHERE id = ?`. Return `cursor.rowcount > 0`.
4. **Fix the `action_bridge` dead end:** if `action_bridge` is NULL but a status was requested, write a minimal `{"status": "..."}` object rather than silently skipping — the current `if raw_bridge:` guard makes the status unrecoverable.
5. In [app/main.py](app/main.py), change `MessageStatusUpdateRequest` to accept `message_id: Optional[int]` **and** keep `message_index: Optional[int]` for one release. Resolution order:
   - `message_id` present → use it;
   - else resolve `message_index` against **the same 100-row window `/session/{hash}` serves**, not the whole table.
   Return **404** when no row matched. Never return `ok` for a no-op.
6. Add `GET /api/messages/{message_id}` returning the stored `task_status` / `action_bridge` so a client can verify.

**Do (frontend — 3 lines, the only UI change in this plan)**
7. Add `id?: number` to `Message` in [frontend/src/types/index.ts](frontend/src/types/index.ts).
8. In [frontend/src/App.tsx](frontend/src/App.tsx), have `updateMessageStatusOnServer` send `message_id: currentMessages[index].id` and **check `response.ok`**; on failure, revert the optimistic state change and surface a toast ([frontend/src/components/Toast.tsx](frontend/src/components/Toast.tsx) already exists).
9. In `handleApproveActionBridge`, treat a duplicate-goal response as success — the user's intent was "add it", and it is already there.

**Acceptance**
- Clicking **Dismiss**, hard-refreshing, and reopening the session: the card stays gone.
- Clicking **Add** on a goal that already exists: the card still clears and the goal is not duplicated.
- Updating a non-existent `message_id` returns 404, not 200.
- Works on a session with > 100 messages and on one that has been pruned by the summarizer.

**Test:** `tests/test_message_actions.py`
- `test_update_by_id_persists` — write then read back through `get_session_history`.
- `test_update_unknown_id_returns_false`.
- `test_action_bridge_status_persists_when_column_was_null`.
- `test_index_fallback_matches_session_window` — seed 150 messages, confirm `message_index=5` resolves to the same row the client sees.
- `test_status_survives_archiving` — archive old messages, confirm the surviving row keeps its status.
~7 tests.

---

## ☑ P12 — Focus profile upgrade (D11)

**Why:** the Cognitive/Focus profile shows `"unclassified"` and seed numbers forever. Of its six fields, **three are never written by anything**. The fix is not a bigger LLM prompt — it is to compute what can be computed and only ask the LLM for what genuinely needs judgment.

**Current state**

| Field | Written today? | Used in prompt? | Fix |
|---|---|---|---|
| `mindset` | rarely | ✅ | keep LLM, add to the reflection output schema |
| `coaching_strategy` | sometimes | ✅ | keep LLM |
| `probing_questions` | sometimes | ✅ (only `[0]`) | keep LLM, rotate instead of always using index 0 |
| `capabilities` | **never** | ❌ | **derive** friction points from tracker data; LLM for strengths |
| `cognitive_style` | **never** | ❌ | LLM, added to the output schema; drop `abstraction_level` if it stays meaningless |
| `life_balance` | **never** | ❌ | **derive** from per-category completion rates |

**Do**
1. Create `app/accountability/profile_metrics.py` — pure Python, no LLM:
   ```python
   def compute_life_balance(user_id: int, days: int = 30) -> dict[str, int]
       """Per goal-category completion rate over `days`, scaled 0-100.
          Categories with no data are omitted, NOT defaulted to 70."""

   def compute_friction_points(user_id: int) -> list[str]
       """Derived from repeated_failures + repeated_skip:
          e.g. 'Morning commitments: 4 of last 6 missed'."""

   def compute_consistency(user_id: int) -> dict
       """{'best_time_of_day': '07:00', 'worst_weekday': 'Saturday',
           'avg_streak': 6.2} - all from commitment_instances."""
   ```
2. Fix the reflection prompt in [app/services/reflection_agent.py](app/services/reflection_agent.py): its JSON output schema must list **every** field the profile stores. Today it asks for `coaching_strategy`, `reflection_insights`, `probing_questions`, `deduced_goals` — add `mindset`, `capabilities.strengths`, `capabilities.emerging_skills`, `cognitive_style.problem_solving_style`, `cognitive_style.motivation_profile`. A field the prompt never requests can never be populated.
3. **Merge, never clobber.** `update_cognitive_profile` currently overwrites every column on each call, so one weak LLM response wipes good data. Change it to a field-wise merge: skip empty strings, skip empty lists, skip `"unclassified"`. Machine-derived fields (`life_balance`, `capabilities.friction_points`) are **always** written from `profile_metrics` and are never overwritten by the LLM.
4. Add `last_derived_at` so the UI can distinguish "computed 2 h ago" from "never analysed". Nothing should render as `unclassified` when the real answer is *not enough data yet* — return `null` and let the UI say "needs a few more days".
5. Surface the useful parts in the prompt's **static** half (P8): `mindset`, `coaching_strategy`, top 2 `friction_points`, and the 2 lowest `life_balance` categories. Rotate `probing_questions` by day index instead of always `[0]`.
6. Recompute the derived metrics in the P9 accountability tick, not per chat turn.
7. Add `GET /api/profile/focus` returning the merged profile plus `last_derived_at` and a `data_sufficiency` flag per field.

**Acceptance**
- After 7 days of tracker data, `life_balance` reflects real completion rates and `friction_points` is non-empty.
- With **zero** tracker data, fields return `null` + `data_sufficiency: "insufficient"` — never fake seed numbers.
- A reflection run that returns only `coaching_strategy` leaves every other field intact.
- No field displayed in the UI is permanently `"unclassified"`.

**Test:** `tests/test_profile_metrics.py`
- `test_life_balance_from_completion_rates` — seeded fixture, exact expected numbers.
- `test_empty_data_returns_null_not_defaults`.
- `test_merge_does_not_clobber` — partial LLM response preserves existing fields.
- `test_derived_fields_win_over_llm`.
- `test_probing_question_rotates_by_day`.
~8 tests.

---

## 12. Test Summary

| File | Phase | ~Tests | Covers |
|---|---|---|---|
| `tests/test_conftest_fixtures.py` | P0 | 2 | fixture isolation |
| `tests/test_migrations.py` | P1 | 4 | idempotent `_init_db`, backfill correctness |
| `tests/test_store.py` | P2 | 8 | CRUD + `INSERT OR IGNORE` idempotency |
| `tests/test_schedule.py` | P3 | 10 | every `freq`, date boundaries |
| `tests/test_tracker.py` | P3 | 14 | statuses, streaks, 02:00 rollover, skip confirmation |
| `tests/test_tracker_router.py` | P4 | 12 | all endpoints, 409 skip-without-confirm, validation |
| `tests/test_engine.py` | P5 | 12 | each state field, empty DB, `compliance_7d is None` |
| `tests/test_events.py` | P6 | 14 | threshold-exact firing + dedup |
| `tests/test_context_packet.py` | P7 | 9 | packet budget, degradation order, skip/unknown rendering |
| `tests/test_token_budget.py` | P8 | 7 | no duplication, cache stability, section report, soft alarm, archive-not-delete |
| `tests/test_accountability_scheduler.py` | P9 | 8 | dispatch, rate limit, quiet hours |
| `tests/test_reliability.py` | P10 | 4 | no fabricated completion, single `done` writer |
| `tests/test_cron_migration.py` | P1 | 10 | each cron pattern, Sun→Mon index shift, idempotency |
| `tests/test_message_actions.py` | P11 | 7 | status persists by id, 404 on miss, survives archiving |
| `tests/test_profile_metrics.py` | P12 | 8 | derived life balance, no fake defaults, merge-not-clobber |

**Run:** `python -m pytest -q` (config already in [pytest.ini](pytest.ini), `asyncio_mode = auto`).

---

## 13. Decisions (confirmed — do not re-ask)

| # | Question | **Decision** |
|---|---|---|
| **Q1** | Does `skipped` break a streak or freeze it? | **Freeze** — and skipping must be *deliberate*. A confirm step shows the streak at stake and the recent skip count, and requires a reason before it writes. Repeated skips raise `repeated_skip` so the mentor questions the commitment, not the person. (§6.1) |
| **Q2** | When does `pending` become `missed`? | **02:00 IST the next day**, not end of day. `ACC_DAY_ROLLOVER_HOUR = 2`. Anything logged at 01:30 AM still counts for the previous day. |
| **Q3** | Multi-user? | **Single user.** All new tables still carry `user_id`, so multi-user stays a cheap later change. |
| **Q4** | Max proactive messages per day? | **3**, quiet hours `22:30–07:00`. |
| **Q5** | Can the mentor mark things done? | **Propose only.** It emits `[CONFIRM_DONE]`, the user taps to confirm. No LLM path is wired to `record_status`, and P10 proves it with a source scan. |
| **Q6** | Migrate existing `cron_expression` tasks into `commitments`? | **Yes.** P1 ships `cron_migration.py` with a `--dry-run`. Additive — original rows are kept and stamped so they never migrate twice. |
| **Q7** | Frontend in scope? | **Backend only.** The single exception is the 3-line `message_id` change in P11, without which the bug cannot be fully fixed. |
| **Q8** | Retention for archived `chat_messages`? | **Keep indefinitely**; revisit if the DB exceeds ~500 MB. |
| **Q9** | Prompt-token ceiling per turn? | **No hard ceiling.** Big turns are fine when earned. The tests block **waste** (duplicated blocks, cache-busting) and raise a *soft* alarm on a > 40 % jump vs. `docs/token_baseline.json`, which you can accept. (§9) |
| **Q10** | Rules-first protocol selection? | **Yes** (P10). LLM only for ambiguous emotional signals. |

### Added after review

| # | Item | Decision |
|---|---|---|
| **Q11** | Add/Dismiss on chat action cards does nothing | Root-caused as **D10** — array-index vs. row-ordinal mismatch, plus a silent `200 OK` on a no-op write. Fixed in **P11** via stable message ids. |
| **Q12** | Focus profile is weak | Root-caused as **D11** — 3 of 6 fields are never written by any code path. Fixed in **P12** by *computing* what is computable and only asking the LLM for judgment calls. |

---

## 14. Sequencing note for the executing agent

**Fast track (do these first — immediate, low-risk wins):**
1. **P0** — backup + fixtures + token baseline.
2. **P11** — fixes the Add/Dismiss bug. Independent of the whole rebuild.
3. **P8 steps 1–2 only** — remove the duplicated history block and stop hard-deleting messages. Independent of the new schema, and step 2 is also what makes P11's index fallback reliable.

**Main line:** P1 → P2 → P3 are strictly sequential. After P3:

- **P4** (API) and **P5** (engine) can be done in either order.
- **P6** needs P5. **P7** needs P5. **P8** (full) needs P7. **P9** needs P6.
- **P12** needs P5 (it reads tracker data) and should land before P10's final soak.
- **P10** is last — it removes the legacy fallback path and runs the end-to-end checklist.

```mermaid
flowchart LR
    P0 --> P11
    P0 --> P1 --> P2 --> P3
    P3 --> P4
    P3 --> P5
    P5 --> P6 --> P9
    P5 --> P7 --> P8
    P5 --> P12
    P8 --> P10
    P9 --> P10
    P12 --> P10
    P11 --> P10
```
