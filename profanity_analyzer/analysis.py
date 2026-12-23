"""Загрузка JSON-экспорта Telegram, анализ сообщений и расчёт рейтинга."""
from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .detector import FAMILY_CATEGORIES, INSULT, MAT, Match, scan_text

FAMILY_CATEGORY: Dict[str, str] = FAMILY_CATEGORIES


class ExportError(ValueError):
    """Понятная ошибка чтения экспорта Telegram."""


def extract_text(msg: Dict[str, Any]) -> str:
    """Достаёт текст сообщения из экспорта Telegram (строка или список сущностей)."""
    text = msg.get("text", "")
    if isinstance(text, str):
        return text
    if isinstance(text, list):
        parts: List[str] = []
        for item in text:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                value = item.get("text", "")
                if isinstance(value, str):
                    parts.append(value)
        # Важно: склеиваем без пробела, пробелы уже содержатся в кусках текста.
        return "".join(parts)
    return ""


def parse_date(msg: Dict[str, Any]) -> Optional[datetime]:
    raw = msg.get("date")
    if isinstance(raw, str) and raw.strip():
        value = raw.strip()
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    ts = msg.get("date_unixtime")
    if ts is not None:
        try:
            return datetime.fromtimestamp(int(ts))
        except (ValueError, OSError, OverflowError):
            return None
    return None


def validate_export(data: Any) -> Dict[str, Any]:
    if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
        raise ExportError(
            "В файле нет списка messages — это точно JSON-экспорт Telegram? "
            "В Telegram Desktop: ⋮ → Export chat history → формат JSON."
        )
    return data


def load_export(path: str) -> Dict[str, Any]:
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except FileNotFoundError:
        raise ExportError(f"Файл не найден: {path}")
    except UnicodeDecodeError:
        raise ExportError("Не удалось прочитать файл как UTF-8. Это точно JSON-экспорт Telegram?")
    except json.JSONDecodeError as exc:
        raise ExportError(f"Файл повреждён или это не JSON (строка {exc.lineno}, столбец {exc.colno}).")
    except OSError as exc:
        raise ExportError(f"Не удалось открыть файл: {exc}")
    return validate_export(data)


def is_message(msg: Any) -> bool:
    if not isinstance(msg, dict):
        return False
    return msg.get("type", "message") != "service"


def get_users(data: Dict[str, Any]) -> List[Tuple[str, str, int]]:
    """Список участников: (uid, имя, число сообщений), по алфавиту."""
    names: Dict[str, str] = {}
    counts: Counter = Counter()
    for msg in data["messages"]:
        if not is_message(msg):
            continue
        name = msg.get("from")
        uid = msg.get("from_id")
        if not uid and not name:
            continue
        if not uid:
            uid = "name:" + str(name)
        if not name:
            name = str(uid)
        names[uid] = str(name)
        counts[uid] += 1
    rows = [(uid, name, counts[uid]) for uid, name in names.items()]
    rows.sort(key=lambda row: (row[1].casefold(), row[0]))
    return rows


def message_uid(msg: Dict[str, Any]) -> Optional[str]:
    uid = msg.get("from_id")
    if uid:
        return str(uid)
    name = msg.get("from")
    if name:
        return "name:" + str(name)
    return None


@dataclass
class MessageHit:
    """Сообщение, в котором нашёлся хотя бы один мат."""

    date: Optional[datetime]
    date_raw: str
    text: str
    matches: List[Match]


@dataclass
class UserStats:
    uid: str
    name: str
    display_name: str = ""
    messages: int = 0
    chars: int = 0
    mat_count: int = 0
    insult_count: int = 0
    profane_messages: int = 0
    insult_messages: int = 0
    family_counts: Counter = field(default_factory=Counter)
    hits: List[MessageHit] = field(default_factory=list)
    max_streak: int = 0
    first_mat: Optional[datetime] = None
    last_mat: Optional[datetime] = None

    @property
    def share(self) -> float:
        """Доля сообщений с матом, %."""
        return (self.profane_messages / self.messages * 100.0) if self.messages else 0.0

    @property
    def rate(self) -> float:
        """Матов на 100 сообщений."""
        return (self.mat_count / self.messages * 100.0) if self.messages else 0.0

    @property
    def per_1000_chars(self) -> float:
        return (self.mat_count / self.chars * 1000.0) if self.chars else 0.0

    @property
    def top_words(self) -> List[Tuple[str, int]]:
        return sorted(self.family_counts.items(), key=lambda item: (-item[1], item[0]))

    @property
    def favorite(self) -> Optional[str]:
        top = self.top_words
        return top[0][0] if top else None


@dataclass
class Awards:
    champion: Optional[UserStats] = None
    density: Optional[UserStats] = None
    marathon: Optional[UserStats] = None
    saints: List[UserStats] = field(default_factory=list)


