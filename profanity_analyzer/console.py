"""Красивый вывод в консоль: баннер, выбор участников, рейтинг, номинации."""
from __future__ import annotations

import os
import re
import sys
from typing import List, Optional, Sequence, Tuple

from . import __version__
from .analysis import AnalysisResult, MessageHit, UserStats
from .detector import INSULT, MAT
from .textutil import (
    decl,
    fmt_dec,
    fmt_int,
    fmt_pct,
    format_date,
    highlight_segments,
    plural,
)

_CODES = {
    "RESET": "\033[0m",
    "BOLD": "\033[1m",
    "DIM": "\033[2m",
    "ITALIC": "\033[3m",
    "UNDERLINE": "\033[4m",
    "RED": "\033[91m",
    "GREEN": "\033[92m",
    "YELLOW": "\033[93m",
    "BLUE": "\033[94m",
    "MAGENTA": "\033[95m",
    "CYAN": "\033[96m",
    "WHITE": "\033[97m",
    "ORANGE": "\033[38;5;208m",
    "GRAY": "\033[90m",
}


class _Palette:
    """Цвета ANSI; при выключенном цвете атрибуты возвращают пустую строку."""

    def __init__(self) -> None:
        self.enabled = True

    def __getattr__(self, name: str) -> str:
        if name.startswith("_"):
            raise AttributeError(name)
        code = _CODES.get(name)
        if code is None:
            raise AttributeError(name)
        return code if self.enabled else ""


C = _Palette()
UNICODE_OK = True


def _enable_windows_vt() -> bool:
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if mode.value & 0x0004:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def configure_stdio() -> None:
    """UTF-8 для stdout/stderr, чтобы кириллица и эмодзи не ломались в Windows-консоли."""
    global UNICODE_OK
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    encoding = (getattr(sys.stdout, "encoding", "") or "").lower()
    UNICODE_OK = "utf" in encoding


def setup_console(no_color: bool = False) -> None:
    """UTF-8 для stdout/stderr и включение цветов (Windows VT, NO_COLOR, FORCE_COLOR)."""
    configure_stdio()

    if no_color or os.environ.get("NO_COLOR"):
        C.enabled = False
        return
    if os.environ.get("FORCE_COLOR"):
        C.enabled = True
        return
    if not sys.stdout.isatty():
        C.enabled = False
        return
    if os.name == "nt":
        C.enabled = _enable_windows_vt()
    else:
        C.enabled = True


def icon(emoji: str, fallback: str = "*") -> str:
    return emoji if UNICODE_OK else fallback


BANNER_LINES = (
    " ╔╦╗╔═╗╔╦╗  ╔═╗╔═╗╔═╗╔╗╔╔╗╔╔═╗╦═╗",
    " ║║║╠═╣ ║   ╚═╗║  ╠═╣║║║║║║║╣ ╠╦╝",
    " ╩ ╩╩ ╩ ╩   ╚═╝╚═╝╩ ╩╝╚╝╝╚╝╚═╝╩╚═",
)
_BANNER_COLORS = ("RED", "YELLOW", "CYAN")


def banner() -> None:
    print()
    for line, color_name in zip(BANNER_LINES, _BANNER_COLORS):
        color = getattr(C, color_name)
        print(f"  {color}{C.BOLD}{line}{C.RESET}")
    print(f"  {C.DIM}Кто матерится больше? · анализатор мата в Telegram-чатах{C.RESET}")
    print(f"  {C.DIM}v{__version__} · by lmuerte{C.RESET}")
    print()


def section(title: str) -> None:
    print(f"\n  {C.BOLD}{C.WHITE}{title}{C.RESET}")
    print(f"  {C.DIM}{'─' * 62}{C.RESET}")


