# -*- coding: utf-8 -*-
"""Тесты движка поиска мата: обфускации, транслит, границы слов, ложные срабатывания."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from profanity_analyzer.detector import (  # noqa: E402
    INSULT,
    MAT,
    classify_word,
    find_mats,
    scan_text,
)


class TestBasics(unittest.TestCase):
    def test_plain_mat(self):
        matches = scan_text("Ну ты и хуй")
        self.assertEqual([m.family for m in matches], ["хуй"])
        self.assertEqual(matches[0].category, MAT)

    def test_counts_every_occurrence_not_only_unique(self):
        matches = scan_text("хуй хуй блядь хуй")
        self.assertEqual([m.family for m in matches], ["хуй", "хуй", "блядь", "хуй"])

    def test_find_mats_returns_unique_families_in_order(self):
        self.assertEqual(find_mats("хуй хуй блядь хуй пиздец"), ["хуй", "блядь", "пизда"])

    def test_two_categories(self):
        matches = scan_text("мудак и дебил")
        self.assertEqual(
            [(m.family, m.category) for m in matches],
            [("мудак", MAT), ("дебил", INSULT)],
        )

    def test_spans_point_to_original_text(self):
        text = "Начало, блядь, конец"
        matches = scan_text(text)
        self.assertEqual(len(matches), 1)
        match = matches[0]
        self.assertEqual(text[match.start:match.end], "блядь")
        self.assertEqual(match.raw, "блядь")

    def test_case_insensitive(self):
        self.assertEqual([m.family for m in scan_text("ХУЙ БЛЯДЬ")], ["хуй", "блядь"])

    def test_word_with_hyphen_and_punctuation(self):
        self.assertEqual([m.family for m in scan_text("Ну хуй-то знает, блядь!")], ["хуй", "блядь"])

    def test_empty_and_innocent_texts(self):
        self.assertEqual(scan_text(""), [])
        self.assertEqual(scan_text("Привет, как дела? Всё отлично!"), [])
        self.assertEqual(scan_text("12345 @user $100 #хештег"), [])

    def test_classify_word(self):
        self.assertEqual(classify_word("нахуй"), ("mat", "хуй"))
        self.assertEqual(classify_word("тварь"), ("insult", "тварь"))
        self.assertIsNone(classify_word("привет"))


class TestObfuscation(unittest.TestCase):
    CASES = {
        # растянутые буквы
        "хуууй": "хуй",
        "сууука": "сука",
        "бляяядь": "блядь",
        "пиззздец": "пизда",
        # символы и разделители
        "х*у*й": "хуй",
        "х..у..й": "хуй",
        "б-л-я-т-ь": "блядь",
        "х у й": "хуй",
        "б л я д ь": "блядь",
        "6лядь": "блядь",
        "бл@ть": "блядь",
        "бл@дь": "блядь",
        "п0хуй": "хуй",
        # смешанная раскладка
        "xyй": "хуй",
        "пuзда": "пизда",
        "cука": "сука",
        "cyka": "сука",
        # транслит
        "blyat": "блядь",
        "blyad": "блядь",
        "suka": "сука",
        "huy": "хуй",
        "xuy": "хуй",
        "huylo": "хуй",
        "naxuy": "хуй",
        "pizda": "пизда",
        "pizdec": "пизда",
        "ebat": "ебать",
        "yebat": "ебать",
        "yobanyy": "ебать",
        "zaebal": "ебать",
        "dolboeb": "долбоёб",
        "mudak": "мудак",
        "pidor": "пидор",
        "pidaras": "пидор",
        "gandon": "гандон",
        "zalupa": "залупа",
        "suka blyat": "сука",
        # разговорные формы и приставки
        "заебал": "ебать",
        "заебись": "ебать",
        "ёбаный": "ебать",
        "разъебать": "ебать",
        "съебать": "ебать",
        "подъебать": "ебать",
        "наебать": "ебать",
        "выебать": "ебать",
        "распиздяй": "пизда",
        "охуеть": "хуй",
        "похуй": "хуй",
        "нахуярить": "хуй",
        "выхуярить": "хуй",
        "хули": "хуй",
        "долбоёб": "долбоёб",
        "педик": "педик",
        "педераст": "педик",
        "чмошник": "чмо",
        "сучка": "сука",
    }

    def test_obfuscated_detected(self):
        for text, expected_family in self.CASES.items():
            with self.subTest(text=text):
                matches = scan_text(text)
                self.assertTrue(matches, f"не найден мат в {text!r}")
                self.assertEqual(matches[0].family, expected_family)

    def test_all_words_in_sentence(self):
        text = "Да пошёл ты нахуй, мудак, бл@ть!"
        self.assertEqual([m.family for m in scan_text(text)], ["хуй", "мудак", "блядь"])

    def test_mixed_cyrillic_and_latin_without_mat(self):
        self.assertEqual(scan_text("У меня новый MacBook и iPhone"), [])


class TestFalsePositives(unittest.TestCase):
    INNOCENT = [
        "требует", "теребить", "веб-сайт", "веб", "себя", "подъезд", "разъезд",
        "объезд", "съезд", "сучок", "сучковатый", "педикюр", "мудрый", "мудрец",
        "хулиган", "хулиганить", "похулиганить", "выхухоль", "Херсон", "херувим",
        "херес", "сукно", "суккулент", "суккуб", "чмок", "чмокать", "бляха",
        "блямба", "рубля", "корабля", "долбить", "дебитор", "тварный",
        "потребитель", "хлеб", "ребенок", "ухудшить", "похудеть", "захудалый",
        "обед", "победа", "судьба", "разбудить", "страх", "петух", "хлебушек",
        "употреблять", "истребитель", "волшебник", "лесбиянка", "себе", "тебе",
        "губа", "шуба", "скребок", "гребешок", "погреб",
    ]

    def test_innocent_words_are_not_flagged(self):
        for word in self.INNOCENT:
            with self.subTest(word=word):
                self.assertEqual(scan_text(word), [], f"ложное срабатывание: {word!r}")

    def test_innocent_sentence(self):
        text = (
            "Требует веб-сайт, теребить ребенка, сучок и педикюр — мудрый хулиган "
            "из Херсона съел хлеб и похудеть не смог."
        )
        self.assertEqual(scan_text(text), [])


if __name__ == "__main__":
    unittest.main()
