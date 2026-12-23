"""Командная строка и интерактивное меню Telegram Profanity Analyzer."""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import __version__
from .analysis import AnalysisResult, ExportError, analyze, get_users, load_export
from .console import (
    C,
    banner,
    configure_stdio,
    print_chat_info,
    print_leaderboard,
    print_user_directory,
    print_user_hits,
    prompt_select_users,
    resolve_selection,
    section,
    setup_console,
)
from .demo import build_demo_export
from .reports import save_reports
from .textutil import fmt_dec

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CANDIDATE_NAMES = ("result.json", "chat.json", "messages.json", "export.json")


def is_frozen() -> bool:
    """True, если программа запущена как собранный exe (PyInstaller)."""
    return bool(getattr(sys, "frozen", False))


def app_dir() -> str:
    """Папка программы: рядом с exe в сборке или корень проекта из исходников."""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return PROJECT_ROOT


def default_out_dir() -> str:
    """Куда сохранять отчёты по умолчанию: reports/ рядом с exe или в текущей папке."""
    if is_frozen():
        return os.path.join(app_dir(), "reports")
    return "reports"


def search_bases() -> List[str]:
    """Где искать result.json: рядом с exe и в текущей папке (или cwd + корень проекта)."""
    if is_frozen():
        ordered = [app_dir(), os.getcwd()]
    else:
        ordered = [os.getcwd(), PROJECT_ROOT]
    unique: List[str] = []
    for base in ordered:
        if base and base not in unique:
            unique.append(base)
    return unique

EXAMPLES = """\
Примеры:
  python main.py result.json --all
  python main.py result.json --users "1,3,даша" --html --open
  python main.py result.json --all --txt --html --json -o reports
  python main.py --demo
  python main.py --demo --all --html --open
  python main.py result.json --list-users
"""

EXE_EXAMPLES = """\
Примеры:
  TelegramProfanityAnalyzer.exe
  TelegramProfanityAnalyzer.exe result.json --all
  TelegramProfanityAnalyzer.exe result.json --users "1,3,даша" --html --open
  TelegramProfanityAnalyzer.exe --demo
  TelegramProfanityAnalyzer.exe --demo --all --html --open
"""


def _clean_path(raw: str) -> str:
    return raw.strip().strip('"').strip("'")


def _resolve_candidate(raw: str) -> Optional[str]:
    """Файл или папка с экспортом -> путь к JSON (или None, если не нашли)."""
    candidate = os.path.abspath(os.path.expanduser(_clean_path(raw)))
    if os.path.isfile(candidate):
        return candidate
    if os.path.isdir(candidate):
        for name in CANDIDATE_NAMES:
            inside = os.path.join(candidate, name)
            if os.path.isfile(inside):
                return inside
        json_files = [
            os.path.join(candidate, entry)
            for entry in os.listdir(candidate)
            if entry.lower().endswith(".json")
        ]
        if len(json_files) == 1:
            return json_files[0]
    return None


def resolve_export_path(explicit: Optional[str], interactive: bool) -> Optional[str]:
    """Ищет экспорт: явный путь -> файл рядом -> интерактивный вопрос.

    Возвращает путь к JSON или None, если пользователь выбрал демо-чат (Enter).
    """
    if explicit is not None:
        resolved = _resolve_candidate(explicit)
        if resolved:
            return resolved
        raise ExportError(
            f"Не нашёл JSON-экспорт по пути: {_clean_path(explicit)}\n"
            "  Укажи файл result.json или папку, в которой он лежит."
        )

    for base in search_bases():
        for name in CANDIDATE_NAMES:
            path = os.path.join(base, name)
            if os.path.isfile(path):
                return path

    if not interactive:
        raise ExportError(
            "Не нашёл result.json. Укажи путь к экспорту:\n"
            "  python main.py path\\to\\result.json --all\n"
            "  или запусти демо: python main.py --demo"
        )

    print(f"  {C.YELLOW}Файл экспорта Telegram (result.json) не найден рядом.{C.RESET}")
    print(f"  {C.WHITE}Перетащи файл сюда или введи путь к нему.{C.RESET}")
    print(f"  {C.DIM}Enter — запустить демо-чат без экспорта, 0 — выход.{C.RESET}\n")
    while True:
        try:
            raw = input(f"  {C.CYAN}Путь > {C.RESET}")
        except (EOFError, KeyboardInterrupt):
            print()
            return None
        cleaned = _clean_path(raw)
        if not cleaned:
            return None
        if cleaned.casefold() in ("0", "q", "exit", "выход"):
            return None
        resolved = _resolve_candidate(cleaned)
        if resolved:
            return resolved
        print(f"  {C.RED}Не нашёл файл или папку с result.json. Попробуй ещё раз.{C.RESET}")


