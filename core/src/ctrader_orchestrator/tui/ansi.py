from __future__ import annotations

import shutil
from typing import Iterable


def clear_screen() -> None:
    # ANSI clear + cursor home (works on most terminals).
    print("\033[2J\033[H", end="")


def term_width(default: int = 100) -> int:
    try:
        return max(40, shutil.get_terminal_size((default, 20)).columns)
    except Exception:
        return default


def rule(title: str = "", ch: str = "=") -> str:
    w = term_width()
    if not title:
        return ch * w
    pad = f" {title} "
    if len(pad) >= w:
        return pad[:w]
    left = (w - len(pad)) // 2
    right = w - len(pad) - left
    return (ch * left) + pad + (ch * right)


def progress_bar(done: int, total: int, width: int = 50) -> str:
    if total <= 0:
        total = 1
    pct = max(0.0, min(1.0, done / total))
    filled = int(width * pct)
    return ("█" * filled) + ("░" * (width - filled))


def print_lines(lines: Iterable[str]) -> None:
    for line in lines:
        print(line)

