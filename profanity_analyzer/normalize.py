"""Нормализация слов: leet-замены, визуальные подмены, транслит, растягивание букв.

Идея простая: из «сырого» слова делаем несколько канонических вариантов
(только кириллица, нижний регистр, без повторов букв), а движок правил
проверяет каждый вариант. Так «х*у*й», «xyй», «huy», «хуууй» и «6лядь»
превращаются в понятные движку слова.
"""
from __future__ import annotations

import itertools
import re
from typing import Dict, List, Tuple

# Латиница, визуально похожая на кириллицу (смешанная раскладка).
# Для неоднозначной "u" даём оба варианта: «cyka» -> сука, «пuзда» -> пизда.
VISUAL_OPTIONS: Dict[str, Tuple[str, ...]] = {
    "a": ("а",), "b": ("б",), "c": ("с",), "d": ("д",), "e": ("е",),
    "f": ("ф",), "g": ("г",), "h": ("н",), "i": ("и",), "j": ("й",),
    "k": ("к",), "l": ("л",), "m": ("м",), "n": ("п",), "o": ("о",),
    "p": ("р",), "q": ("к",), "r": ("р",), "s": ("с",), "t": ("т",),
    "u": ("у", "и"), "v": ("в",), "w": ("ш",), "x": ("х",), "y": ("у",),
    "z": ("з",),
}

# Цифры и символы, которые заменяют буквы. Для неоднозначных — несколько вариантов.
LEET_OPTIONS: Dict[str, Tuple[str, ...]] = {
    "0": ("о",),
    "1": ("и", "л"),
    "3": ("з", "е"),
    "4": ("а", "ч"),
    "6": ("б",),
    "@": ("а", "я"),
    "$": ("с",),
}

# Транслит латиницей: «blyat», «huy», «suka», «pizdec», «dolboeb»...
TRANSLIT_DIGRAPHS: Tuple[Tuple[str, str], ...] = (
    ("shch", "щ"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"),
    ("sh", "ш"), ("ya", "я"), ("yu", "ю"), ("yo", "е"), ("ye", "е"),
    ("yi", "и"), ("ia", "я"),
)
TRANSLIT_SINGLE: Dict[str, str] = {
    "a": "а", "b": "б", "c": "ц", "d": "д", "e": "е", "f": "ф", "g": "г",
    "h": "х", "i": "и", "j": "й", "k": "к", "l": "л", "m": "м", "n": "н",
    "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т", "u": "у",
    "v": "в", "w": "в", "x": "х", "z": "з",
}

_REPEAT_RE = re.compile(r"(.)\1+", re.UNICODE)
_SEP_RE = re.compile(r"[._*\-]+")
_LATIN_RE = re.compile(r"[a-z]")


def strip_separators(token: str) -> str:
    """Убираем разделители внутри слова: «х*у*й» -> «хуй»."""
    return _SEP_RE.sub("", token.lower())


def fold(value: str) -> str:
    """ё -> е и схлопывание растянутых букв: «хуууй» -> «хуй»."""
    value = value.replace("ё", "е")
    return _REPEAT_RE.sub(r"\1", value)


def has_latin(value: str) -> bool:
    return bool(_LATIN_RE.search(value))


def is_pure_cyrillic(value: str) -> bool:
    if not value:
        return False
    for ch in value:
        if not ("а" <= ch <= "я" or ch == "ё"):
            return False
    return True


def _expand(text: str, options: Dict[str, Tuple[str, ...]], limit: int) -> List[str]:
    """Перебираем варианты замен, но не больше limit штук."""
    choices = [options.get(ch, (ch,)) for ch in text]
    total = 1
    for options_for_char in choices:
        total *= len(options_for_char)
        if total > limit:
            break
    if total <= limit:
        return ["".join(combo) for combo in itertools.product(*choices)]

    # Слишком много неоднозначных символов: основной вариант + одиночные альтернативы.
    defaults = [options_for_char[0] for options_for_char in choices]
    results = ["".join(defaults)]
    for index, options_for_char in enumerate(choices):
        for alternative in options_for_char[1:]:
            if len(results) >= limit:
                return results
            copy = list(defaults)
            copy[index] = alternative
            results.append("".join(copy))
    return results


def leet_expand(token: str, limit: int = 16) -> List[str]:
    return _expand(token, LEET_OPTIONS, limit)


def visual_expand(token: str, limit: int = 8) -> List[str]:
    """Латинские буквы, похожие на кириллицу, заменяем на кириллицу."""
    return _expand(token, {k: v for k, v in VISUAL_OPTIONS.items()}, limit)


def translit(text: str, y_char: str = "й") -> str:
    """Латиница -> кириллица по звучанию. y_char задаёт, во что превращать «y»."""
    out: List[str] = []
    i = 0
    length = len(text)
    while i < length:
        ch = text[i]
        if "a" <= ch <= "z":
            matched = False
            for digraph, replacement in TRANSLIT_DIGRAPHS:
                if text.startswith(digraph, i):
                    out.append(replacement)
                    i += len(digraph)
                    matched = True
                    break
            if matched:
                continue
            if ch == "y":
                out.append(y_char)
            else:
                out.append(TRANSLIT_SINGLE.get(ch, ch))
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def token_variants(cleaned: str) -> List[str]:
    """Все канонические варианты слова (cleaned — уже нижний регистр без разделителей)."""
    out: List[str] = []
    seen = set()

    def add(value: str) -> None:
        canonical = fold(value)
        if canonical and canonical not in seen:
            seen.add(canonical)
            out.append(canonical)

    latin = has_latin(cleaned)
    for base in leet_expand(cleaned):
        add(base)
        if latin or has_latin(base):
            for visual in visual_expand(base):
                add(visual)
            add(translit(base, "й"))
            add(translit(base, "ы"))
    return out
