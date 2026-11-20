"""Read-only audit reproductions. Run with Python; no application dependencies needed.

Extracts actual functions with AST, replacing only unavailable external services.
Checks document current defects, not a passing application regression suite.
"""
import ast
import json
import logging
import sqlite3
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]


def load_source(relative, namespace):
    tree = ast.parse((ROOT / relative).read_text(encoding="utf-8-sig"))
    tree.body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    tree.body.insert(0, ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0))
    exec(compile(ast.fix_missing_locations(tree), relative, "exec"), namespace)
    return namespace


def main():
    results = {}
    reflection = load_source("app/services/reflection_agent.py", {"logging": logging, "get_logger": logging.getLogger})
    try:
        reflection["REFLECTION_PROMPT"].format(conversation_block="User: help me plan")
        results["reflection_format_error"] = False
    except (KeyError, ValueError) as error:
        results["reflection_format_error"] = type(error).__name__

    class Memory:
        def get_life_audit(self, *_): return None
        def get_user_life_plan(self, *_): return None
        def get_cognitive_profile(self, *_): return {}
        def get_mentor_reflections(self, *_, **__): return []
        def get_user_profile(self, *_): return {}
        def get_mentor_status(self, *_): return {}

    prompt = load_source("app/prompts/dynamic_prompt.py", {
        "get_logger": logging.getLogger, "settings": SimpleNamespace(),
        "format_identity_memories": lambda *_: "stable identity", "json": json,
    })["generate_dynamic_prompt"]
    context = "CURRENT_PROJECT_SENTINEL"
    built = prompt(1, Memory(), memory_context=context, state_packet="TODAY 0/0 done", per_chat_history=[{}, {}])
    results["dynamic_context_missing_with_state_packet"] = context not in built
    results["dynamic_context_present_without_packet"] = context in prompt(1, Memory(), memory_context=context, per_chat_history=[{}, {}])

    packet_namespace = load_source("app/accountability/context_packet.py", {
        "get_logger": logging.getLogger, "settings": SimpleNamespace(),
        "date": date, "count_tokens": lambda text: max(1, len(text) // 4),
    })
    state = SimpleNamespace(date="2026-10-05", due_today=[{"title": "Evening task", "due_time": "23:00"}],
        completed_today=[], compliance_7d=None, missed_yesterday=[], repeated_failures=[],
        streaks=[], upcoming_deadlines=[], stalled_goals=[], unresolved=[], last_checkin_hours=None)
    results["future_task_labeled_due_now"] = "DUE NOW: Evening task 23:00" in packet_namespace["_render_packet"](state)
    state.due_today = [{"title": "large task " + "word " * 500}]
    packet = packet_namespace["build_state_packet"](1, state, max_tokens=50)
    results["packet_exceeds_requested_budget"] = len(packet) // 4 > 50

    tree = ast.parse((ROOT / "app/services/cognitive_analyzer.py").read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
    method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_heuristic_state")
    namespace = {}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[method], type_ignores=[])), "heuristic", "exec"), namespace)
    results["imperative_without_question_mark_routes_to_reflection"] = namespace["_heuristic_state"]("Give me a detailed implementation plan")["recommended_mode"]

    task = load_source("app/services/task_service.py", {"get_logger": logging.getLogger, "sqlite3": sqlite3})["TaskService"]
    logging.disable(logging.CRITICAL)
    results["failed_task_insert_returns_success_shaped_id"] = task(db_path=":memory:").create_task(1, "test", "2026-10-05 12:00:00")
    logging.disable(logging.NOTSET)

    errors = []
    files = list((ROOT / "app").rglob("*.py")) + list((ROOT / "tests").rglob("*.py"))
    for file in files:
        try: ast.parse(file.read_text(encoding="utf-8-sig"))
        except SyntaxError as error: errors.append([str(file.relative_to(ROOT)), error.lineno])
    results["syntax_scan"] = {"files": len(files), "errors": errors}

    with sqlite3.connect((ROOT / "app/db/memories.db").as_uri() + "?mode=ro", uri=True) as conn:
        results["database_counts"] = {table: conn.execute("SELECT COUNT(*) FROM " + table).fetchone()[0]
            for table in ["chat_messages", "user_goals", "commitments", "commitment_instances"]}
        results["duplicate_goal_titles"] = list(conn.execute("SELECT COUNT(*), COALESCE(SUM(n-1),0) FROM (SELECT COUNT(*) n FROM user_goals GROUP BY LOWER(TRIM(title)) HAVING COUNT(*)>1)").fetchone())
        results["historical_proactive_messages"] = conn.execute("SELECT COUNT(*) FROM chat_messages WHERE message_kind='proactive'").fetchone()[0]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
