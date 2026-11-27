"""
app/game/ledger.py — repository for the game tables (profile, ledger, breakdowns, titles,
side quests). Plain SQLite, no scoring logic. Every function takes an optional db_path and
falls back to the accountability store's DB_PATH at call time (so tests can patch it).
"""
import json
import sqlite3
from contextlib import closing
from typing import Any, Dict, List, Optional

from app.accountability import store
from app.utils.tz import now_iso


def connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path or store.DB_PATH, timeout=15.0)
    conn.execute("PRAGMA busy_timeout=15000")
    conn.row_factory = sqlite3.Row
    return conn


def _row(row) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


# ── profile ─────────────────────────────────────────────────────────────
def get_profile(user_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with closing(connect(db_path)) as conn:
        return _row(conn.execute("SELECT * FROM game_profile WHERE user_id=?", (user_id,)).fetchone())


def create_profile(user_id: int, awakened_on: str, db_path: Optional[str] = None) -> bool:
    """Returns True when this call created the profile."""
    with closing(connect(db_path)) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO game_profile(user_id, awakened_on, created_at) VALUES (?,?,?)",
            (user_id, awakened_on, now_iso()))
        return cur.rowcount > 0


def update_profile(user_id: int, db_path: Optional[str] = None, **fields) -> None:
    allowed = {"last_seen_level", "peak_level", "mentor_game_voice"}
    sets = {k: v for k, v in fields.items() if k in allowed}
    if not sets:
        return
    with closing(connect(db_path)) as conn, conn:
        conn.execute(
            f"UPDATE game_profile SET {', '.join(k + '=?' for k in sets)} WHERE user_id=?",
            (*sets.values(), user_id))