@dataclass
class AnalysisResult:
    chat_name: str
    source_path: Optional[str]
    export_total_messages: int
    generated_at: datetime
    users: List[UserStats]
    ranking: List[UserStats]
    awards: Awards
    elapsed: float = 0.0

    @property
    def total_messages(self) -> int:
        return sum(u.messages for u in self.users)

    @property
    def total_chars(self) -> int:
        return sum(u.chars for u in self.users)

    @property
    def total_mat(self) -> int:
        return sum(u.mat_count for u in self.users)

    @property
    def total_insults(self) -> int:
        return sum(u.insult_count for u in self.users)

    @property
    def total_profane_messages(self) -> int:
        return sum(u.profane_messages for u in self.users)

    @property
    def total_insult_messages(self) -> int:
        return sum(u.insult_messages for u in self.users)

    @property
    def overall_share(self) -> float:
        """Доля сообщений с матом среди выбранных участников, %."""
        return (self.total_profane_messages / self.total_messages * 100.0) if self.total_messages else 0.0

    @property
    def overall_rate(self) -> float:
        """Матов на 100 сообщений среди выбранных участников."""
        return (self.total_mat / self.total_messages * 100.0) if self.total_messages else 0.0

    @property
    def top_words(self) -> List[Tuple[str, int]]:
        total: Counter = Counter()
        for user in self.users:
            total.update(user.family_counts)
        return sorted(total.items(), key=lambda item: (-item[1], item[0]))

    def top_words_with_category(self, limit: Optional[int] = None) -> List[Tuple[str, int, str]]:
        rows: List[Tuple[str, int, str]] = []
        for word, count in self.top_words[:limit] if limit else self.top_words:
            rows.append((word, count, FAMILY_CATEGORY.get(word, MAT)))
        return rows


def rank_users(users: Sequence[UserStats]) -> List[UserStats]:
    return sorted(
        users,
        key=lambda u: (-u.mat_count, -u.rate, -u.insult_count, -u.profane_messages, u.display_name.casefold()),
    )


def compute_awards(users: Sequence[UserStats], ranking: Sequence[UserStats]) -> Awards:
    awards = Awards()
    if ranking and ranking[0].mat_count > 0:
        awards.champion = ranking[0]

    # «Плотность» считаем только среди тех, у кого достаточно сообщений для статистики.
    eligible = [u for u in users if u.mat_count > 0 and u.messages >= 10]
    if not eligible:
        eligible = [u for u in users if u.mat_count > 0 and u.messages >= 5]
    if eligible:
        awards.density = sorted(eligible, key=lambda u: (-u.rate, -u.mat_count, u.display_name.casefold()))[0]

    marathon = [u for u in users if u.max_streak >= 3]
    if marathon:
        awards.marathon = sorted(marathon, key=lambda u: (-u.max_streak, -u.mat_count, u.display_name.casefold()))[0]

    awards.saints = [u for u in ranking if u.mat_count == 0 and u.messages > 0]
    return awards


def analyze(
    data: Dict[str, Any],
    selected_uids: Sequence[str],
    chat_name: Optional[str] = None,
    source_path: Optional[str] = None,
) -> AnalysisResult:
    """Считает статистику по выбранным участникам за один проход по сообщениям."""
    validate_export(data)
    started = time.perf_counter()

    known = {uid: name for uid, name, _count in get_users(data)}
    by_uid: Dict[str, UserStats] = {}
    users: List[UserStats] = []
    for uid in selected_uids:
        if uid in by_uid:
            continue
        stats = UserStats(uid=uid, name=known.get(uid, uid))
        by_uid[uid] = stats
        users.append(stats)

    # Одинаковые имена (тёзки) различаем по id.
    name_counts = Counter(u.name for u in users)
    for user in users:
        user.display_name = user.name if name_counts[user.name] == 1 else f"{user.name} ({user.uid})"

    streak: Dict[str, int] = {uid: 0 for uid in by_uid}

    for msg in data["messages"]:
        if not is_message(msg):
            continue
        uid = message_uid(msg)
        if uid is None or uid not in by_uid:
            continue
        user = by_uid[uid]
        user.messages += 1
        text = extract_text(msg)
        if text:
            user.chars += len(text)
        matches = scan_text(text) if text else []
        if not matches:
            streak[uid] = 0
            continue

        mat_matches = [m for m in matches if m.category == MAT]
        insult_matches = [m for m in matches if m.category == INSULT]

        if insult_matches:
            user.insult_count += len(insult_matches)
            user.insult_messages += 1

        if not mat_matches:
            streak[uid] = 0
            continue

        dt = parse_date(msg)
        date_raw = str(msg.get("date", "") or "")
        user.profane_messages += 1
        user.mat_count += len(mat_matches)
        for match in mat_matches:
            user.family_counts[match.family] += 1
        user.hits.append(MessageHit(date=dt, date_raw=date_raw, text=text, matches=matches))
        if dt is not None:
            if user.first_mat is None or dt < user.first_mat:
                user.first_mat = dt
            if user.last_mat is None or dt > user.last_mat:
                user.last_mat = dt
        streak[uid] += 1
        if streak[uid] > user.max_streak:
            user.max_streak = streak[uid]

    ranking = rank_users(users)
    awards = compute_awards(users, ranking)
    elapsed = time.perf_counter() - started
    return AnalysisResult(
        chat_name=str(chat_name or data.get("name") or "Чат"),
        source_path=source_path,
        export_total_messages=len(data["messages"]),
        generated_at=datetime.now(),
        users=users,
        ranking=ranking,
        awards=awards,
        elapsed=elapsed,
    )
