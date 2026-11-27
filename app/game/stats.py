"""
app/game/stats.py — which of the six stats an activity feeds.
Goal category first, then commitment title/description, default Will.
Keywords match at a word start (so "run" matches "running" but not "prune").
"""
import re
from typing import Optional

from app.game import config

_PATTERNS = {
    key: re.compile(r"\b(?:" + "|".join(re.escape(k) for k in kws) + ")", re.IGNORECASE)
    for key, kws in config.STAT_KEYWORDS.items()
}


def _match(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    for key in config.STAT_ORDER:
        if _PATTERNS[key].search(text):
            return key
    return None


def classify_stat(category: Optional[str] = None, title: Optional[str] = None,
                  description: Optional[str] = None) -> str:
    """
    The goal's category decides when it names something specific. A generic category that only
    lands on the default stat (the default goal category is "Personal") does not override the
    commitment's own title/description, which may be more telling ("Gym" under "Personal").
    """
    from_category = _match(category)
    if from_category and from_category != config.DEFAULT_STAT:
        return from_category
    from_text = _match(f"{title or ''} {description or ''}")
    if from_text:
        return from_text
    return config.DEFAULT_STAT
