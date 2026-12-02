"""Theme registry for the Shipyard reporting skill.

To register a new theme:
1. Add its visual design spec under references/themes/<theme-id>.md and list it in
   references/themes/index.md.
2. Add its renderer module under scripts/themes/<theme_module>.py exposing
   THEME_META (dict with id, name, summary, default_width, default_height) and
   render_document(spec) -> str.
3. Import and register the module in THEMES below.
"""

from __future__ import annotations

from types import ModuleType
from typing import Any

from themes import (
    audit_broadsheet,
    blueprint,
    field_notebook,
    lab_notebook,
    studio_dark,
    whiteboard_marker,
)

DEFAULT_THEME = "audit-broadsheet"

THEMES: dict[str, ModuleType] = {
    audit_broadsheet.THEME_META["id"]: audit_broadsheet,
    blueprint.THEME_META["id"]: blueprint,
    field_notebook.THEME_META["id"]: field_notebook,
    lab_notebook.THEME_META["id"]: lab_notebook,
    studio_dark.THEME_META["id"]: studio_dark,
    whiteboard_marker.THEME_META["id"]: whiteboard_marker,
}


def get_theme(theme_id: str | None) -> ModuleType:
    """Return the theme module for theme_id (defaulting when None/empty)."""
    key = (theme_id or DEFAULT_THEME).strip().lower()
    if key not in THEMES:
        available = ", ".join(sorted(THEMES))
        raise KeyError(f"Unknown theme '{key}'. Available themes: {available}")
    return THEMES[key]


def list_themes() -> list[dict[str, Any]]:
    """Return sorted metadata dicts for all registered themes."""
    return [dict(THEMES[k].THEME_META) for k in sorted(THEMES)]