def print_chat_info(chat_name: str, export_messages: int, source_path: Optional[str] = None) -> None:
    print(f"  {C.CYAN}Чат:{C.RESET} {C.WHITE}{C.BOLD}{chat_name}{C.RESET}")
    print(f"  {C.CYAN}Сообщений в экспорте:{C.RESET} {fmt_int(export_messages)}")
    if source_path:
        print(f"  {C.CYAN}Источник:{C.RESET} {C.DIM}{os.path.basename(source_path)}{C.RESET}")
    print()


def print_user_directory(users: Sequence[Tuple[str, str, int]], limit: int = 30) -> None:
    """Печатает нумерованный список участников (uid, имя, число сообщений)."""
    print(f"\n  {C.BOLD}{C.WHITE}{icon('👥 ', '')}УЧАСТНИКИ ЧАТА — {len(users)}{C.RESET}\n")
    shown = users[:limit] if limit and len(users) > limit else users
    for index, (uid, name, count) in enumerate(users):
        if index >= len(shown):
            break
        number = f"{C.CYAN}[{index + 1:>3}]{C.RESET}"
        messages = f"{C.DIM}{decl(count, 'сообщение', 'сообщения', 'сообщений')}{C.RESET}"
        uid_text = f"{C.GRAY}({uid}){C.RESET}"
        print(f"  {number} {C.WHITE}{name}{C.RESET}  {C.DIM}·{C.RESET}  {messages}  {uid_text}")
    if len(users) > len(shown):
        print(f"  {C.DIM}…и ещё {len(users) - len(shown)}. Введите часть имени для поиска.{C.RESET}")


def resolve_selection(
    spec: str,
    users: Sequence[Tuple[str, str, int]],
) -> Tuple[List[Tuple[str, str, int]], List[str]]:
    """Разбирает выбор вида «1,3,7», «1-5», «вася», «all» / «все».

    Возвращает (выбранные участники, список ошибок). При ошибках выбор пустой.
    """
    total = len(users)
    chosen: List[int] = []
    errors: List[str] = []

    def add_index(index: int) -> None:
        if index not in chosen:
            chosen.append(index)

    parts = [part.strip() for part in spec.split(",") if part.strip()]
    if not parts:
        return [], ["Пустой выбор"]

    for part in parts:
        low = part.casefold()
        if low in ("all", "все", "всё", "*"):
            for index in range(total):
                add_index(index)
            continue
        if re.fullmatch(r"[\d\s\-–]+", part) and any(ch.isdigit() for ch in part):
            for match in re.finditer(r"(\d+)\s*[-–]\s*(\d+)|(\d+)", part):
                if match.group(1):
                    start, end = int(match.group(1)), int(match.group(2))
                    if start > end:
                        start, end = end, start
                    if start < 1 or end > total:
                        errors.append(f"Диапазон {start}-{end} вне списка (1-{total})")
                        continue
                    for index in range(start - 1, end):
                        add_index(index)
                else:
                    number = int(match.group(3))
                    if 1 <= number <= total:
                        add_index(number - 1)
                    else:
                        errors.append(f"Номер {number} вне списка (1-{total})")
            continue
        query = low.strip()
        found = [
            index
            for index, (uid, name, _count) in enumerate(users)
            if query in name.casefold() or query in uid.casefold()
        ]
        if not found:
            errors.append(f"Не нашёл участника «{part}»")
        else:
            for index in found:
                add_index(index)

    if errors:
        return [], errors
    chosen.sort()
    return [users[index] for index in chosen], []


def prompt_select_users(users: Sequence[Tuple[str, str, int]]) -> List[Tuple[str, str, int]]:
    """Интерактивный выбор участников. Пустой список = выход."""
    print_user_directory(users)
    print(f"\n  {C.YELLOW}Как выбрать:{C.RESET} номера через запятую {C.WHITE}1,3,7{C.RESET}, "
          f"диапазон {C.WHITE}1-5{C.RESET}, часть имени {C.WHITE}вася{C.RESET} или {C.WHITE}all{C.RESET} — все.")
    while True:
        try:
            spec = input(f"\n  {C.CYAN}Выбор > {C.RESET}").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return []
        if not spec:
            continue
        if spec.casefold() in ("q", "quit", "exit", "0", "выход"):
            return []
        selected, errors = resolve_selection(spec, users)
        if errors:
            for error in errors:
                print(f"  {C.RED}✗ {error}{C.RESET}")
            continue
        if not selected:
            print(f"  {C.RED}Ничего не выбрано{C.RESET}")
            continue
        return selected


