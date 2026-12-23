"""Движок поиска мата и оскорблений.

Правила — это якорные регулярки на всё слово (fullmatch), а не поиск подстроки.
Поэтому «требует», «теребить», «веб», «себя», «подъезд», «сучок», «педикюр»,
«мудрый», «хулиган» и прочие невинные слова не считаются матом.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .normalize import fold, is_pure_cyrillic, strip_separators, token_variants

MAT = "mat"
INSULT = "insult"

CATEGORY_LABELS: Dict[str, str] = {MAT: "мат", INSULT: "оскорбление"}

# Префиксы для разных семейств (нахуй, похуй, охуеть, распиздяй, заебал, съебать...).
_PREF_HU = r"(?:(?:на|по|о|за|до|при|под|раз|рас|вы|у|в|вз|вс|с|от|пере|про|об|воз|из|ис)[ъь]?)?"
_PREF_PIZD = r"(?:(?:рас|раз|вы|за|на|от|до|при|под|про|с|у|по|ис|из)[ъь]?)?"
_PREF_EB = r"(?:(?:за|на|по|до|при|про|пере|недо|раз|рас|из|ис|воз|вз|вс|под|от|об|у|вы)[ъь]?|(?:с|в)[ъь])?"

# (категория, отображаемое семейство, regex). Проверяются по порядку, fullmatch.
_RULES_RAW: Tuple[Tuple[str, str, str], ...] = (
    # --- мат ---
    (MAT, "хуй", _PREF_HU + r"ху(?:й|я|е|и|ю|л[еи])[а-я]*"),
    (MAT, "пизда", _PREF_PIZD + r"пизд[а-я]*"),
    (MAT, "ебать", _PREF_EB + r"еб[а-я]*"),
    (MAT, "долбоёб", r"(?:долб|далб)[а-я]*еб[а-я]*"),
    (MAT, "блядь", r"бля(?:[дьт][а-я]*)?"),
    (MAT, "сука", r"сук(?:а|и|е|у|ой|ою|ам|ами|ах|ин)[а-я]*"),
    (MAT, "сука", r"суч(?:к(?:а|и|е|у|ой|ою|ам|ами|ах|ин)[а-я]*|онок|онк[а-я]*|ар[а-я]*|ий|ь[яеи][а-я]*)"),
    (MAT, "мудак", r"муд(?:ак|ач|ил|озвон|ох|оеб|охай|охат)[а-я]*"),
    (MAT, "залупа", r"залуп[а-я]*"),
    (MAT, "пидор", r"пид(?:ор|ар|ер|р)[а-я]*"),
    (MAT, "педик", r"педераст[а-я]*|педик(?:и|а|у|ом|е|ов|ам|ами|ах)?"),
    (MAT, "гандон", r"(?:гандон|гондон)[а-я]*"),
    # --- оскорбления ---
    (INSULT, "шлюха", r"шлюх[а-я]*"),
    (INSULT, "шалава", r"шалав[а-я]*"),
    (INSULT, "мразь", r"мраз[а-я]*"),
    (INSULT, "тварь", r"твар(?:ь|и|ью|ей|ям|ями|ях|юг[а-я]*)[а-я]*"),
    (INSULT, "ублюдок", r"ублюд[а-я]*"),
    (INSULT, "дебил", r"дебил[а-я]*"),
    (INSULT, "кретин", r"кретин[а-я]*"),
    (INSULT, "имбецил", r"имбецил[а-я]*"),
    (INSULT, "чмо", r"чмо|чмош[а-я]*|чмор[а-я]+"),
)

# Быстрый предфильтр: если в слове нет ни одной из этих подстрок — правила не гоняем.
_TRIGGER_RE = re.compile(
    r"ху|еб|пизд|бля|сук|суч|муд|долб|далб|залуп|пид|педер|педик|гандон|гондон|"
    r"шлюх|шалав|мраз|твар|ублюд|дебил|кретин|имбецил|чмо"
)

# Невинные слова, которые иначе попали бы под правила (в т.ч. после схлопывания букв).
_WHITELIST_PARTS: Tuple[str, ...] = ("хулиган", "сукулент", "сукуб")


@dataclass(frozen=True)
class Rule:
    category: str
    family: str
    pattern: re.Pattern


@dataclass(frozen=True)
class Match:
    """Найденное слово: позиция в исходном тексте и классификация."""

    start: int
    end: int
    raw: str
    family: str
    category: str


RULES: Tuple[Rule, ...] = tuple(
    Rule(category, family, re.compile(pattern)) for category, family, pattern in _RULES_RAW
)
FAMILY_CATEGORIES: Dict[str, str] = {}
for _category, _family, _pattern in _RULES_RAW:
    FAMILY_CATEGORIES.setdefault(_family, _category)


def _match_rules(canonical: str) -> Optional[Tuple[str, str]]:
    """Возвращает (категория, семейство) или None."""
    for innocent in _WHITELIST_PARTS:
        if innocent in canonical:
            return None
    if not _TRIGGER_RE.search(canonical):
        return None
    for rule in RULES:
        if rule.pattern.fullmatch(canonical):
            return rule.category, rule.family
    return None


def classify_word(token: str) -> Optional[Tuple[str, str]]:
    """Определяет, является ли слово матом/оскорблением. Возвращает (категория, семейство)."""
    cleaned = strip_separators(token.lower())
    if len(cleaned) < 3:
        return None
    if not any(ch.isalpha() for ch in cleaned):
        return None

    # Быстрый путь: обычное русское слово без цифр и латиницы.
    if is_pure_cyrillic(cleaned):
        return _match_rules(fold(cleaned))

    for variant in token_variants(cleaned):
        found = _match_rules(variant)
        if found:
            return found
    return None


# Слова/лексемы, которые могут содержать разделители: «х*у*й», «б...л...я...т...ь».
_TOKEN_RE = re.compile(
    r"[A-Za-zА-Яа-яЁё0-9@$]+(?:[._*\-]+[A-Za-zА-Яа-яЁё0-9@$]+)*"
)
_GAP_RE = re.compile(r"[\s._*\-]+")


def _iter_candidate_tokens(text: str) -> List[Tuple[int, int, str]]:
    """Токены текста + склейка «х у й» / «б л я д ь» из однобуквенных токенов."""
    tokens = [(m.start(), m.end(), m.group(0)) for m in _TOKEN_RE.finditer(text)]
    result: List[Tuple[int, int, str]] = []
    i = 0
    count = len(tokens)
    while i < count:
        start, end, raw = tokens[i]
        if len(raw) == 1 and raw.isalpha():
            j = i
            while j + 1 < count:
                gap = text[tokens[j][1]:tokens[j + 1][0]]
                nxt = tokens[j + 1][2]
                if len(nxt) == 1 and nxt.isalpha() and _GAP_RE.fullmatch(gap):
                    j += 1
                else:
                    break
            if j - i + 1 >= 3:
                combined = "".join(item[2] for item in tokens[i:j + 1])
                result.append((start, tokens[j][1], combined))
                i = j + 1
                continue
        result.append((start, end, raw))
        i += 1
    return result


def scan_text(text: str) -> List[Match]:
    """Находит все маты и оскорбления в тексте сообщения."""
    matches: List[Match] = []
    if not text:
        return matches
    for start, end, raw in _iter_candidate_tokens(text):
        found = classify_word(raw)
        if found:
            category, family = found
            matches.append(Match(start=start, end=end, raw=text[start:end], family=family, category=category))
    return matches


def find_mats(text: str) -> List[str]:
    """Уникальные семейства мата/оскорблений в порядке появления (совместимость)."""
    seen = set()
    result: List[str] = []
    for match in scan_text(text):
        if match.family not in seen:
            seen.add(match.family)
            result.append(match.family)
    return result
