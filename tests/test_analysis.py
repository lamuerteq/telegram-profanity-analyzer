# -*- coding: utf-8 -*-
"""Тесты загрузки экспорта, статистики, рейтинга и номинаций."""
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from profanity_analyzer.analysis import (  # noqa: E402
    ExportError,
    analyze,
    compute_awards,
    extract_text,
    get_users,
    load_export,
    parse_date,
    validate_export,
)
from profanity_analyzer.detector import INSULT, MAT  # noqa: E402


class ExportBuilder:
    def __init__(self, chat_name="Тестовый чат"):
        self.messages = []
        self.chat_name = chat_name

    def service(self, date="2026-01-01T11:00:00", **extra):
        msg = {"id": len(self.messages) + 1, "type": "service", "date": date, "action": "invite_members"}
        msg.update(extra)
        self.messages.append(msg)
        return self

    def message(self, uid, name, text, date="2026-01-01T12:00:00", **extra):
        msg = {
            "id": len(self.messages) + 1,
            "type": "message",
            "date": date,
            "from": name,
            "from_id": uid,
            "text": text,
        }
        msg.update(extra)
        self.messages.append(msg)
        return self

    def build(self):
        return {"name": self.chat_name, "type": "private_group", "id": 1, "messages": self.messages}


def build_sample():
    b = ExportBuilder()
    b.service()
    # Вася: 5 сообщений, 5 матов в 3 сообщениях, серия 3
    b.message("user1", "Вася", "Привет", "2026-01-01T12:00:00")
    b.message("user1", "Вася", "Ну ты и хуй", "2026-01-01T12:01:00")
    b.message("user1", "Вася", "блядь хуй", "2026-01-01T12:02:00")
    b.message(
        "user1", "Вася",
        [{"type": "bold", "text": "сука "}, "и ", {"type": "italic", "text": "пиздец"}],
        "2026-01-01T12:03:00",
    )
    b.message("user1", "Вася", "", "2026-01-01T12:04:00", media_type="photo")
    # Петя: 4 сообщения, 5 матов в 3 сообщениях, 2 оскорбления, серия 4
    b.message("user2", "Петя", "Да пошёл ты, мудак", "2026-01-01T12:05:00")
    b.message("user2", "Петя", "Ты дебил", "2026-01-01T12:06:00")
    b.message("user2", "Петя", "хуй хуй хуй", "2026-01-01T12:07:00")
    b.message("user2", "Петя", "Дебил, блядь", "2026-01-01T12:08:00")
    # Аня: 12 сообщений, 0 матов, святоша
    for i in range(12):
        text = "Привет, как дела?" if i else "Требует веб-сайт и хулиган из Херсона"
        b.message("user3", "Аня", text, "2026-01-01T13:%02d:00" % i)
    return b.build()


