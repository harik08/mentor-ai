"""tests/test_game_replay.py — pure replay, level curve and stat classification (no DB)."""
from app.game import config as C
from app.game.replay import replay
from app.game.stats import classify_stat


def row(day, xp=0, hp=0, source="instance", stat="wil", status=None, id_=None, key=None):
    r = {"game_day": day, "xp_delta": xp, "hp_delta": hp, "source_type": source, "stat": stat,
         "reason": "t", "meta": {"status": status} if status else {}, "created_at": day}
    if id_ is not None:
        r["id"] = id_
    r["dedupe_key"] = key or f"k{id_}"
    return r


def test_level_curve_matches_spec():
    assert C.xp_to_next(1) == 100
    assert C.xp_to_next(5) == 1118
    assert C.xp_to_next(10) == 3162
    assert C.xp_to_next(20) == 8944
    assert C.level_for_xp(99) == 1 and C.level_for_xp(100) == 2
    assert C.level_for_xp(100 + 283) == 3
    assert C.max_hp(1) == 100 and C.max_hp(11) == 150
    assert [C.rank_for_level(n) for n in (1, 9, 10, 19, 20, 34, 35, 49, 50, 74, 75)] == [
        "Initiate", "Initiate", "Adept", "Adept", "Vanguard", "Vanguard", "Warden", "Warden",
        "Ascendant", "Ascendant", "Paragon"]


def test_xp_never_drops_below_level_start_and_no_deleveling():
    rows = [row("2026-11-01", xp=130, id_=1)]                       # level 2 with 30 xp in
    rows += [row("2026-11-02", xp=-20, id_=2), row("2026-11-03", xp=-50, id_=3)]
    r = replay(rows)
    assert r.level == 2
    assert r.total_xp == 100              # floored at the start of level 2, not 60
    assert [e["xp_delta"] for e in r.entries] == [130, -20, -10]  # effective deltas


def test_peak_level_survives_a_correction():
    # the row that gave the level-up was later reverted: the level stays, XP sits at its start
    r = replay([row("2026-11-01", xp=40, id_=1)], peak_level=2)
    assert r.level == 2 and r.total_xp == 100 and r.xp_into_level == 0


def test_soft_cap_halves_xp_beyond_300_per_day():
    rows = [row("2026-11-01", xp=200, id_=1), row("2026-11-01", xp=200, id_=2),
            row("2026-11-01", xp=100, id_=3), row("2026-11-02", xp=100, id_=4)]
    r = replay(rows)
    # day 1: 200 + (100 full + 100 half = 150) + 50 (all beyond cap) ; day 2 starts fresh
    assert [e["xp_delta"] for e in r.entries] == [200, 150, 50, 100]
    assert r.day_xp["2026-11-01"] == 400


def test_penalty_zone_enter_halve_and_recovery():
    rows = [row("2026-11-01", hp=-100, source="x", id_=1)]
    r = replay(rows)
    assert r.hp == 0 and r.zone_active and r.zone_since == "2026-11-01"
    rows += [row("2026-11-02", xp=10, hp=2, status="done", id_=2, stat="str"),
             row("2026-11-02", xp=10, hp=2, status="done", id_=3)]
    r = replay(rows)
    assert r.zone_active and r.recovery_progress == 2
    assert [e["xp_delta"] for e in r.entries[1:]] == [5, 5]      # half XP inside the zone
    rows += [row("2026-11-03", xp=10, hp=2, status="done", id_=4)]
    r = replay(rows)
    assert not r.zone_active and r.zone_clears == 1
    assert r.hp == 50                                             # 50% of max (100)
    assert r.total_xp == 5 + 5 + 5 + C.RECOVERY_XP                # recovery reward at full value
    assert r.level == 1 and r.entries[-1]["source_type"] == "recovery"


def test_skipped_and_other_rows_do_not_count_toward_recovery():
    rows = [row("2026-11-01", hp=-100, source="x", id_=1),
            row("2026-11-02", xp=0, hp=0, status="skipped", id_=2)]
    assert replay(rows).recovery_progress == 0


def test_hp_clamped_and_regen():
    r = replay([row("2026-11-01", hp=10, source="regen", id_=1)])
    assert r.hp == 100


def test_stat_xp_credit_and_floor():
    r = replay([row("2026-11-01", xp=60, stat="str", id_=1), row("2026-11-02", xp=-5, stat="str", id_=2)])
    assert r.stats["str"] == 55
    r = replay([row("2026-11-01", xp=-5, stat="str", id_=1)])
    assert r.stats["str"] == 0 and r.total_xp == 0


def test_stat_classification():
    assert classify_stat("Fitness", "x") == "str"
    assert classify_stat(None, "Morning run") == "str"
    assert classify_stat(None, "Sleep by 11") == "vit"
    assert classify_stat(None, "Read 20 pages") == "int"
    assert classify_stat(None, "Invoice clients", "finance admin") == "wlt"
    assert classify_stat(None, "Call family") == "cha"
    assert classify_stat(None, "Unclear thing") == "wil"
    # goal category wins over the title
    assert classify_stat("Career", "Gym session") == "wlt"
    # but the default "Personal" category does not hide an obvious title
    assert classify_stat("Personal", "Gym session") == "str"
    assert classify_stat("Personal", "Tidy desk") == "wil"
    # word-start matching: no false hit inside other words
    assert classify_stat(None, "Prune the hedge") == "wil"
