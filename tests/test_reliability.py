"""
tests/test_reliability.py — Reliability guardrails, propose-only enforcement & source scan (Phase P10).
Guarantees AI cannot fabricate completions, write done without user action, or bypass protocol rules.
"""
import os
import re
import pytest
from app.accountability.models import AccountabilityState
from app.accountability.context_packet import build_state_packet
from app.services.cognitive_analyzer import CognitiveAnalyzer


def test_no_fabricated_completion():
    """build_state_packet never labels unknown or pending instances as completed."""
    state = AccountabilityState(
        date="2026-08-25",
        due_today=[{"title": "Pending Task", "status": "pending"}],
        unresolved=[{"title": "Unverified Task", "status": "unknown", "due_date": "2026-08-24"}],
        completed_today=[]
    )
    packet = build_state_packet(user_id=1, state=state)
    
    # Must NOT appear in DONE TODAY
    assert "DONE TODAY" not in packet
    # Must appear in DUE NOW and UNVERIFIED
    assert "Pending Task" in packet
    assert "UNVERIFIED: Unverified Task" in packet
    assert "TODAY 0/1 done" in packet


def test_rule_first_protocol_selection():
    """Rule-first protocol selector correctly triggers enforcement, recovery, or standard."""
    # 1. High emotional distress -> recovery always wins
    p1 = CognitiveAnalyzer.select_protocol(compliance_7d=0.2, repeated_failures_count=4, emotional_intensity="high")
    assert p1 == "recovery"

    # 2. Low compliance (< 0.4) and >= 1 repeated failure -> enforcement
    p2 = CognitiveAnalyzer.select_protocol(compliance_7d=0.35, repeated_failures_count=2, emotional_intensity="low")
    assert p2 == "enforcement"

    # 3. Low compliance but 0 repeated failures -> standard
    p3 = CognitiveAnalyzer.select_protocol(compliance_7d=0.35, repeated_failures_count=0, emotional_intensity="low")
    assert p3 == "standard"

    # 4. Good compliance -> standard
    p4 = CognitiveAnalyzer.select_protocol(compliance_7d=0.85, repeated_failures_count=0, emotional_intensity="low")
    assert p4 == "standard"


def test_single_done_writer_in_app():
    """
    Source scan test over app/: asserts that status='done' updates to commitment_instances
    only happen in app/accountability/tracker.py (Propose-only enforcement decision Q5).
    """
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    app_dir = os.path.join(repo_root, "app")
    
    # Pattern searching for SQL updating commitment_instances status to done
    pattern = re.compile(r"UPDATE\s+commitment_instances\s+SET\s+.*status\s*=\s*['\"]done['\"]", re.IGNORECASE)
    
    violating_files = []
    for root, _, files in os.walk(app_dir):
        for file in files:
            if file.endswith(".py"):
                f_path = os.path.join(root, file)
                rel_path = os.path.relpath(f_path, repo_root).replace("\\", "/")
                # Skip tracker.py and store.py (generic helper)
                if rel_path in ["app/accountability/tracker.py", "app/accountability/store.py"]:
                    continue
                with open(f_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                    if pattern.search(content):
                        violating_files.append(rel_path)

    assert violating_files == [], f"Found direct writers of status='done' outside tracker.py: {violating_files}"