def build_parser() -> argparse.ArgumentParser:
    frozen = is_frozen()
    parser = argparse.ArgumentParser(
        prog=os.path.basename(sys.executable) if frozen else "main.py",
        description="Telegram Profanity Analyzer — кто в вашем чате матерится больше?",
        epilog=EXE_EXAMPLES if frozen else EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "json_path",
        nargs="?",
        help="путь к JSON-экспорту Telegram (файл или папка с result.json)",
    )
    parser.add_argument("-a", "--all", action="store_true", help="считать всех участников без выбора")
    parser.add_argument(
        "-u", "--users", metavar="СПИСОК",
        help="кого считать: номера, диапазоны, часть имени или id (например: 1,3,7 или «вася,петя»)",
    )
    parser.add_argument("--list-users", action="store_true", help="показать участников чата и выйти")
    parser.add_argument("--demo", action="store_true", help="запустить на встроенном демо-чате (экспорт не нужен)")
    parser.add_argument(
        "-o", "--out", default=None, metavar="ПАПКА",
        help="папка для отчётов (по умолчанию: reports рядом с программой)",
    )
    parser.add_argument("--txt", action="store_true", help="сохранить TXT-отчёт")
    parser.add_argument("--html", action="store_true", help="сохранить HTML-отчёт")
    parser.add_argument("--json", dest="json_report", action="store_true", help="сохранить JSON-отчёт")
    parser.add_argument("--open", action="store_true", help="открыть HTML-отчёт в браузере (сохранится в reports/)")
    parser.add_argument(
        "--max-messages", type=int, default=500, metavar="N",
        help="сколько сообщений с матом показывать в HTML на участника (0 — все, по умолчанию 500)",
    )
    parser.add_argument("--top", type=int, default=5, metavar="N", help="сколько топ-слов показывать (по умолчанию 5)")
    parser.add_argument("--no-color", action="store_true", help="отключить цвета")
    parser.add_argument("-q", "--quiet", action="store_true", help="не печатать рейтинг в консоль (только отчёты)")
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def _requested_formats(args: argparse.Namespace) -> List[str]:
    formats: List[str] = []
    if args.html or args.open:
        formats.append("html")
    if args.txt:
        formats.append("txt")
    if args.json_report:
        formats.append("json")
    return formats


def _open_in_browser(path: str) -> bool:
    try:
        webbrowser.open(Path(path).resolve().as_uri())
        return True
    except Exception:
        return False


def _print_error(message: str) -> None:
    print(f"\n  {C.RED}{C.BOLD}Ошибка:{C.RESET} {message}\n", file=sys.stderr)


def _print_saved(paths: Dict[str, str]) -> None:
    for fmt, path in paths.items():
        print(f"  {C.GREEN}✓{C.RESET} {fmt.upper()}-отчёт: {C.WHITE}{path}{C.RESET}")


def _interactive_menu(result: AnalysisResult, args: argparse.Namespace) -> str:
    """Меню после анализа. Возвращает 'users' (выбрать других) или 'exit'."""
    last_paths: Dict[str, str] = {}

    def save(formats: Sequence[str]) -> Dict[str, str]:
        try:
            paths = save_reports(
                result, args.out, formats, top_n=args.top, max_messages=args.max_messages
            )
        except OSError as exc:
            print(f"  {C.RED}Не удалось сохранить отчёт: {exc}{C.RESET}")
            return {}
        _print_saved(paths)
        last_paths.update(paths)
        return paths

    while True:
        print(f"\n  {C.BOLD}{C.WHITE}Что дальше?{C.RESET}")
        print(f"    {C.CYAN}[1]{C.RESET} Показать сообщения с матом")
        print(f"    {C.CYAN}[2]{C.RESET} Сохранить TXT-отчёт")
        print(f"    {C.CYAN}[3]{C.RESET} Сохранить HTML-отчёт (красивый, для друзей)")
        print(f"    {C.CYAN}[4]{C.RESET} Сохранить всё: TXT + HTML + JSON")
        print(f"    {C.CYAN}[5]{C.RESET} Открыть HTML-отчёт в браузере")
        print(f"    {C.CYAN}[6]{C.RESET} Выбрать других участников")
        print(f"    {C.CYAN}[0]{C.RESET} Выход")
        try:
            choice = input(f"\n  {C.CYAN}Выбор > {C.RESET}").strip().casefold()
        except (EOFError, KeyboardInterrupt):
            print()
            return "exit"

        if choice in ("0", "q", "exit", "выход"):
            return "exit"
        if choice in ("6", "назад", "users"):
            return "users"
        if choice == "1":
            print_user_hits(result, interactive=True)
        elif choice == "2":
            save(["txt"])
        elif choice == "3":
            save(["html"])
        elif choice == "4":
            save(["txt", "html", "json"])
        elif choice == "5":
            html_path = last_paths.get("html")
            if not html_path or not os.path.isfile(html_path):
                paths = save(["html"])
                html_path = paths.get("html")
            if html_path:
                if _open_in_browser(html_path):
                    print(f"  {C.GREEN}Открыл в браузере:{C.RESET} {C.WHITE}{os.path.abspath(html_path)}{C.RESET}")
                else:
                    print(f"  {C.YELLOW}Не получилось открыть браузер. Открой вручную:{C.RESET} {os.path.abspath(html_path)}")
        else:
            print(f"  {C.RED}Нет такого пункта — введи цифру от 0 до 6.{C.RESET}")