# ── ledger ──────────────────────────────────────────────────────────────
def get_row(user_id: int, dedupe_key: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with closing(connect(db_path)) as conn:
        r = _row(conn.execute(
            "SELECT * FROM game_ledger WHERE user_id=? AND dedupe_key=?", (user_id, dedupe_key)).fetchone())
    if r:
        try:
            r["meta"] = json.loads(r.get("meta_json") or "{}")
        except ValueError:
            r["meta"] = {}
    return r


def upsert(user_id: int, dedupe_key: str, game_day: str, source_type: str, xp_delta: int,
           hp_delta: int, reason: str, stat: Optional[str] = None, source_id: Optional[int] = None,
           meta: Optional[Dict[str, Any]] = None, db_path: Optional[str] = None) -> bool:
    """
    Insert or replace the row for dedupe_key. Identical content is a no-op; changed content is
    deleted and re-inserted so a correction takes the chronological place of "now".
    Returns True if the ledger changed.
    """
    meta_json = json.dumps(meta or {}, sort_keys=True)
    with closing(connect(db_path)) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        cur = conn.execute("SELECT * FROM game_ledger WHERE user_id=? AND dedupe_key=?",
                           (user_id, dedupe_key)).fetchone()
        if cur is not None:
            same = (cur["game_day"] == game_day and cur["source_type"] == source_type
                    and cur["stat"] == stat and cur["xp_delta"] == xp_delta
                    and cur["hp_delta"] == hp_delta and cur["reason"] == reason
                    and (cur["meta_json"] or "{}") == meta_json)
            if same:
                return False
            conn.execute("DELETE FROM game_ledger WHERE id=?", (cur["id"],))
        conn.execute(
            """INSERT INTO game_ledger(user_id, game_day, dedupe_key, source_type, source_id, stat,
                                       xp_delta, hp_delta, reason, meta_json, created_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (user_id, game_day, dedupe_key, source_type, source_id, stat, int(xp_delta),
             int(hp_delta), reason, meta_json, now_iso()))
        return True


def delete(user_id: int, dedupe_key: str, db_path: Optional[str] = None) -> bool:
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM game_ledger WHERE user_id=? AND dedupe_key=?",
                            (user_id, dedupe_key)).rowcount > 0


def list_rows(user_id: int, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """All ledger rows with parsed meta, in replay order."""
    with closing(connect(db_path)) as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM game_ledger WHERE user_id=? ORDER BY game_day, id", (user_id,))]
    for r in rows:
        try:
            r["meta"] = json.loads(r.get("meta_json") or "{}")
        except ValueError:
            r["meta"] = {}
    return rows


# ── titles ──────────────────────────────────────────────────────────────
def list_titles(user_id: int, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM game_titles WHERE user_id=? ORDER BY earned_at, title_key", (user_id,))]


def award_title(user_id: int, title_key: str, db_path: Optional[str] = None) -> bool:
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(
            "INSERT OR IGNORE INTO game_titles(user_id, title_key, earned_at, acked) VALUES (?,?,?,0)",
            (user_id, title_key, now_iso())).rowcount > 0


def ack_titles(user_id: int, keys: List[str], db_path: Optional[str] = None) -> None:
    if not keys:
        return
    with closing(connect(db_path)) as conn, conn:
        conn.executemany("UPDATE game_titles SET acked=1 WHERE user_id=? AND title_key=?",
                         [(user_id, k) for k in keys])


# ── breakdowns ──────────────────────────────────────────────────────────
def insert_breakdown(user_id: int, game_day: str, source: str, intensity: int, note: str,
                     db_path: Optional[str] = None) -> int:
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(
            "INSERT INTO game_breakdowns(user_id, game_day, source, intensity, note, status, created_at)"
            " VALUES (?,?,?,?,?,'active',?)",
            (user_id, game_day, source, intensity, note, now_iso())).lastrowid


def get_breakdown(user_id: int, breakdown_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with closing(connect(db_path)) as conn:
        return _row(conn.execute("SELECT * FROM game_breakdowns WHERE id=? AND user_id=?",
                                 (breakdown_id, user_id)).fetchone())


def list_breakdowns(user_id: int, since_day: Optional[str] = None, status: Optional[str] = None,
                    game_day: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    q, p = "SELECT * FROM game_breakdowns WHERE user_id=?", [user_id]
    if since_day:
        q += " AND game_day>=?"
        p.append(since_day)
    if game_day:
        q += " AND game_day=?"
        p.append(game_day)
    if status:
        q += " AND status=?"
        p.append(status)
    q += " ORDER BY id DESC"
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(q, p)]


def set_breakdown_status(user_id: int, breakdown_id: int, status: str, db_path: Optional[str] = None) -> None:
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE game_breakdowns SET status=? WHERE id=? AND user_id=?",
                     (status, breakdown_id, user_id))


# ── side quests ─────────────────────────────────────────────────────────
def insert_side_quest(user_id: int, game_day: str, title: str, stat: str,
                      db_path: Optional[str] = None) -> int:
    with closing(connect(db_path)) as conn, conn:
        return conn.execute(
            "INSERT INTO game_side_quests(user_id, game_day, title, stat, status, created_at)"
            " VALUES (?,?,?,?,'pending',?)", (user_id, game_day, title, stat, now_iso())).lastrowid


def get_side_quest(user_id: int, quest_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with closing(connect(db_path)) as conn:
        return _row(conn.execute("SELECT * FROM game_side_quests WHERE id=? AND user_id=?",
                                 (quest_id, user_id)).fetchone())


def list_side_quests(user_id: int, status: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    q, p = "SELECT * FROM game_side_quests WHERE user_id=?", [user_id]
    if status:
        q += " AND status=?"
        p.append(status)
    q += " ORDER BY id DESC"
    with closing(connect(db_path)) as conn:
        return [dict(r) for r in conn.execute(q, p)]


def count_confirmed_side_quests(user_id: int, game_day: str, db_path: Optional[str] = None) -> int:
    with closing(connect(db_path)) as conn:
        return conn.execute(
            "SELECT COUNT(*) FROM game_side_quests WHERE user_id=? AND status='confirmed' AND confirmed_day=?",
            (user_id, game_day)).fetchone()[0]


def set_side_quest_status(user_id: int, quest_id: int, status: str, confirmed_day: Optional[str] = None,
                          db_path: Optional[str] = None) -> None:
    with closing(connect(db_path)) as conn, conn:
        conn.execute("UPDATE game_side_quests SET status=?, confirmed_day=? WHERE id=? AND user_id=?",
                     (status, confirmed_day, quest_id, user_id))
