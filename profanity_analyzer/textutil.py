"""Общие текстовые утилиты: числа, плюрализация, подсветка фрагментов."""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from .detector import INSULT, MAT, Match


def fmt_int(value: int) -> str:
    """1234567 -> «1 234 567»."""
    return f"{value:,}".replace(",", " ")


def fmt_dec(value: float, digits: int = 1) -> str:
    """Русская десятичная запятая: 3.45 -> «3,4» (digits=1)."""
    return f"{value:.{digits}f}".replace(".", ",")


def fmt_pct(value: float, digits: int = 1) -> str:
    return fmt_dec(value, digits) + "%"


def plural(number: int, one: str, few: str, many: str) -> str:
    """plural(5, 'мат', 'мата', 'матов') -> 'матов'."""
    n = abs(int(number)) % 100
    if 11 <= n <= 19:
        return many
    last = n % 10
    if last == 1:
        return one
    if 2 <= last <= 4:
        return few
    return many


def decl(number: int, one: str, few: str, many: str) -> str:
    """«12 матов», «1 мат», «3 мата»."""
    return f"{fmt_int(number)} {plural(number, one, few, many)}"


def format_date(dt) -> str:
    if dt is None:
        return "—"
    try:
        return dt.strftime("%d.%m.%Y %H:%M")
    except (ValueError, AttributeError):
        return str(dt)


def highlight_segments(
    text: str,
    matches: Sequence[Match],
    max_length: Optional[int] = 180,
) -> List[Tuple[str, Optional[str]]]:
    """Режет сообщение на куски (текст, категория или None) вокруг первого совпадения.

    Длинные сообщения обрезаются окном вокруг первого мата, чтобы отчёт не раздувался.
    """
    if not text:
        return []
    if not matches:
        clipped = text if not max_length or len(text) <= max_length else text[:max_length] + "…"
        return [(clipped, None)]

    start = 0
    end = len(text)
    if max_length and len(text) > max_length:
        first_start = matches[0].start
        start = max(0, first_start - max_length // 4)
        end = start + max_length
        if end > len(text):
            end = len(text)
            start = max(0, end - max_length)

    segments: List[Tuple[str, Optional[str]]] = []
    pos = start
    if start > 0:
        segments.append(("…", None))
    for match in matches:
        ms = max(match.start, start)
        me = min(match.end, end)
        if ms >= me:
            continue
        if ms > pos:
            segments.append((text[pos:ms], None))
        segments.append((text[ms:me], match.category))
        pos = me
    if pos < end:
        segments.append((text[pos:end], None))
    if end < len(text):
        segments.append(("…", None))
    return segments


def strip_highlight(segments: Sequence[Tuple[str, Optional[str]]]) -> str:
    return "".join(chunk for chunk, _category in segments)


def count_categories(matches: Sequence[Match]) -> Tuple[int, int]:
    mats = sum(1 for m in matches if m.category == MAT)
    insults = sum(1 for m in matches if m.category == INSULT)
    return mats, insults