_RANK_COLOR_NAMES = ("YELLOW", "WHITE", "ORANGE", "CYAN", "MAGENTA", "GREEN", "BLUE", "RED")


def _rank_color(place: int) -> str:
    return getattr(C, _RANK_COLOR_NAMES[(place - 1) % len(_RANK_COLOR_NAMES)])


def _place_label(place: int) -> str:
    if UNICODE_OK:
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        medal = medals.get(place)
        return f"#{place} {medal}" if medal else f"#{place}"
    return f"#{place}"


def _bar(count: int, max_count: int, width: int = 26) -> str:
    if count <= 0 or max_count <= 0:
        return ""
    filled = max(1, int(round(count / max_count * width)))
    return "█" * filled


def render_message(hit: MessageHit, max_length: int = 180) -> str:
    """Текст сообщения с подсвеченными матами/оскорблениями для консоли."""
    chunks: List[str] = []
    for chunk, category in highlight_segments(hit.text, hit.matches, max_length):
        chunk = chunk.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
        if category == MAT:
            chunks.append(f"{C.RED}{C.BOLD}{chunk}{C.RESET}")
        elif category == INSULT:
            chunks.append(f"{C.ORANGE}{C.BOLD}{chunk}{C.RESET}")
        else:
            chunks.append(chunk)
    return "".join(chunks)


def print_leaderboard(result: AnalysisResult, top_n: int = 5, show_awards: bool = True) -> None:
    """Рейтинг участников с полосками, процентами и топ-словами."""
    ranking = result.ranking
    max_count = max((user.mat_count for user in ranking), default=0)

    section(f"{icon('🏆 ', '')}РЕЙТИНГ: КТО МАТЕРИТСЯ БОЛЬШЕ")

    for place, user in enumerate(ranking, start=1):
        color = _rank_color(place)
        bar = _bar(user.mat_count, max_count)
        bar_part = f"{color}{bar}{C.RESET} " if bar else ""
        count_text = f"{decl(user.mat_count, 'мат', 'мата', 'матов')}"
        print(f"  {color}{C.BOLD}{_place_label(place)}{C.RESET}  {color}{C.BOLD}{user.display_name}{C.RESET}")
        print(
            f"      {bar_part}{color}{C.BOLD}{count_text}{C.RESET} {C.DIM}·{C.RESET} "
            f"{fmt_pct(user.share)} сообщений {C.DIM}·{C.RESET} {fmt_dec(user.rate)} матов / 100 сообщ."
        )
        if user.mat_count > 0:
            meta: List[str] = [f"любимое слово: «{user.favorite}» ×{fmt_int(user.top_words[0][1])}"]
            if user.insult_count:
                meta.append(f"оскорблений: {fmt_int(user.insult_count)}")
            if user.max_streak >= 3:
                meta.append(f"серия: {user.max_streak} подряд")
            print(f"      {C.DIM}{' · '.join(meta)}{C.RESET}")
        elif user.insult_count > 0:
            print(f"      {C.DIM}матов нет, но оскорблений: {fmt_int(user.insult_count)}{C.RESET}")
        else:
            print(f"      {C.GREEN}😇 ни одного мата — святоша{C.RESET}")
        print()

    print(f"  {C.DIM}{'─' * 62}{C.RESET}")
    print(
        f"  {C.WHITE}Итого:{C.RESET} {C.RED}{C.BOLD}{decl(result.total_mat, 'мат', 'мата', 'матов')}{C.RESET} "
        f"{C.DIM}·{C.RESET} {decl(result.total_profane_messages, 'сообщение', 'сообщения', 'сообщений')} с матом "
        f"({fmt_pct(result.overall_share)}) {C.DIM}·{C.RESET} {len(result.users)} "
        f"{plural(len(result.users), 'участник', 'участника', 'участников')}"
    )

    top_words = result.top_words[:top_n]
    if top_words:
        words = " · ".join(f"{word} ×{fmt_int(count)}" for word, count in top_words)
        print(f"  {C.DIM}Топ-слова:{C.RESET} {words}")
    if result.total_mat == 0:
        print(f"  {C.GREEN}😇 В этой компании никто не матерится — подозрительно чисто!{C.RESET}")

    if show_awards:
        print_awards(result)


