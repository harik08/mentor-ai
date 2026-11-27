"""
app/game/replay.py — pure function turning ledger rows into the character state.

Ledger rows hold RAW deltas. Everything situational is applied here, in order, so that
corrections to old rows stay consistent:
  - soft daily cap (XP beyond SOFT_DAILY_CAP in one game day counts at 50%)
  - penalty zone (XP gains at 50% while HP was driven to 0 and recovery is not done)
  - XP never drops below the start of the current level; levels are never lost
  - HP clamped to [0, max_hp(level)]
  - recovery quest (3 done instances in the zone) -> +RECOVERY_XP, HP to 50%, zone ends
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.game import config as C


@dataclass
class ReplayResult:
    level: int = 1
    total_xp: int = 0
    xp_into_level: int = 0
    xp_to_next: int = 0
    hp: int = 100
    max_hp: int = 100
    stats: Dict[str, int] = field(default_factory=dict)
    zone_active: bool = False
    zone_since: Optional[str] = None
    recovery_progress: int = 0
    zone_clears: int = 0
    level_ups: List[Dict[str, Any]] = field(default_factory=list)   # {"level", "at"}
    entries: List[Dict[str, Any]] = field(default_factory=list)     # effective deltas, chronological
    day_xp: Dict[str, int] = field(default_factory=dict)            # net effective XP per game day
    day_hp: Dict[str, int] = field(default_factory=dict)            # net effective HP per game day


def _order_key(item):
    idx, row = item
    return (row.get("game_day") or "", 0 if row.get("source_type") == "regen" else 1,
            row.get("id") if isinstance(row.get("id"), int) else idx)


def replay(rows: List[Dict[str, Any]], peak_level: int = 1) -> ReplayResult:
    st = ReplayResult(hp=C.max_hp(1), max_hp=C.max_hp(1), stats={k: 0 for k in C.STAT_ORDER})
    total = 0
    level = 1
    day_base: Dict[str, int] = {}

    def gain(base_xp: int, day: str) -> int:
        used = day_base.get(day, 0)
        room = max(0, C.SOFT_DAILY_CAP - used)
        full = min(base_xp, room)
        value = full + (base_xp - full) * C.SOFT_CAP_FACTOR
        day_base[day] = used + base_xp
        if st.zone_active:
            value *= C.ZONE_XP_FACTOR
        return C.round_half_up(value)

    def apply_xp(eff: int, stat: Optional[str]):
        nonlocal total, level
        total += eff
        if stat in st.stats and eff:
            st.stats[stat] = max(0, st.stats[stat] + eff)

    def level_up(at):
        nonlocal level
        while total >= C.level_start_xp(level + 1):
            level += 1
            st.level_ups.append({"level": level, "at": at})

    def add_day(day, xp, hp):
        st.day_xp[day] = st.day_xp.get(day, 0) + xp
        st.day_hp[day] = st.day_hp.get(day, 0) + hp

    for _idx, row in sorted(enumerate(rows), key=_order_key):
        day = row.get("game_day") or ""
        at = row.get("created_at")
        xp_raw = int(row.get("xp_delta") or 0)
        hp_raw = int(row.get("hp_delta") or 0)
        stat = row.get("stat")
        meta = row.get("meta") or {}

        eff_xp = 0
        if xp_raw > 0:
            eff_xp = gain(xp_raw, day)
        elif xp_raw < 0:
            floor = C.level_start_xp(level)
            eff_xp = max(total + xp_raw, floor) - total
        apply_xp(eff_xp, stat)
        level_up(at)

        hp_before = st.hp
        st.hp = max(0, min(C.max_hp(level), st.hp + hp_raw))
        eff_hp = st.hp - hp_before
        if hp_raw < 0 and st.hp == 0 and not st.zone_active:
            st.zone_active, st.zone_since, st.recovery_progress = True, day, 0

        st.entries.append({
            "id": row.get("id"), "at": at, "game_day": day, "reason": row.get("reason") or "",
            "source_type": row.get("source_type"), "stat": stat,
            "xp_delta": eff_xp, "hp_delta": eff_hp, "dedupe_key": row.get("dedupe_key"),
        })
        add_day(day, eff_xp, eff_hp)

        done_instance = row.get("source_type") == "instance" and meta.get("status") == "done"
        if st.zone_active and done_instance and st.zone_since is not None:
            st.recovery_progress += 1
            if st.recovery_progress >= C.RECOVERY_INSTANCES:
                st.zone_active = False                       # leaving the zone: full XP for the reward
                st.zone_clears += 1
                eff_r = gain(C.RECOVERY_XP, day)
                apply_xp(eff_r, "wil")
                level_up(at)
                hp_b = st.hp
                st.hp = C.max_hp(level) * C.RECOVERY_HP_PCT // 100
                st.entries.append({
                    "id": f"recovery:{st.zone_clears}", "at": at, "game_day": day,
                    "reason": "Recovery quest cleared", "source_type": "recovery", "stat": "wil",
                    "xp_delta": eff_r, "hp_delta": st.hp - hp_b, "dedupe_key": f"recovery:{st.zone_clears}",
                })
                add_day(day, eff_r, st.hp - hp_b)
                st.zone_since, st.recovery_progress = None, 0

    # Levels are never lost: if a correction pulled the replayed level below the peak the owner
    # already reached, the peak stands and XP sits at the start of that level.
    if level < peak_level:
        level = peak_level
        total = max(total, C.level_start_xp(level))
        st.hp = min(st.hp, C.max_hp(level))
    st.level = level
    st.total_xp = total
    st.max_hp = C.max_hp(level)
    st.hp = max(0, min(st.hp, st.max_hp))
    st.xp_into_level = total - C.level_start_xp(level)
    st.xp_to_next = C.xp_to_next(level)
    return st
