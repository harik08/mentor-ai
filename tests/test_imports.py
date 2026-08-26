"""
tests/test_imports.py — Meta test that dynamically imports every Python module under app/
to catch missing imports (like 're'), broken syntax, or unhandled import errors.
"""
import os
import pkgutil
import importlib
import pytest


def test_import_all_app_modules():
    """Recursively walks through the app/ directory and imports every module."""
    app_root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app")
    
    for root, dirs, files in os.walk(app_root):
        # Exclude __pycache__, db, models directories
        if "__pycache__" in root or "models" in root or "db" in root:
            continue
            
        for file in files:
            if file.endswith(".py"):
                rel_path = os.path.relpath(os.path.join(root, file), os.path.dirname(app_root))
                # Convert file path to module dotted name
                mod_name = rel_path.replace(os.sep, ".").replace("/", ".")[:-3]
                if mod_name.endswith(".__init__"):
                    mod_name = mod_name[:-9]
                    
                # Attempt importing
                try:
                    importlib.import_module(mod_name)
                except Exception as e:
                    pytest.fail(f"Failed to import module '{mod_name}': {e}")