def run(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdio()  # до parse_args, чтобы --help и ошибки argparse выводились в UTF-8
    parser = build_parser()
    args = parser.parse_args(argv)
    setup_console(no_color=args.no_color)
    if not args.out:
        args.out = default_out_dir()
    stdin_interactive = bool(sys.stdin.isatty())

    # --- загрузка экспорта ---
    source_path: Optional[str] = None
    try:
        if args.demo:
            data = build_demo_export()
        else:
            resolved = resolve_export_path(args.json_path, interactive=stdin_interactive)
            if resolved is None:
                data = build_demo_export()
            else:
                source_path = resolved
                data = load_export(resolved)
    except ExportError as exc:
        _print_error(str(exc))
        return 2

    chat_name = str(data.get("name") or "Чат")
    export_messages = len(data.get("messages", []))
    users = get_users(data)
    if not users:
        _print_error("В экспорте не найдено ни одного сообщения участников.")
        return 2

    if args.list_users:
        banner()
        print_chat_info(chat_name, export_messages, source_path)
        print_user_directory(users, limit=0)
        print()
        return 0

    report_formats = _requested_formats(args)
    non_interactive = bool(args.all or args.users or report_formats or not stdin_interactive)

    if non_interactive:
        if args.users:
            selected, errors = resolve_selection(args.users, users)
            if errors:
                for error in errors:
                    print(f"  {C.RED}✗ {error}{C.RESET}", file=sys.stderr)
                return 2
            if not selected:
                _print_error("Никто не выбран.")
                return 2
        else:
            selected = list(users)

        selected_uids = [row[0] for row in selected]
        result = analyze(data, selected_uids, chat_name=chat_name, source_path=source_path)

        if not args.quiet:
            banner()
            print_chat_info(chat_name, export_messages, source_path)
            print_leaderboard(result, top_n=args.top)

        if report_formats:
            try:
                paths = save_reports(
                    result, args.out, report_formats, top_n=args.top, max_messages=args.max_messages
                )
            except OSError as exc:
                _print_error(f"Не удалось сохранить отчёт: {exc}")
                return 1
            if not args.quiet:
                print()
            _print_saved(paths)
            if args.open and "html" in paths:
                if _open_in_browser(paths["html"]):
                    if not args.quiet:
                        print(f"  {C.DIM}Открываю в браузере…{C.RESET}")
                else:
                    print(f"  {C.YELLOW}Не получилось открыть браузер. Открой вручную:{C.RESET} {os.path.abspath(paths['html'])}")
        elif not args.quiet:
            print(f"\n  {C.DIM}Сохранить отчёт: добавь --html, --txt или --json (например: --html --open).{C.RESET}\n")
        return 0

    # --- интерактивный режим ---
    banner()
    print_chat_info(chat_name, export_messages, source_path)
    while True:
        selected = prompt_select_users(users)
        if not selected:
            print(f"\n  {C.DIM}Пока! 👋{C.RESET}\n")
            return 0

        selected_uids = [row[0] for row in selected]
        print(f"\n  {C.YELLOW}⏳ Анализирую сообщения…{C.RESET}", end="", flush=True)
        result = analyze(data, selected_uids, chat_name=chat_name, source_path=source_path)
        print(f"\r  {C.GREEN}✓ Готово за {fmt_dec(result.elapsed, 2)} с!{C.RESET}                                  ")

        print_leaderboard(result, top_n=args.top)
        action = _interactive_menu(result, args)
        if action == "exit":
            print(f"\n  {C.DIM}Пока! 👋{C.RESET}\n")
            return 0
        print()
        section(f"ВЫБОР УЧАСТНИКОВ")


def main(argv: Optional[Sequence[str]] = None) -> int:
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    try:
        code = run(raw_argv)
    except KeyboardInterrupt:
        print(f"\n\n  {C.DIM}Прервано пользователем.{C.RESET}\n")
        code = 130
    # exe, запущенный двойным кликом без аргументов: не даём окну закрыться при ошибке
    if is_frozen() and not raw_argv and code != 0:
        try:
            input("\n  Нажми Enter, чтобы закрыть окно…")
        except Exception:
            pass
    return code


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
