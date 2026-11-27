# Leveling System — Design Spec

The owner levels up like an RPG character from real life: habits, tasks, goals and honest
reporting of bad days. This spec is the single source of truth for the backend, the
frontend and the mentor integration. Numbers live in one config module so they can be
rebalanced later without touching logic.

## Principles (non-negotiable)

1. **Code scores, never the LLM.** XP/HP come from deterministic rules over recorded events.
   The LLM may only *propose* or *detect*; every point has a ledger row with a reason.
2. **Ledger + replay.** All changes are rows in `game_ledger`. Level, XP, HP, stats and
   penalty zone are computed by replaying the ledger in order. Rebalancing = change config,
   replay. Rows have a `dedupe_key` so recomputing a source (e.g. an instance whose status
   was corrected from missed → done) *replaces* its row instead of stacking.
3. **Fresh start.** Level 1 on "awakening day" = the day the game profile is first created.
   No backfill: only sources whose accountability day is ≥ awakening day count.
4. **Fair penalties.** Like normal games, a loss is roughly half the size of the matching gain.
   **Levels are never lost.** XP penalties can't push XP below the start of the current level.
5. **Breakdowns are not failures.** They cost HP (condition) but *earn* a little XP for honesty.
   Deliberate skips with a reason are rest, not failure: zero penalty (matches the existing
   "skip freezes the streak" rule).
6. Existing reliability rules still hold: only the user can mark something done.

## Numbers (app/game/config.py)

### Levels
- `xp_to_next(L) = round(100 * L ** 1.5)` → L1→2: 100, L5: 1118, L10: 3162, L20: 8944.
- Ranks by level: 1–9 Initiate, 10–19 Adept, 20–34 Vanguard, 35–49 Warden,
  50–74 Ascendant, 75+ Paragon.

### XP gains
| Source | XP | Notes |
|---|---|---|
| Habit instance done | 10 × priority weight × streak bonus | priority weight: 1→1.5, 2→1.0, 3+→0.7. Streak bonus = 1 + min(streak, 30)/60 (max +50%) |
| Task done | 15 × priority weight | `kind = task` |
| Directive done | 20 × priority weight | `kind = directive` (mentor-issued) |
| Daily clear | +25 | All instances due that day done, at least 2 due |
| Goal progress milestone | +30 each at 25/50/75% | once per milestone per goal |
| Goal completed (boss defeated) | +150 | once per goal |
| Weekly boss | +100 | ≥80% of the week's due instances done (Mon–Sun, accountability days), at least 5 due |
| Breakdown logged / talked through | +10 (Will) | honesty XP |
| Side quest (chat-reported, user-confirmed) | +8 | max 5 per day |
| Recovery quest cleared | +40 | leaving the penalty zone |

Soft daily cap: XP gained beyond 300 in one accountability day counts at 50%.
Inside the penalty zone all XP gains count at 50%.

### XP losses (never below current level start)
| Source | XP |
|---|---|
| Habit/directive missed | −5 × priority weight |
| Task overdue past deadline (once) | −10 × priority weight |

### HP
- `max_hp(L) = 100 + 5 * (L - 1)`. Starts full.
- Gains: daily regen +10 at each new accountability day; each done instance +2
  (+4 if its stat is Vitality); daily clear +10; recovery quest cleared → HP set to 50% of max.
- Losses: missed habit/directive −8; overdue task −10; streak ≥7 broken −5 extra;
  breakdown −15; no chat activity for 3+ days → −5 per further day (cap −15 per gap).
- Skipped with a reason: 0.
- Clamp to [0, max_hp].

### Penalty zone
- Entered when HP reaches 0. While active, XP gains are halved.
- Recovery quest: complete 3 instances (any) after entering. On the 3rd: +40 XP, HP → 50% max,
  zone ends. Levels are untouched.

### Stats (six)
| key | Name | Fed by (category/title keywords, case-insensitive) |
|---|---|---|
| str | Strength | fitness, exercise, gym, workout, run, sport, body, yoga, walk |
| vit | Vitality | health, sleep, nutrition, diet, water, mental, meditat, rest |
| int | Intellect | learn, study, read, course, book, skill, research, code |
| wil | Will | personal, discipline, habit, routine, focus (default for unknown) |
| wlt | Wealth | career, work, job, finance, money, business, project, income |
| cha | Charisma | relationship, social, family, friend, network, people, communicat |