class TestHelpers(unittest.TestCase):
    def test_extract_text_variants(self):
        self.assertEqual(extract_text({"text": "привет"}), "привет")
        self.assertEqual(extract_text({"text": ["а", " б"]}), "а б")
        self.assertEqual(
            extract_text({"text": [{"type": "bold", "text": "сука "}, "и ", {"type": "link", "text": "пиздец"}]}),
            "сука и пиздец",
        )
        self.assertEqual(extract_text({"text": ""}), "")
        self.assertEqual(extract_text({}), "")
        self.assertEqual(extract_text({"text": 123}), "")

    def test_parse_date(self):
        self.assertEqual(parse_date({"date": "2026-01-02T03:04:05"}), datetime(2026, 1, 2, 3, 4, 5))
        self.assertEqual(parse_date({"date": "2026-01-02T03:04:05Z"}), datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
        dt = parse_date({"date": "bad", "date_unixtime": "1700000000"})
        self.assertEqual(dt, datetime.fromtimestamp(1700000000))
        self.assertIsNone(parse_date({}))

    def test_validate_export_errors(self):
        with self.assertRaises(ExportError):
            validate_export([])
        with self.assertRaises(ExportError):
            validate_export({"name": "x"})
        self.assertEqual(validate_export({"messages": []})["messages"], [])

    def test_load_export_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = os.path.join(tmp, "nope.json")
            with self.assertRaises(ExportError):
                load_export(missing)
            broken = os.path.join(tmp, "broken.json")
            with open(broken, "w", encoding="utf-8") as handle:
                handle.write("{not json")
            with self.assertRaises(ExportError):
                load_export(broken)
            not_export = os.path.join(tmp, "other.json")
            with open(not_export, "w", encoding="utf-8") as handle:
                handle.write('{"hello": "world"}')
            with self.assertRaises(ExportError):
                load_export(not_export)
            good = os.path.join(tmp, "result.json")
            with open(good, "w", encoding="utf-8") as handle:
                handle.write('{"name": "Чат", "messages": []}')
            self.assertEqual(load_export(good)["name"], "Чат")

    def test_get_users_ignores_service_and_sorts(self):
        data = build_sample()
        users = get_users(data)
        self.assertEqual([row[0] for row in users], ["user3", "user1", "user2"])
        counts = {row[0]: row[2] for row in users}
        self.assertEqual(counts, {"user1": 5, "user2": 4, "user3": 12})


class TestAnalyze(unittest.TestCase):
    def setUp(self):
        self.data = build_sample()
        self.result = analyze(self.data, ["user1", "user2", "user3"], source_path="result.json")

    def test_totals(self):
        result = self.result
        self.assertEqual(result.chat_name, "Тестовый чат")
        self.assertEqual(result.export_total_messages, 22)  # 21 сообщение + 1 service
        self.assertEqual(result.total_messages, 21)
        self.assertEqual(result.total_mat, 10)
        self.assertEqual(result.total_insults, 2)
        self.assertEqual(result.total_profane_messages, 6)
        self.assertAlmostEqual(result.overall_share, 6 / 21 * 100, places=5)
        self.assertAlmostEqual(result.overall_rate, 10 / 21 * 100, places=5)
        self.assertEqual(result.source_path, "result.json")

    def test_user_stats_v1(self):
        vasya = next(u for u in self.result.users if u.uid == "user1")
        self.assertEqual(vasya.name, "Вася")
        self.assertEqual(vasya.display_name, "Вася")
        self.assertEqual(vasya.messages, 5)
        self.assertEqual(vasya.mat_count, 5)
        self.assertEqual(vasya.profane_messages, 3)
        self.assertEqual(vasya.insult_count, 0)
        self.assertAlmostEqual(vasya.share, 60.0)
        self.assertAlmostEqual(vasya.rate, 100.0)
        self.assertEqual(vasya.max_streak, 3)
        self.assertEqual(dict(vasya.family_counts), {"хуй": 2, "блядь": 1, "сука": 1, "пизда": 1})
        self.assertEqual(vasya.favorite, "хуй")
        self.assertEqual(len(vasya.hits), 3)
        self.assertEqual(vasya.hits[2].text, "сука и пиздец")
        self.assertEqual(vasya.first_mat, datetime(2026, 1, 1, 12, 1))
        self.assertEqual(vasya.last_mat, datetime(2026, 1, 1, 12, 3))

    def test_user_stats_v2(self):
        petya = next(u for u in self.result.users if u.uid == "user2")
        self.assertEqual(petya.messages, 4)
        self.assertEqual(petya.mat_count, 5)
        self.assertEqual(petya.profane_messages, 3)
        self.assertEqual(petya.insult_count, 2)
        self.assertEqual(petya.insult_messages, 2)
        self.assertEqual(petya.max_streak, 2)  # хуй хуй хуй -> Дебил, блядь; «Ты дебил» без мата обрывает серию
        self.assertEqual(petya.favorite, "хуй")
        self.assertEqual(len(petya.hits), 3)  # сообщение только с оскорблением не в hits
        last_hit = petya.hits[-1]
        self.assertEqual({m.category for m in last_hit.matches}, {MAT, INSULT})

    def test_saint_user(self):
        anya = next(u for u in self.result.users if u.uid == "user3")
        self.assertEqual(anya.messages, 12)
        self.assertEqual(anya.mat_count, 0)
        self.assertEqual(anya.profane_messages, 0)
        self.assertEqual(anya.insult_count, 0)
        self.assertEqual(anya.hits, [])
        self.assertIsNone(anya.favorite)
        self.assertEqual(anya.share, 0.0)
        self.assertEqual(anya.rate, 0.0)

    def test_ranking_tie_break_by_rate(self):
        # У Пети и Васи по 5 матов, но у Пети меньше сообщений -> выше плотность.
        self.assertEqual([u.uid for u in self.result.ranking], ["user2", "user1", "user3"])
        self.assertEqual(self.result.awards.champion.uid, "user2")
        self.assertEqual(self.result.awards.marathon.uid, "user1")
        self.assertEqual(self.result.awards.marathon.max_streak, 3)
        self.assertEqual(self.result.awards.density.uid, "user1")  # запасной порог: 5+ сообщений
        self.assertEqual([u.uid for u in self.result.awards.saints], ["user3"])

    def test_top_words(self):
        self.assertEqual(
            self.result.top_words,
            [("хуй", 5), ("блядь", 2), ("мудак", 1), ("пизда", 1), ("сука", 1)],
        )
        top3 = self.result.top_words_with_category(3)
        self.assertEqual(top3, [("хуй", 5, MAT), ("блядь", 2, MAT), ("мудак", 1, MAT)])

    def test_subset_selection(self):
        result = analyze(self.data, ["user3"])
        self.assertEqual(len(result.users), 1)
        self.assertEqual(result.total_mat, 0)
        self.assertIsNone(result.awards.champion)
        self.assertEqual(result.total_messages, 12)
        self.assertEqual(result.export_total_messages, 22)

    def test_duplicate_names_get_uid_suffix(self):
        b = ExportBuilder("Тёзки")
        b.message("user7", "Тёзка", "хуй").message("user8", "Тёзка", "блядь").message("user9", "Тёзка", "привет")
        result = analyze(b.build(), ["user7", "user8", "user9"])
        names = {u.uid: u.display_name for u in result.users}
        self.assertEqual(names["user7"], "Тёзка (user7)")
        self.assertEqual(names["user8"], "Тёзка (user8)")
        self.assertEqual(names["user9"], "Тёзка (user9)")

    def test_density_award_requires_enough_messages(self):
        b = ExportBuilder()
        # 10 сообщений, 2 с матом -> 20% сообщений, 20 матов на 100 сообщений
        for i in range(8):
            b.message("u1", "Плотный", "обычное сообщение %d" % i)
        b.message("u1", "Плотный", "хуй хуй")
        b.message("u1", "Плотный", "блядь")
        # 20 сообщений, 2 с матом -> 10% сообщений, 10 матов на 100 сообщений
        for i in range(18):
            b.message("u2", "Редкий", "обычное сообщение %d" % i)
        b.message("u2", "Редкий", "хуй")
        b.message("u2", "Редкий", "пиздец")
        result = analyze(b.build(), ["u1", "u2"])
        self.assertEqual(result.awards.density.uid, "u1")
        u1 = next(u for u in result.users if u.uid == "u1")
        self.assertAlmostEqual(u1.rate, 30.0)  # 3 мата на 10 сообщений
        self.assertAlmostEqual(u1.share, 20.0)

    def test_compute_awards_empty(self):
        awards = compute_awards([], [])
        self.assertIsNone(awards.champion)
        self.assertIsNone(awards.density)
        self.assertIsNone(awards.marathon)
        self.assertEqual(awards.saints, [])


if __name__ == "__main__":
    unittest.main()
