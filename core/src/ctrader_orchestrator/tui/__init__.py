from __future__ import annotations

from typing import Literal

UiMode = Literal["auto", "ansi", "rich"]


def has_rich() -> bool:
    try:
        import rich  # noqa: F401

        return True
    except Exception:
        return False


def resolve_ui(ui: UiMode) -> Literal["ansi", "rich"]:
    if ui == "ansi":
        return "ansi"
    if ui == "rich":
        if not has_rich():
            raise RuntimeError("Rich UI requested but 'rich' is not installed. Install extras: pip install -e '.[tui]'")
        return "rich"
    return "rich" if has_rich() else "ansi"