Stat is chosen from the linked goal's `category` first, else the commitment title/description.
Each XP gain is credited to its stat (losses debit the stat XP too, floor 0).
`stat_level = 1 + floor(sqrt(stat_xp / 25))`.

### Titles (achievements, one-time)
First Quest (first done), Daily Clear ×1/×7/×30, Streak 7/30/100 on any habit,
Boss Slayer (first goal completed), Weekly Boss ×4, Risen (cleared penalty zone),
Honest Voice (first breakdown logged), rank titles on each rank-up.

## Data model (SQLite, created in MemoryManager init like the other tables)

```
game_profile(user_id PK, awakened_on TEXT, last_seen_level INT DEFAULT 1,
             mentor_game_voice INT DEFAULT 1, created_at)
game_ledger(id PK, user_id, game_day TEXT, dedupe_key TEXT, source_type TEXT,
            source_id INT NULL, stat TEXT NULL, xp_delta INT, hp_delta INT,
            reason TEXT, meta_json TEXT DEFAULT '{}', created_at,
            UNIQUE(user_id, dedupe_key))
game_breakdowns(id PK, user_id, game_day, source TEXT ('user'|'mentor'),
                intensity INT 1-3, note TEXT, status TEXT ('active'|'dismissed'),
                created_at)
game_titles(user_id, title_key, earned_at, acked INT DEFAULT 0, PRIMARY KEY(user_id, title_key))
game_side_quests(id PK, user_id, game_day, title, stat DEFAULT 'wil',
                 status TEXT ('pending'|'confirmed'|'rejected'), confirmed_day TEXT NULL, created_at)
```
Additions to the first draft: `game_profile.peak_level` (highest level reached; a later correction can
never lower the level, XP then sits at the start of that level), `game_titles.acked` (new-title notice
flag for `/ack`), and the `game_side_quests` table. Virtual replay events (recovery quest) appear in the
log with a string id `recovery:{n}`.

Dedupe keys: `inst:{instance_id}`, `clear:{day}`, `regen:{day}`, `goal_ms:{goal_id}:{pct}`,
`goal_done:{goal_id}`, `weekly:{iso_week}`, `overdue:{commitment_id}`,
`streak_break:{commitment_id}:{day}`, `breakdown:{id}`, `side:{id}`, `recovery:{n}`,
`idle:{day}`.

`sync_*` functions upsert the row for a key (or delete it when the source no longer qualifies,
e.g. a done instance reverted to pending). Penalty-zone and soft-cap effects are applied during
replay, not stored, so they stay consistent after corrections.

## Hooks into existing code
- `tracker.record_status` and `tracker.close_expired_instances` → `game.sync_instance(...)`
  after commit (never inside their transaction; failures are logged, never break tracking).
- Goal progress/status updates (memory_manager goal update paths, goal_review_router) →
  `game.sync_goal(goal_id)`.
- Accountability scheduler daily tick → `game.daily_tick(user_id, day)`: regen, daily clear for
  yesterday, weekly boss on Monday, overdue tasks, idle check.

## API — mounted at `/api/game` (owner-only, same auth as other routers)

`GET /api/game/status`
```json
{ "awakened_on": "2026-11-26", "level": 3, "rank": "Initiate",
  "total_xp": 412, "xp_into_level": 129, "xp_to_next": 520,
  "hp": 74, "max_hp": 110,
  "penalty_zone": { "active": false, "since": null, "recovery_progress": 0, "recovery_goal": 3 },
  "stats": [{ "key": "str", "name": "Strength", "level": 2, "xp": 60, "xp_into_level": 35, "xp_to_next": 65 }],
  "today": { "day": "2026-11-26", "xp_gained": 45, "hp_change": -4, "quests_due": 5, "quests_done": 3, "daily_clear": false },
  "pending_level_ups": [{ "level": 3, "rank": "Initiate", "at": "..." }],
  "new_titles": [{ "key": "first_quest", "name": "First Quest", "earned_at": "..." }],
  "titles": [{ "key": "...", "name": "...", "earned_at": "..." }],
  "mentor_game_voice": true }
```
(`stats[].xp_into_level` / `xp_to_next` are relative to the stat-level thresholds.)

