"""Category icons for the Textual TUI.

Defaults to clean single-width BMP Unicode symbols so terminal columns stay aligned
even without a Nerd Font. Set ``PEDRI_NERD_FONTS=1`` to use Nerd Font glyphs.
"""

from __future__ import annotations

import os
from typing import Final

CATEGORY_ICONS: Final[dict[str, str]] = {
    "food-drink": "◈",
    "shopping": "◇",
    "transport": "▸",
    "subscriptions": "↻",
    "entertainment": "♪",
    "home": "⌂",
    "bills-fees": "≡",
    "car": "◉",
    "travel": "✈",
    "family-personal": "♡",
    "healthcare": "✚",
    "education": "✎",
    "groceries": "▣",
    "gifts": "✦",
    "sport-hobbies": "▲",
    "beauty": "✧",
    "work": "▤",
    "donations": "❋",
    "other": "•",
    "saved": "◆",
}

NERD_FONT_ICONS: Final[dict[str, str]] = {
    "food-drink": "\uf0f5",
    "shopping": "\uf290",
    "transport": "\uf207",
    "subscriptions": "\uf01e",
    "entertainment": "\uf008",
    "home": "\uf015",
    "bills-fees": "\uf15c",
    "car": "\uf1b9",
    "travel": "\uf072",
    "family-personal": "\uf0c0",
    "healthcare": "\uf21e",
    "education": "\uf19d",
    "groceries": "\uf07a",
    "gifts": "\uf06b",
    "sport-hobbies": "\uf1e3",
    "beauty": "\uf005",
    "work": "\uf0b1",
    "donations": "\uf004",
    "other": "\uf02b",
    "saved": "\uf4b1",
}


def category_icon(slug: str) -> str:
    """Return a compact display glyph for a category slug."""
    use_nerd = os.environ.get("PEDRI_NERD_FONTS", "").strip() == "1"
    table = NERD_FONT_ICONS if use_nerd else CATEGORY_ICONS
    return table.get(slug, "•")


def period_chevrons() -> tuple[str, str]:
    """Return ``(prev_chevron, next_chevron)`` honoring ``PEDRI_NERD_FONTS=1``."""
    use_nerd = os.environ.get("PEDRI_NERD_FONTS", "").strip() == "1"
    if use_nerd:
        return ("\uf053", "\uf054")
    return ("‹", "›")