def print_awards(result: AnalysisResult) -> None:
    awards = result.awards
    lines: List[str] = []
    if awards.champion is not None:
        champ = awards.champion
        lines.append(
            f"  {C.YELLOW}{icon('🥇', '')} Мат-чемпион:{C.RESET} {C.BOLD}{champ.display_name}{C.RESET} — "
            f"{decl(champ.mat_count, 'мат', 'мата', 'матов')} ({fmt_dec(champ.rate)} на 100 сообщений)"
        )
    if awards.density is not None:
        dense = awards.density
        lines.append(
            f"  {C.ORANGE}{icon('🔥', '')} Максимальная плотность:{C.RESET} {C.BOLD}{dense.display_name}{C.RESET} — "
            f"{fmt_dec(dense.rate)} матов на 100 сообщений"
        )
    if awards.marathon is not None:
        runner = awards.marathon
        lines.append(
            f"  {C.CYAN}{icon('🏃', '')} Марафон:{C.RESET} {C.BOLD}{runner.display_name}{C.RESET} — "
            f"{runner.max_streak} {plural(runner.max_streak, 'сообщение', 'сообщения', 'сообщений')} подряд с матом"
        )
    if awards.saints:
        names = ", ".join(user.display_name for user in awards.saints[:8])
        if len(awards.saints) > 8:
            names += f" и ещё {len(awards.saints) - 8}"
        lines.append(f"  {C.GREEN}{icon('😇', '')} Святоши:{C.RESET} {names}")
    if not lines:
        return
    print(f"\n  {C.BOLD}{C.WHITE}{icon('🏅 ', '')}НОМИНАЦИИ{C.RESET}")
    for line in lines:
        print(line)


def print_user_hits(result: AnalysisResult, interactive: bool = False, page_size: int = 20) -> None:
    """Печатает сообщения с матом по участникам (с постраничной паузой в интерактиве)."""
    section(f"{icon('📜 ', '')}СООБЩЕНИЯ С МАТОМ")
    any_hits = False
    for place, user in enumerate(result.ranking, start=1):
        if not user.hits:
            continue
        any_hits = True
        color = _rank_color(place)
        print(
            f"\n  {color}{C.BOLD}{user.display_name}{C.RESET} {C.DIM}— "
            f"{decl(user.mat_count, 'мат', 'мата', 'матов')}, "
            f"{decl(len(user.hits), 'сообщение', 'сообщения', 'сообщений')} с матом{C.RESET}"
        )
        shown = 0
        stopped = False
        for hit in user.hits:
            date_text = format_date(hit.date) if hit.date else (hit.date_raw or "—")
            print(f"  {C.DIM}{date_text}{C.RESET}  {render_message(hit)}")
            shown += 1
            if interactive and shown % page_size == 0:
                try:
                    answer = input(f"  {C.DIM}── Enter — далее, q — стоп ──{C.RESET}").strip().casefold()
                except (EOFError, KeyboardInterrupt):
                    print()
                    return
                if answer in ("q", "й", "стоп", "stop"):
                    stopped = True
                    break
        if stopped:
            print(f"\n  {C.DIM}Показ остановлен.{C.RESET}")
            return
    if not any_hits:
        print(f"\n  {C.DIM}Сообщений с матом нет.{C.RESET}")
    else:
        print()
