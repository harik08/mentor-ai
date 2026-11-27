"""
app/game/config.py — every number of the leveling system lives here (see docs/GAME_DESIGN.md).
Rebalancing = edit this file; the ledger is replayed, so history follows.
"""
from typing import Dict, List, Tuple

# ── Levels ──────────────────────────────────────────────────────────────
LEVEL_BASE = 100
LEVEL_EXPONENT = 1.5

# (first level of the rank, name), ascending
RANKS: List[Tuple[int, str]] = [
    (1, "Initiate"), (10, "Adept"), (20, "Vanguard"),
    (35, "Warden"), (50, "Ascendant"), (75, "Paragon"),
]

# ── XP gains ────────────────────────────────────────────────────────────
HABIT_XP = 10
TASK_XP = 15
DIRECTIVE_XP = 20
STREAK_BONUS_DAYS_CAP = 30
STREAK_BONUS_DIVISOR = 60          # bonus = 1 + min(streak, 30) / 60  (max +50%)
DAILY_CLEAR_XP = 25
DAILY_CLEAR_MIN_DUE = 2
GOAL_MILESTONES = (25, 50, 75)
GOAL_MILESTONE_XP = 30
GOAL_DONE_XP = 150
WEEKLY_BOSS_XP = 100
WEEKLY_BOSS_PCT = 80
WEEKLY_BOSS_MIN_DUE = 5
BREAKDOWN_XP = 10
SIDE_QUEST_XP = 8
SIDE_QUEST_MAX_PER_DAY = 5
RECOVERY_XP = 40
SOFT_DAILY_CAP = 300               # XP beyond this in one accountability day counts at 50%
SOFT_CAP_FACTOR = 0.5
ZONE_XP_FACTOR = 0.5               # all XP gains inside the penalty zone

# ── XP losses ───────────────────────────────────────────────────────────
MISSED_XP = 5
OVERDUE_XP = 10

# ── HP ──────────────────────────────────────────────────────────────────
HP_BASE = 100
HP_PER_LEVEL = 5
DAILY_REGEN_HP = 10
DONE_HP = 2
DONE_HP_VITALITY = 4
DAILY_CLEAR_HP = 10
RECOVERY_HP_PCT = 50
MISSED_HP = 8
OVERDUE_HP = 10
STREAK_BREAK_MIN = 7
STREAK_BREAK_HP = 5
BREAKDOWN_HP = 15
IDLE_AFTER_DAYS = 3
IDLE_HP = 5
IDLE_MAX_DAYS = 3                  # cap: -15 per gap

# ── Penalty zone ────────────────────────────────────────────────────────
RECOVERY_INSTANCES = 3

# ── Stats ───────────────────────────────────────────────────────────────
STAT_ORDER = ["str", "vit", "int", "wil", "wlt", "cha"]
STAT_NAMES: Dict[str, str] = {
    "str": "Strength", "vit": "Vitality", "int": "Intellect",
    "wil": "Will", "wlt": "Wealth", "cha": "Charisma",
}
STAT_KEYWORDS: Dict[str, List[str]] = {
    "str": ["fitness", "exercise", "gym", "workout", "run", "sport", "body", "yoga", "walk"],
    "vit": ["health", "sleep", "nutrition", "diet", "water", "mental", "meditat", "rest"],
    "int": ["learn", "study", "read", "course", "book", "skill", "research", "code"],
    "wil": ["personal", "discipline", "habit", "routine", "focus"],
    "wlt": ["career", "work", "job", "finance", "money", "business", "project", "income"],
    "cha": ["relationship", "social", "family", "friend", "network", "people", "communicat"],
}
DEFAULT_STAT = "wil"
STAT_XP_PER_LEVEL = 25             # stat_level = 1 + floor(sqrt(stat_xp / 25))

# ── Titles ──────────────────────────────────────────────────────────────
TITLES: Dict[str, str] = {
    "first_quest": "First Quest",
    "daily_clear_1": "Daily Clear",
    "daily_clear_7": "Daily Clear x7",
    "daily_clear_30": "Daily Clear x30",
    "streak_7": "Streak 7",
    "streak_30": "Streak 30",
    "streak_100": "Streak 100",
    "boss_slayer": "Boss Slayer",
    "weekly_boss_4": "Weekly Boss x4",
    "risen": "Risen",
    "honest_voice": "Honest Voice",
}
# rank titles are added dynamically as "rank_<name lowercase>" (Initiate excluded: you start there)


def rank_title_key(rank: str) -> str:
    return f"rank_{rank.lower()}"


for _lvl, _name in RANKS[1:]:
    TITLES[rank_title_key(_name)] = f"Rank: {_name}"


# ── Formulas ────────────────────────────────────────────────────────────
def round_half_up(x: float) -> int:
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def xp_to_next(level: int) -> int:
    return round(LEVEL_BASE * level ** LEVEL_EXPONENT)


def level_start_xp(level: int) -> int:
    """Total XP at which `level` begins (level 1 starts at 0)."""
    return sum(xp_to_next(k) for k in range(1, level))


def level_for_xp(total_xp: int) -> int:
    level, start = 1, 0
    while total_xp >= start + xp_to_next(level):
        start += xp_to_next(level)
        level += 1
    return level


def rank_for_level(level: int) -> str:
    name = RANKS[0][1]
    for first, rank in RANKS:
        if level >= first:
            name = rank
    return name


def max_hp(level: int) -> int:
    return HP_BASE + HP_PER_LEVEL * (level - 1)


def priority_weight(priority) -> float:
    try:
        p = int(priority)
    except (TypeError, ValueError):
        p = 2
    if p <= 1:
        return 1.5
    if p == 2:
        return 1.0
    return 0.7


def stat_level_for_xp(stat_xp: int) -> int:
    return 1 + int((max(stat_xp, 0) / STAT_XP_PER_LEVEL) ** 0.5)


def stat_level_start(level: int) -> int:
    return STAT_XP_PER_LEVEL * (level - 1) ** 2
