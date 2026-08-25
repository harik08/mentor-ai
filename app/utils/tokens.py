"""
app/utils/tokens.py — Token counting utilities and section attribution reports.
Uses litellm.token_counter with safe fallback.
"""
from typing import Optional, Dict, Any

try:
    import litellm
except ImportError:
    litellm = None


def count_tokens(text: str, model: Optional[str] = None) -> int:
    """
    Counts tokens for a text string using litellm.token_counter.
    Falls back safely to len(text) // 4 on failure or missing dependency.
    """
    if not text:
        return 0
    if litellm is not None:
        try:
            return litellm.token_counter(model=model or "gpt-3.5-turbo", text=text)
        except Exception:
            pass
    return max(1, len(text) // 4)


def section_report(sections: Dict[str, str], model: Optional[str] = None) -> Dict[str, int]:
    """
    Returns a dictionary mapping section names to token counts for budget attribution.
    """
    report = {}
    for name, content in sections.items():
        report[name] = count_tokens(content, model=model) if content else 0
    return report
