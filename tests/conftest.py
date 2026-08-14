"""
conftest.py — Shared pytest fixtures for the Mentor AI backend tests.

Adds the project root to sys.path so imports like `from app.xxx import ...`
work correctly regardless of where pytest is invoked from on the Linux VPS.
"""
import sys
import os

# Ensure the project root is always on the Python path
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
