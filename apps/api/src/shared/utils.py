import json
from functools import lru_cache
from pathlib import Path
from typing import TypedDict

from core.config import get_settings


class DesignTokens(TypedDict):
    """Typed representation of packages/design-tokens/tokens.json."""

    color: dict[str, str]
    font: dict[str, str]
    radius: dict[str, str]
    space: dict[str, str]


@lru_cache(maxsize=1)
def load_design_tokens(path: Path | None = None) -> DesignTokens:
    """Load shared design tokens JSON for future PDF/report rendering."""
    tokens_path = path or get_settings().design_tokens_path
    with tokens_path.open("r", encoding="utf-8") as handle:
        data: DesignTokens = json.load(handle)
    return data
