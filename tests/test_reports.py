# -*- coding: utf-8 -*-
"""Тесты отчётов: TXT, JSON, HTML, экранирование, сохранение файлов."""
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from profanity_analyzer import __version__  # noqa: E402
from profanity_analyzer.analysis import analyze, get_users  # noqa: E402
from profanity_analyzer.demo import build_demo_export  # noqa: E402
from profanity_analyzer.html_report import build_html  # noqa: E402
from profanity_analyzer.reports import (  # noqa: E402
    build_json,
    build_txt,
    make_report_paths,
    save_reports,
    slugify,
)


def demo_result():
    data = build_demo_export()
    uids = [uid for uid, _name, _count in get_users(data)]
    return analyze(data, uids)


class TestSlugify(unittest.TestCase):
    def test_slugify(self):
        self.assertEqual(slugify("Друзья 💀"), "druzya")
        self.assertEqual(slugify("Hello, World! 2026"), "hello_world_2026")
        self.assertEqual(slugify("Щука и ёж"), "schuka_i_ezh")
        self.assertEqual(slugify("   "), "chat")
        self.assertEqual(slugify("", max_length=10), "chat")
        self.assertEqual(len(slugify("очень длинное название чата " * 5, max_length=20)), 20)


class TestTxtAndJson(unittest.TestCase):
    def setUp(self):
        self.result = demo_result()

    def test_txt_report(self):
        text = build_txt(self.result)
        self.assertIn("МАТ-ОТЧЁТ: «Друзья 💀»", text)
        self.assertIn("РЕЙТИНГ УЧАСТНИКОВ", text)
        self.assertIn("Мат-чемпион: Артём", text)
        self.assertIn("Святоши: Лиза", text)
        self.assertIn("СООБЩЕНИЯ С МАТОМ", text)
        self.assertIn("**блядь**", text)
        self.assertIn("ТОП-СЛОВА ЧАТА (по корням", text)
        # каждое сообщение с матом попало в отчёт
        hits_total = sum(len(u.hits) for u in self.result.users)
        lines = [line for line in text.splitlines() if line.startswith("  [")]
        self.assertEqual(len(lines), hits_total)

    def test_json_report(self):
        payload = json.loads(build_json(self.result))
        self.assertEqual(payload["version"], __version__)
        self.assertEqual(payload["chat"]["name"], "Друзья 💀")
        self.assertEqual(payload["totals"]["mat_count"], self.result.total_mat)
        self.assertEqual(payload["totals"]["profane_messages"], self.result.total_profane_messages)
        self.assertEqual(payload["totals"]["participants"], len(self.result.users))
        self.assertEqual(payload["awards"]["champion"], self.result.awards.champion.display_name)
        self.assertEqual(payload["users"][0]["rank"], 1)
        self.assertEqual(payload["users"][0]["mat_count"], self.result.ranking[0].mat_count)
        hits = payload["users"][0]["hits"]
        self.assertTrue(hits)
        for hit in hits:
            for match in hit["matches"]:
                self.assertEqual(hit["text"][match["start"]:match["end"]], match["raw"])

    def test_zero_mat_report(self):
        data = {
            "name": "Святые",
            "messages": [
                {"type": "message", "date": "2026-01-01T10:00:00", "from": "Аня", "from_id": "u1", "text": "Привет!"},
                {"type": "message", "date": "2026-01-01T10:01:00", "from": "Боря", "from_id": "u2", "text": "Как дела?"},
            ],
        }
        result = analyze(data, ["u1", "u2"])
        txt = build_txt(result)
        self.assertIn("Сообщений с матом не найдено.", txt)
        self.assertNotIn("Мат-чемпион", txt)
        payload = json.loads(build_json(result))
        self.assertIsNone(payload["awards"]["champion"])
        self.assertEqual(payload["awards"]["saints"], ["Аня", "Боря"])
        html = build_html(result)
        self.assertIn("никто не матерится", html)
        self.assertIn("Святоши", html)


class TestHtml(unittest.TestCase):
    def setUp(self):
        self.result = demo_result()
        self.html = build_html(self.result)

    def test_structure(self):
        html = self.html
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("Кто матерится больше?", html)
        self.assertIn("Друзья 💀", html)
        self.assertIn('id="leaderboard"', html)
        self.assertIn('data-sort="mats"', html)
        self.assertIn('<mark class="mat">', html)
        self.assertIn("Топ-слова чата", html)
        self.assertIn("Пьедестал почёта", html)
        self.assertEqual(html.count("<script>"), 1)
        self.assertEqual(html.count("</script>"), 1)
        self.assertIn("Артём", html)

    def test_external_resources_absent(self):
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)
        self.assertNotIn("cdn", self.html.lower())

    def test_max_messages_truncation(self):
        html = build_html(self.result, max_messages=1)
        self.assertIn("Показаны первые 1 из", html)
        html_all = build_html(self.result, max_messages=0)
        self.assertNotIn("Показаны первые", html_all)

    def test_html_escaping(self):
        data = {
            "name": '<script>alert("chat")</script>',
            "messages": [
                {
                    "type": "message",
                    "date": "2026-01-01T10:00:00",
                    "from": 'Вася "quote" <img src=x onerror=alert(1)>',
                    "from_id": "u1",
                    "text": '</script><script>alert(1)</script> блядь <b>жирный</b>',
                }
            ],
        }
        result = analyze(data, ["u1"])
        html = build_html(result)
        self.assertNotIn('<script>alert("chat")', html)
        self.assertNotIn("<script>alert(1)", html)
        self.assertNotIn("<img src=x", html)
        self.assertNotIn("<b>жирный</b>", html)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", html)
        self.assertIn("<mark class=\"mat\">блядь</mark>", html)
        self.assertEqual(html.count("<script>"), 1)
        self.assertEqual(html.count("</script>"), 1)


class TestSaveReports(unittest.TestCase):
    def test_make_report_paths(self):
        result = demo_result()
        stamp = datetime(2026, 1, 2, 3, 4, 5)
        paths = make_report_paths(result, "reports", ["txt", "html"], timestamp=stamp)
        self.assertEqual(paths["txt"], os.path.join("reports", "report_druzya_20260102_030405.txt"))
        self.assertEqual(paths["html"], os.path.join("reports", "report_druzya_20260102_030405.html"))
        with self.assertRaises(ValueError):
            make_report_paths(result, "reports", ["pdf"])

    def test_save_reports(self):
        result = demo_result()
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = os.path.join(tmp, "sub", "reports")
            paths = save_reports(result, out_dir, ["txt", "html", "json"])
            self.assertEqual(set(paths), {"txt", "html", "json"})
            for fmt, path in paths.items():
                self.assertTrue(os.path.isfile(path), fmt)
                self.assertGreater(os.path.getsize(path), 100)
                self.assertTrue(os.path.basename(path).endswith("." + fmt))
            with open(paths["json"], encoding="utf-8") as handle:
                self.assertEqual(json.load(handle)["chat"]["name"], "Друзья 💀")


if __name__ == "__main__":
    unittest.main()