`GET /api/game/quests`
```json
{ "day": "2026-11-26",
  "daily": [{ "instance_id": 1, "commitment_id": 2, "title": "Gym", "kind": "habit", "stat": "str",
              "xp_reward": 13, "hp_penalty": 8, "xp_penalty": 5, "status": "pending", "due_time": "07:00", "streak": 4 }],
  "bosses": [{ "goal_id": 9, "title": "Ship v2", "stat": "wlt", "progress": 40, "due_date": "2026-12-20", "xp_reward": 150 }],
  "weekly_boss": { "week": "2026-W48", "done": 12, "due": 20, "target_pct": 80, "xp_reward": 100, "defeated": false },
  "recovery_quest": null }
```

`GET /api/game/log?limit=50` → `[{ "id", "at", "game_day", "reason", "source_type", "stat", "xp_delta", "hp_delta" }]`
(replayed *effective* deltas, newest first.)

`POST /api/game/breakdowns` body `{ "note": "", "intensity": 2 }` → `{ "breakdown": {...}, "status": {status object} }`
`GET /api/game/breakdowns?days=30` → list.
`DELETE /api/game/breakdowns/{id}` → marks dismissed (for wrong mentor detections) and removes its ledger row.
`POST /api/game/ack` body `{ "level": 3, "titles": ["first_quest"] }` → clears pending notices.
`POST /api/game/preferences` body `{ "mentor_game_voice": true }`.

Side quests (proposed by the mentor/chat, count only after the owner confirms; +8 XP, max 5 confirmed/day):
`POST /api/game/side-quests` body `{ "title", "stat"? }` → pending side quest `{id, title, stat, status, game_day, ...}`;
`GET /api/game/side-quests?status=pending` → list; `POST /api/game/side-quests/{id}/confirm` →
`{ "side_quest": {...}, "status": {status object} }` (409 past the daily cap or when rejected);
`DELETE /api/game/side-quests/{id}` → rejects. `GET /api/game/quests` also carries `side_quests` (pending).

## Mentor integration
- System prompt gets a compact game line (level, rank, HP, penalty zone, today's quests left,
  weakest stat) only when `mentor_game_voice` is on. The mentor may use game language for
  motivation, level-ups and quests, but **never** during emotional/serious moments
  (high emotional intensity, recovery protocol, breakdowns): then it is a mentor, not a game.
- Higher rank → the mentor holds a higher bar (expects more, harder directives).
- Breakdown detection: when a user message shows a real breakdown (crisis, overwhelm,
  relapse, panic, "I broke down"), the mentor-side detector records a breakdown with
  `source='mentor'` (at most one per day, and none if the user already logged one that day).
  It shows in the status window with a "Not a breakdown" dismiss.
- Side quests: when the user reports in chat that they did something good that isn't a tracked
  commitment, the mentor can propose a side quest; it only counts after the user confirms it
  in the UI.

## Frontend
- **HUD** in the chat header: `Lv 3`, slim XP bar, slim HP bar (turns red under 30%, pulses in penalty zone). Tapping it opens the Status Window.
- **Status Window** (modal/sheet, works on phone): level, rank, XP bar, HP bar, penalty-zone banner
  with recovery progress, six stats (bars), titles, recent log, "Log a breakdown" button.
- **Quest Board** tab inside the Status Window: daily quests with reward/penalty preview, bosses
  with progress bars, weekly boss, recovery quest.
- **Level-up overlay**: short full-screen "LEVEL UP — Lv 4" moment (respect reduced-motion),
  then `POST /ack`. New titles show as toasts.
- Settings → toggle "Mentor speaks in game mode".
- Original visual identity: dark glassy "system window" panels with a cool cyan/violet accent,
  built on the existing tokens. No copied names, logos or art from any existing work.
