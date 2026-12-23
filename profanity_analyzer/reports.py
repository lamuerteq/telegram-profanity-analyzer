"""Экспорт отчётов: TXT, JSON и красивый HTML (см. html_report.py)."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .analysis import AnalysisResult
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

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "c", "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "",
    "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def slugify(name: str, max_length: int = 40) -> str:
    """«Друзья 💀» -> «druzya» (для имени файла отчёта)."""
    out: List[str] = []
    for ch in str(name).lower():
        if ch in _TRANSLIT:
            out.append(_TRANSLIT[ch])
        elif ch.isalnum() and ord(ch) < 128:
            out.append(ch)
        elif ch in (" ", "-", "_"):
            out.append("_")
    slug = re.sub(r"_+", "_", "".join(out)).strip("_")
    return slug[:max_length] or "chat"


def make_report_paths(
    result: AnalysisResult,
    out_dir: str,
    formats: Sequence[str],
    timestamp: Optional[datetime] = None,
) -> Dict[str, str]:
    stamp = (timestamp or datetime.now()).strftime("%Y%m%d_%H%M%S")
    slug = slugify(result.chat_name)
    paths: Dict[str, str] = {}
    for fmt in formats:
        if fmt not in ("html", "txt", "json"):
            raise ValueError(f"Неизвестный формат отчёта: {fmt}")
        paths[fmt] = os.path.join(out_dir, f"report_{slug}_{stamp}.{fmt}")
    return paths


def _clean_inline(text: str) -> str:
    return text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")


def _mark_txt(hit, max_length: int = 220) -> str:
    parts: List[str] = []
    for chunk, category in highlight_segments(hit.text, hit.matches, max_length):
        chunk = _clean_inline(chunk)
        if category == MAT:
            parts.append(f"**{chunk}**")
        elif category == INSULT:
            parts.append(f"*{chunk}*")
        else:
            parts.append(chunk)
    return "".join(parts)


def build_txt(result: AnalysisResult, top_n: int = 5) -> str:
    """Текстовый отчёт: шапка, рейтинг, номинации, топ-слова и все сообщения с матом."""
    lines: List[str] = []
    add = lines.append

    add("=" * 78)
    add(f"  МАТ-ОТЧЁТ: «{result.chat_name}»")
    add("=" * 78)
    add(f"Сформировано:            {result.generated_at.strftime('%d.%m.%Y %H:%M:%S')}")
    if result.source_path:
        add(f"Источник:                {result.source_path}")
    add(f"Сообщений в экспорте:    {fmt_int(result.export_total_messages)}")
    add(
        f"Проанализировано:        {decl(result.total_messages, 'сообщение', 'сообщения', 'сообщений')} "
        f"от {len(result.users)} {plural(len(result.users), 'участника', 'участников', 'участников')}"
    )
    add(f"Найдено матов:           {decl(result.total_mat, 'мат', 'мата', 'матов')}")
    add(f"Оскорблений:             {decl(result.total_insults, 'оскорбление', 'оскорбления', 'оскорблений')}")
    add(
        f"Сообщений с матом:       {decl(result.total_profane_messages, 'сообщение', 'сообщения', 'сообщений')} "
        f"({fmt_pct(result.overall_share)} всех сообщений)"
    )
    add(f"Матов на 100 сообщений:  {fmt_dec(result.overall_rate)}")
    add("")

    add("РЕЙТИНГ УЧАСТНИКОВ")
    add("-" * 78)
    for place, user in enumerate(result.ranking, start=1):
        favorite = ""
        if user.favorite:
            favorite = f" | любимое слово: «{user.favorite}» ×{fmt_int(user.top_words[0][1])}"
        add(
            f"{place:>3}. {user.display_name} — {decl(user.mat_count, 'мат', 'мата', 'матов')} | "
            f"{fmt_pct(user.share)} сообщений | {fmt_dec(user.rate)} матов/100 сообщ. | "
            f"оскорблений: {fmt_int(user.insult_count)} | сообщений: {fmt_int(user.messages)}{favorite}"
        )
    add("")

    awards = result.awards
    award_lines: List[str] = []
    if awards.champion is not None:
        champ = awards.champion
        award_lines.append(
            f"  Мат-чемпион: {champ.display_name} — {decl(champ.mat_count, 'мат', 'мата', 'матов')} "
            f"({fmt_dec(champ.rate)} на 100 сообщений)"
        )
    if awards.density is not None:
        award_lines.append(
            f"  Максимальная плотность: {awards.density.display_name} — {fmt_dec(awards.density.rate)} матов на 100 сообщений"
        )
    if awards.marathon is not None:
        award_lines.append(f"  Марафон: {awards.marathon.display_name} — {awards.marathon.max_streak} сообщений подряд с матом")
    if awards.saints:
        award_lines.append("  Святоши: " + ", ".join(user.display_name for user in awards.saints))
    if award_lines:
        add("НОМИНАЦИИ")
        add("-" * 78)
        lines.extend(award_lines)
        add("")

    top_words = result.top_words_with_category(top_n)
    if top_words:
        add(f"ТОП-СЛОВА ЧАТА (по корням, топ-{len(top_words)})")
        add("-" * 78)
        for word, count, category in top_words:
            label = "мат" if category == MAT else "оскорбление"
            add(f"  {word} — {fmt_int(count)} ({label})")
        add("")

    add("СООБЩЕНИЯ С МАТОМ")
    add("=" * 78)
    any_hits = False
    for user in result.ranking:
        if not user.hits:
            continue
        any_hits = True
        add("")
        add(
            f">>> {user.display_name} — {decl(user.mat_count, 'мат', 'мата', 'матов')}, "
            f"{decl(len(user.hits), 'сообщение', 'сообщения', 'сообщений')} с матом"
        )
        add("-" * 78)
        for hit in user.hits:
            date_text = format_date(hit.date) if hit.date else (hit.date_raw or "—")
            add(f"  [{date_text}] {_mark_txt(hit)}")
    if not any_hits:
        add("")
        add("  Сообщений с матом не найдено.")
    add("")
    add("=" * 78)
    add(f"  Telegram Profanity Analyzer v{__version__} · **мат** · *оскорбление*")
    add("=" * 78)
    return "\n".join(lines) + "\n"


def build_json(result: AnalysisResult) -> str:
    """Машиночитаемый отчёт: та же статистика + все найденные сообщения."""
    ranking_index = {user.uid: place for place, user in enumerate(result.ranking, start=1)}
    payload: Dict[str, Any] = {
        "version": __version__,
        "generated_at": result.generated_at.isoformat(timespec="seconds"),
        "chat": {
            "name": result.chat_name,
            "source": result.source_path,
            "export_messages": result.export_total_messages,
        },
        "totals": {
            "messages": result.total_messages,
            "chars": result.total_chars,
            "mat_count": result.total_mat,
            "insult_count": result.total_insults,
            "profane_messages": result.total_profane_messages,
            "insult_messages": result.total_insult_messages,
            "profane_share_percent": round(result.overall_share, 2),
            "mat_per_100_messages": round(result.overall_rate, 2),
            "participants": len(result.users),
        },
        "top_words": [
            {"word": word, "count": count, "category": category}
            for word, count, category in result.top_words_with_category()
        ],
        "awards": {
            "champion": result.awards.champion.display_name if result.awards.champion else None,
            "density": result.awards.density.display_name if result.awards.density else None,
            "marathon": result.awards.marathon.display_name if result.awards.marathon else None,
            "saints": [user.display_name for user in result.awards.saints],
        },
        "users": [],
    }
    for user in result.ranking:
        payload["users"].append(
            {
                "rank": ranking_index[user.uid],
                "uid": user.uid,
                "name": user.name,
                "display_name": user.display_name,
                "messages": user.messages,
                "chars": user.chars,
                "mat_count": user.mat_count,
                "insult_count": user.insult_count,
                "profane_messages": user.profane_messages,
                "insult_messages": user.insult_messages,
                "profane_share_percent": round(user.share, 2),
                "mat_per_100_messages": round(user.rate, 2),
                "mat_per_1000_chars": round(user.per_1000_chars, 2),
                "max_streak": user.max_streak,
                "favorite": user.favorite,
                "top_words": [{"word": word, "count": count} for word, count in user.top_words],
                "hits": [
                    {
                        "date": hit.date.isoformat(timespec="seconds") if hit.date else None,
                        "text": hit.text,
                        "matches": [
                            {
                                "start": m.start,
                                "end": m.end,
                                "raw": m.raw,
                                "family": m.family,
                                "category": m.category,
                            }
                            for m in hit.matches
                        ],
                    }
                    for hit in user.hits
                ],
            }
        )
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def build_report(result: AnalysisResult, fmt: str, top_n: int = 5, max_messages: int = 500) -> str:
    if fmt == "txt":
        return build_txt(result, top_n=max(top_n, 5))
    if fmt == "json":
        return build_json(result)
    if fmt == "html":
        from .html_report import build_html

        return build_html(result, top_n=max(top_n, 10), max_messages=max_messages)
    raise ValueError(f"Неизвестный формат отчёта: {fmt}")


def save_reports(
    result: AnalysisResult,
    out_dir: str,
    formats: Sequence[str],
    top_n: int = 5,
    max_messages: int = 500,
) -> Dict[str, str]:
    """Сохраняет отчёты и возвращает {формат: путь}."""
    os.makedirs(out_dir, exist_ok=True)
    paths = make_report_paths(result, out_dir, formats)
    for fmt, path in paths.items():
        content = build_report(result, fmt, top_n=top_n, max_messages=max_messages)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    return paths
